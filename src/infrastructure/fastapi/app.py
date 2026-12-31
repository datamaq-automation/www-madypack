# SPDX-License-Identifier: AGPL-3.0-or-later
# src/infrastructure/fastapi/app.py
"""Composición de la aplicación: arma adaptadores y casos de uso, y crea la app FastAPI."""

from __future__ import annotations

import hashlib
import hmac
import importlib
import logging
import secrets
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from datetime import timedelta
from functools import partial
from pathlib import Path

from fastapi import APIRouter, FastAPI, Request
from fastapi.responses import JSONResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
from src.adapters.catalogo.gateways.yaml_catalogo import YamlCatalogoGateway
from src.adapters.cotizaciones.gateways.correo.smtp import CorreoSmtpGateway
from src.adapters.cotizaciones.gateways.estrategia_formulario import EstrategiaFormularioGateway
from src.adapters.cotizaciones.gateways.resenas.google_places import (
    ClientePlacesHttpGateway,
    ResenasGooglePlacesGateway,
    SinResenasGateway,
)
from src.adapters.cotizaciones.gateways.verificacion.turnstile import TurnstileHttpGateway
from src.application.cotizaciones.use_cases.clics_whatsapp import ContarClicWhatsappUseCase
from src.application.cotizaciones.use_cases.estimar_valor import EstimarValorConversionUseCase
from src.application.cotizaciones.use_cases.registrar_cotizacion import (
    Politica,
    RegistrarCotizacionUseCase,
)
from src.domain.compartido.ports import RelojGateway
from src.domain.compartido.value_objects import Catalogo
from src.domain.cotizaciones.entities import CANAL_FORMULARIO, Registro
from src.domain.cotizaciones.ports import (
    ConfiguracionDePreciosGateway,
    CorreoGateway,
    CotizacionesRepository,
    DespachadorGateway,
    FuenteResenasGateway,
    TurnstileGateway,
)
from src.infrastructure.cli.reloj import RelojSistema
from src.infrastructure.cli.version import commit_desplegado
from src.infrastructure.fastapi.dependencies import constructor_precios
from src.infrastructure.fastapi.dependencies.constructor_precios import SinConfiguracion
from src.infrastructure.fastapi.dependencies.despachador import DespachadorEnHilos
from src.infrastructure.fastapi.dependencies.endurecimiento import (
    LimiteCuerpo,
    NoGuardarEnCache,
    RequestIdMiddleware,
)
from src.infrastructure.fastapi.dependencies.ip_cliente import IpConfig, parsear_redes
from src.infrastructure.fastapi.dependencies.vigencia import VencimientoConversaciones
from src.infrastructure.fastapi.routers.cotizaciones import crear_router
from src.infrastructure.fastapi.routers.seguimiento import montar_seguimiento
from src.infrastructure.plantillas.entorno import renderizar as renderizar_plantilla
from src.infrastructure.settings.config import (
    RAIZ_REPO,
    Ajustes,
    cargar_ajustes,
    leer_variable_entorno,
)
from src.infrastructure.settings.logger import configurar_logging
from src.infrastructure.sqlite.models.utiles import sqlite_disponible
from src.infrastructure.sqlite.repositories.sqlite import RepositorioSQLite
from src.infrastructure.sqlite.repositories.vigencia import ActividadSQLite
from starlette.concurrency import run_in_threadpool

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


def construir_correo(ajustes: Ajustes) -> CorreoGateway | None:
    if not ajustes.mail_habilitado:
        return None
    return CorreoSmtpGateway(
        host=ajustes.smtp_host,
        puerto=ajustes.smtp_puerto,
        remitente=ajustes.mail_remitente,
        usuario=ajustes.smtp_usuario,
        contrasena=ajustes.smtp_contrasena.get_secret_value(),
        starttls=ajustes.smtp_starttls,
    )


def construir_fuente_resenas(ajustes: Ajustes) -> FuenteResenasGateway:
    """Google Places si hay clave y lugar; si no, o si el lugar no sirve, SinResenasGateway.

    Nunca impide arrancar: sin reseñas el front sigue sin la sección.
    """
    if not ajustes.google_place_id:
        return SinResenasGateway()
    try:
        cliente = ClientePlacesHttpGateway(
            ajustes.google_places_api_key.get_secret_value(),
            ajustes.google_place_id,
            timeout=ajustes.google_places_timeout_seg,
        )
    except ValueError:
        log.error("GOOGLE_PLACE_ID inválido: se usa SinResenasGateway")
        return SinResenasGateway()
    return ResenasGooglePlacesGateway(cliente)


