"""Composición de la aplicación: arma adaptadores y casos de uso, y crea la app FastAPI."""

from __future__ import annotations

import hashlib
import hmac
import logging
import os
import secrets
from collections.abc import Callable
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles

from cotizaciones.adapters.api.endurecimiento import LimiteCuerpo, NoGuardarEnCache
from cotizaciones.adapters.api.ip_cliente import IpConfig, parsear_redes
from cotizaciones.adapters.api.rutas import crear_router
from cotizaciones.adapters.correo.smtp import CorreoSMTP
from cotizaciones.adapters.persistencia.sqlite import RepositorioSQLite
from cotizaciones.adapters.precios.correspondencia import cargar_correspondencia
from cotizaciones.adapters.precios.precios_xubio import ClienteXubioHttp, PreciosXubio
from cotizaciones.adapters.precios.sin_precios import SinPrecios
from cotizaciones.adapters.resenas.google_places import (
    ClientePlacesHttp,
    ResenasGooglePlaces,
    SinResenas,
)
from cotizaciones.adapters.verificacion.turnstile import VerificadorTurnstile
from cotizaciones.application.estimar_valor import EstimarValorConversion
from cotizaciones.application.estrategias import CANAL_FORMULARIO, EstrategiaFormulario
from cotizaciones.application.puertos import (
    Correo,
    FuentePrecios,
    FuenteResenas,
    Reloj,
    RepositorioCotizaciones,
    VerificadorHumano,
)
from cotizaciones.application.registrar_cotizacion import Politica, RegistrarCotizacion
from cotizaciones.infrastructure.config import RAIZ_REPO, Ajustes, cargar_ajustes
from cotizaciones.infrastructure.reloj import RelojSistema
from cotizaciones.infrastructure.version import commit_desplegado

log = logging.getLogger("cotizaciones")


def crear_hash_ip(secreto: bytes) -> Callable[[str], str]:
    """Hash de IP con clave (HMAC). La IP nunca se guarda en claro."""

    def hash_ip(ip: str) -> str:
        return hmac.new(secreto, ip.encode(), hashlib.sha256).hexdigest()

    return hash_ip


def _secreto(ajustes: Ajustes) -> bytes:
    if ajustes.secreto_ip.get_secret_value():
        return ajustes.secreto_ip.get_secret_value().encode()
    # Solo dev: un secreto nuevo por proceso (el límite por hora no sobrevive a un reinicio).
    log.warning("SECRETO_IP vacío: se usa un secreto temporal (solo desarrollo)")
    return secrets.token_bytes(32)


def construir_correo(ajustes: Ajustes) -> Correo | None:
    if not ajustes.mail_habilitado:
        return None
    return CorreoSMTP(
        host=ajustes.smtp_host,
        puerto=ajustes.smtp_puerto,
        remitente=ajustes.mail_remitente,
        usuario=ajustes.smtp_usuario,
        contrasena=ajustes.smtp_contrasena.get_secret_value(),
        starttls=ajustes.smtp_starttls,
    )


def construir_fuente_precios(ajustes: Ajustes) -> FuentePrecios:
    """PreciosXubio si hay URL y token; si no, o si la correspondencia no sirve, SinPrecios.

    Nunca impide arrancar: sin fuente de precios el valor queda null y el formulario sigue igual.
    """
    if not ajustes.xubio_api_url:
        return SinPrecios()
    try:
        correspondencia = cargar_correspondencia()
    except (OSError, ValueError):
        log.exception("correspondencia de precios inválida: se usa SinPrecios")
        return SinPrecios()
    cliente = ClienteXubioHttp(
        ajustes.xubio_api_url,
        ajustes.xubio_api_token.get_secret_value(),
        timeout=ajustes.xubio_api_timeout_seg,
    )
    return PreciosXubio(cliente, correspondencia)


def construir_fuente_resenas(ajustes: Ajustes) -> FuenteResenas:
    """Google Places si hay clave y lugar; si no, o si el lugar no sirve, SinResenas.

    Nunca impide arrancar: sin reseñas el front sigue sin la sección.
    """
    if not ajustes.google_place_id:
        return SinResenas()
    try:
        cliente = ClientePlacesHttp(
            ajustes.google_places_api_key.get_secret_value(),
            ajustes.google_place_id,
            timeout=ajustes.google_places_timeout_seg,
        )
    except ValueError:
        log.error("GOOGLE_PLACE_ID inválido: se usa SinResenas")
        return SinResenas()
    return ResenasGooglePlaces(cliente)