def construir_verificador(ajustes: Ajustes) -> TurnstileGateway | None:
    """Turnstile si hay TURNSTILE_SECRET; sin él, None y el token no se exige."""
    secreto = ajustes.turnstile_secret.get_secret_value()
    if not secreto:
        return None
    return TurnstileHttpGateway(secreto, timeout=ajustes.turnstile_timeout_seg)


async def _error_interno(request: Request, exc: Exception) -> Response:
    """Error no previsto: el cliente recibe solo {"ok": false}. La traza va al log del servidor."""
    log.exception("error interno en %s", request.url.path)
    if request.url.path.startswith("/api"):
        return JSONResponse({"ok": False}, status_code=500)
    return PlainTextResponse("Error interno", status_code=500)


@asynccontextmanager
async def _ciclo_de_vida(
    _app: FastAPI, despachador: DespachadorGateway | None
) -> AsyncIterator[None]:
    """Al apagar se espera a los envíos en curso (#179). Lo que no alcanza queda pendiente."""
    yield
    if isinstance(despachador, DespachadorEnHilos):
        await run_in_threadpool(despachador.cerrar)


def _ip_config(ajustes: Ajustes) -> IpConfig:
    return IpConfig(
        confiar_proxy=ajustes.confiar_proxy,
        proxies=parsear_redes(ajustes.proxies_confiables),
    )


def _aviso_del_chat(ajustes: Ajustes) -> dict[str, str]:
    modulo = importlib.import_module("src.infrastructure.composicion.asistente")
    aviso: dict[str, str] = modulo.aviso_del_chat(ajustes)
    return aviso


def _config_publica(ajustes: Ajustes) -> dict[str, object]:
    return {
        "chatwoot_activo": bool(ajustes.chatwoot_url and ajustes.chatwoot_inbox_id),
        # «chatwoot»: el sitio no responde solo, atiende un operador. «local»: responde MadyBot.
        "modo_asistente": "chatwoot"
        if (ajustes.chatwoot_url and ajustes.chatwoot_inbox_id)
        else "local",
        "audio_habilitado": bool(ajustes.asistente_audio_modelo_ruta),
        "vista_previa_logo_habilitada": ajustes.asistente_vista_previa_logo_habilitada,
        **_aviso_del_chat(ajustes),
    }


def _verificador_db(repo: CotizacionesRepository) -> Callable[[], bool] | None:
    return partial(sqlite_disponible, repo._ruta) if isinstance(repo, RepositorioSQLite) else None


def crear_app(
    ajustes: Ajustes,
    *,
    repositorio: CotizacionesRepository | None = None,
    correo: CorreoGateway | None = None,
    reloj: RelojGateway | None = None,
    fuente_precios: ConfiguracionDePreciosGateway | None = None,
    despachador: DespachadorGateway | None = None,
    catalogo: Catalogo | None = None,
) -> FastAPI:
    """`fuente_precios` la arma la raíz de composición (`infrastructure.composicion`). Sin ella, los
    valores de las cotizaciones quedan null (SinPreciosGateway), como en las pruebas."""
    repo = repositorio or RepositorioSQLite(
        ajustes.ruta_base_datos, plazo_datos_meses=ajustes.retencion_cotizaciones_meses
    )
    catalogo = catalogo or YamlCatalogoGateway().cargar()
    fuente = fuente_precios or SinConfiguracion(catalogo)
    reloj = reloj or RelojSistema()
    caso = _caso(ajustes, repo, correo, reloj, fuente, catalogo, despachador)

    app = FastAPI(
        title="MadyPack · cotizaciones",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        lifespan=partial(_ciclo_de_vida, despachador=despachador),
    )
    commit = commit_desplegado(ajustes.commit, RAIZ_REPO / "VERSION")
    ip_config = _ip_config(ajustes)
    app.include_router(
        crear_router(
            caso,
            ip_config=ip_config,
            commit=commit,
            catalogo=catalogo,
            resenas=construir_fuente_resenas(ajustes),
            precios=fuente.resumen(),
            clics=ContarClicWhatsappUseCase(repo, reloj),
            configuracion=_config_publica(ajustes),
            verificar_db=_verificador_db(repo),
        )
    )
    importlib.import_module("src.infrastructure.composicion.csp").montar(app, ajustes, reloj)
    if ajustes.es_whatsapp is False:
        app.include_router(_router_asistente(ajustes, repo, reloj, fuente, catalogo, caso))
        app.add_middleware(
            VencimientoConversaciones,
            actividad=ActividadSQLite(ajustes.ruta_base_datos),
            plazo=timedelta(hours=ajustes.asistente_vigencia_horas),
            ahora=reloj.ahora,
        )
    montar_seguimiento(app, ajustes, reloj)
    # Cabeceras y límite de cuerpo para toda la app (el middleware más externo va último).
    app.add_middleware(NoGuardarEnCache)
    app.add_middleware(LimiteCuerpo)
    app.add_middleware(RequestIdMiddleware)
    app.add_exception_handler(Exception, _error_interno)
    _montar_frontend(app, ajustes)
    return app