def construir_verificador(ajustes: Ajustes) -> VerificadorHumano | None:
    """Turnstile si hay TURNSTILE_SECRET; sin él, None y el token no se exige."""
    secreto = ajustes.turnstile_secret.get_secret_value()
    if not secreto:
        return None
    return VerificadorTurnstile(secreto, timeout=ajustes.turnstile_timeout_seg)


async def _error_interno(request: Request, exc: Exception) -> Response:
    """Error no previsto: el cliente recibe solo {"ok": false}. La traza va al log del servidor."""
    log.exception("error interno en %s", request.url.path)
    if request.url.path.startswith("/api"):
        return JSONResponse({"ok": False}, status_code=500)
    return PlainTextResponse("Error interno", status_code=500)


def crear_app(
    ajustes: Ajustes,
    *,
    repositorio: RepositorioCotizaciones | None = None,
    correo: Correo | None = None,
    reloj: Reloj | None = None,
) -> FastAPI:
    repo = repositorio or RepositorioSQLite(
        ajustes.ruta_base_datos, plazo_datos_meses=ajustes.retencion_cotizaciones_meses
    )
    caso = RegistrarCotizacion(
        repositorio=repo,
        correo=correo if correo is not None else construir_correo(ajustes),
        reloj=reloj or RelojSistema(),
        hash_ip=crear_hash_ip(_secreto(ajustes)),
        politica=Politica(
            limite_por_hora=ajustes.limite_envios_hora,
            tiempo_minimo_ms=ajustes.tiempo_minimo_ms,
            ventana_idempotencia_seg=ajustes.idempotencia_ventana_seg,
            mail_habilitado=ajustes.mail_habilitado,
            mail_confirmacion=ajustes.mail_confirmacion,
            destino=ajustes.mail_destino,
            respuestas=ajustes.mail_respuestas,
            consentimiento_version=ajustes.consentimiento_version,
            origen=ajustes.origen_cotizaciones,
            limite_por_hora_sin_verificacion=ajustes.limite_envios_hora_sin_verificacion,
        ),
        estimador=EstimarValorConversion(
            {CANAL_FORMULARIO: EstrategiaFormulario()}, construir_fuente_precios(ajustes)
        ),
        verificador=construir_verificador(ajustes),
    )
    app = FastAPI(title="MadyPack · cotizaciones", docs_url=None, redoc_url=None, openapi_url=None)
    commit = commit_desplegado(ajustes.commit, RAIZ_REPO / "VERSION")
    ip_config = IpConfig(
        confiar_proxy=ajustes.confiar_proxy,
        proxies=parsear_redes(ajustes.proxies_confiables),
    )
    app.include_router(
        crear_router(
            caso,
            ip_config=ip_config,
            commit=commit,
            resenas=construir_fuente_resenas(ajustes),
        )
    )
    # Cabeceras y límite de cuerpo para toda la app (el middleware más externo va último).
    app.add_middleware(NoGuardarEnCache)
    app.add_middleware(LimiteCuerpo)
    app.add_exception_handler(Exception, _error_interno)
    if ajustes.sirve_frontend:
        if ajustes.ruta_frontend.is_dir():
            app.mount("/", StaticFiles(directory=ajustes.ruta_frontend, html=True), name="web")
        else:
            log.warning("SERVIR_FRONTEND activo pero no existe la carpeta del frontend")
    return app


def crear_app_desde_entorno() -> FastAPI:
    """Entrada para uvicorn --factory. Lee el archivo de entorno y las variables de entorno.

    El archivo es backend/.env, salvo que MADY_ARCHIVO_ENV indique otro. Las pruebas de punta
    a punta lo apuntan a una ruta inexistente para no depender de la configuración local."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    ruta = os.environ.get("MADY_ARCHIVO_ENV")
    return crear_app(cargar_ajustes(Path(ruta) if ruta else None))