def _router_asistente(
    ajustes: Ajustes,
    repo: CotizacionesRepository,
    reloj: RelojGateway,
    fuente: ConfiguracionDePreciosGateway | SinConfiguracion,
    catalogo: Catalogo,
    caso: RegistrarCotizacionUseCase,
) -> APIRouter:
    modulo = importlib.import_module("src.infrastructure.composicion.asistente")
    router: APIRouter = modulo.router_asistente(
        ajustes,
        repo,
        reloj,
        fuente.precios,
        catalogo,
        crear_hash_ip(_secreto(ajustes)),
        construir_verificador(ajustes),
        _ip_config(ajustes),
        registrar_cotizacion=caso,
    )
    return router


def _espejar_formulario_chatwoot(ajustes: Ajustes) -> Callable[[Registro], None] | None:
    if not ajustes.chatwoot_copiar_formulario:
        return None
    if not (ajustes.chatwoot_url and ajustes.chatwoot_inbox_id):
        return None
    modulo = importlib.import_module("src.infrastructure.composicion.asistente")
    espejo: Callable[[Registro], None] | None = modulo.espejo_formulario_chatwoot(ajustes)
    return espejo


def _caso(
    ajustes: Ajustes,
    repo: CotizacionesRepository,
    correo: CorreoGateway | None,
    reloj: RelojGateway | None,
    fuente: ConfiguracionDePreciosGateway | SinConfiguracion,
    catalogo: Catalogo,
    despachador: DespachadorGateway | None = None,
) -> RegistrarCotizacionUseCase:
    return RegistrarCotizacionUseCase(
        repositorio=repo,
        correo=correo if correo is not None else construir_correo(ajustes),
        reloj=reloj or RelojSistema(),
        hash_ip=crear_hash_ip(_secreto(ajustes)),
        politica=_politica(ajustes),
        catalogo=catalogo,
        estimador=EstimarValorConversionUseCase(
            {CANAL_FORMULARIO: EstrategiaFormularioGateway()}, fuente.precios
        ),
        verificador=construir_verificador(ajustes),
        despachador=despachador,
        al_registrar=_espejar_formulario_chatwoot(ajustes),
        renderizar_plantilla=renderizar_plantilla,
    )


def _politica(ajustes: Ajustes) -> Politica:
    return Politica(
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
        alicuota_iva=ajustes.alicuota_iva,
        modo_cta=ajustes.modo_cta,
    )


def _montar_frontend(app: FastAPI, ajustes: Ajustes) -> None:
    if ajustes.sirve_frontend:
        if ajustes.ruta_static.is_dir():
            app.mount("/assets", StaticFiles(directory=ajustes.ruta_static), name="assets")
        if ajustes.ruta_frontend.is_dir():
            app.mount("/", StaticFiles(directory=ajustes.ruta_frontend, html=True), name="web")
        else:
            log.warning("SERVIR_FRONTEND activo pero no existe la carpeta del frontend")


def crear_app_desde_entorno() -> FastAPI:
    """Entrada para uvicorn --factory. Lee el archivo de entorno y las variables de entorno.

    El archivo es .env, salvo que MADY_ARCHIVO_ENV indique otro. Las pruebas de punta
    a punta lo apuntan a una ruta inexistente para no depender de la configuración local."""
    ruta = leer_variable_entorno("MADY_ARCHIVO_ENV")
    ajustes = cargar_ajustes(Path(ruta) if ruta else None)
    configurar_logging(
        ajustes.nivel_log,
        entorno=ajustes.entorno,
        silenciar_assets=ajustes.entorno == "dev",
    )
    # La fuente de precios la arma la raíz de composición, cargada por nombre (PRECIOS_CONSTRUCTOR).
    # Sin la variable: SinPreciosGateway. Una configuración inválida impide arrancar.
    # Un catálogo ausente o inválido también impide arrancar.
    catalogo = YamlCatalogoGateway().cargar()
    fuente = constructor_precios.desde_entorno(
        leer_variable_entorno(constructor_precios.VARIABLE), catalogo
    )
    # Los mails se envían en hilos del proceso: la respuesta no espera al SMTP (#179).
    return crear_app(
        ajustes, fuente_precios=fuente, despachador=DespachadorEnHilos(), catalogo=catalogo
    )
