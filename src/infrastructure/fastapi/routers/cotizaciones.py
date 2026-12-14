# SPDX-License-Identifier: AGPL-3.0-or-later
"""Rutas HTTP. Traducen la petición al caso de uso y el resultado a la respuesta del contrato."""

from __future__ import annotations

import logging
import re
from collections.abc import Callable, Mapping
from dataclasses import asdict, replace
from typing import Annotated, Any

from fastapi import APIRouter, Header, Request
from fastapi.responses import JSONResponse, RedirectResponse, Response
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import FormData
from starlette.exceptions import HTTPException as ErrorHttpStarlette

from adapters.cotizaciones.view_models.presentacion import PRESENTACION_VIGENTE
from application.cotizaciones.dtos import CanalEntrada, Resultado
from application.cotizaciones.gateways import FuenteResenas
from application.cotizaciones.mappers.mensajes import url_whatsapp
from application.cotizaciones.use_cases.clics_whatsapp import ContarClicWhatsapp
from application.cotizaciones.use_cases.registrar_cotizacion import Entrada, RegistrarCotizacion
from domain.catalogo.value_objects import CANTIDAD_MINIMA, LOGOS, MANIJAS, MEDIDAS, PAPELES
from domain.cotizaciones.value_objects import DesgloseIva, Resenas
from infrastructure.fastapi.endurecimiento import MAX_CAMPOS, MAX_PARTE_BYTES
from infrastructure.fastapi.ip_cliente import IpConfig, ip_del_cliente

log = logging.getLogger("cotizaciones")
_CLAVE_IDEMPOTENCIA = re.compile(r"^[A-Za-z0-9._-]{8,128}$")
_PAGINA = "/index.html"


def _quiere_json(request: Request) -> bool:
    return "application/json" in request.headers.get("accept", "")


def _respuesta_json(resultado: Resultado) -> JSONResponse:
    cuerpo: dict[str, Any] = {"ok": resultado.ok}
    if resultado.errores:
        cuerpo["errores"] = list(resultado.errores)
    if resultado.ok:
        # `valor_estimado`: ARS sin IVA, redondeado a la centena, o null sin precio (SPEC 09).
        # `id_transaccion`: id de la cotización, para que la medición no cuente dos veces.
        # Lo que se publica lo decide la presentación vigente (hoy: el neto, como antes).
        desglose = resultado.desglose or DesgloseIva.desde_neto(resultado.valor_estimado, None)
        publicado = PRESENTACION_VIGENTE.valor_publico(desglose)
        cuerpo["valor_estimado"] = None if publicado is None else int(publicado)
        cuerpo["id_transaccion"] = resultado.id
    cabeceras = {}
    if resultado.retry_after_seg is not None:
        cabeceras["Retry-After"] = str(resultado.retry_after_seg)
    return JSONResponse(cuerpo, status_code=resultado.codigo, headers=cabeceras or None)


# Sección de la página a la que vuelve el camino sin JavaScript, según el canal.
_ANCLA: dict[CanalEntrada, str] = {
    "formulario": "cotizar",
    "correo": "escribinos",
    "asistente": "cotizar",
}


def motivo_de_error(resultado: Resultado) -> str:
    """Motivo del rechazo para el camino sin JavaScript. Solo el código de motivo, nunca datos."""
    if resultado.codigo == 429:
        return "limite"
    if resultado.codigo == 500:
        return "servidor"
    if "minimo" in resultado.errores:
        return "minimo"
    if "verificacion" in resultado.errores:
        return "verificacion"
    if resultado.codigo == 422:
        return "campos"
    return ""


def _marca_de_error(motivo: str = "") -> str:
    return f"error={motivo}" if motivo else "error=1"


def _respuesta_sin_js(resultado: Resultado, ancla: str = "cotizar") -> RedirectResponse:
    """Camino sin JavaScript: vuelve a la página y muestra el mensaje (P7). El motivo viaja en el
    redirect (?error=minimo|campos|limite|verificacion|servidor) para medir por qué no se envió."""
    marca = "enviado=1" if resultado.ok else _marca_de_error(motivo_de_error(resultado))
    return RedirectResponse(f"{_PAGINA}?{marca}#{ancla}", status_code=303)


async def _recibir_cotizacion(
    request: Request,
    caso: RegistrarCotizacion,
    ip_config: IpConfig,
    idempotency_key: str | None,
    canal: CanalEntrada = "formulario",
) -> Response:
    """Lógica del formulario de /api/cotizaciones: validación, antispam, idempotencia y contador por
    hora. El caso de uso (SMTP y SQLite, bloqueantes) corre en el threadpool: un correo lento no
    frena a las demás peticiones del proceso."""
    formulario = await _leer_formulario(request)
    if isinstance(formulario, Response):
        return formulario
    datos = {k: v for k, v in formulario.items() if isinstance(v, str)}
    entrada = replace(_entrada(request, datos, idempotency_key, ip_config), canal_entrada=canal)
    resultado = await run_in_threadpool(caso.ejecutar, entrada)
    if _quiere_json(request):
        return _respuesta_json(resultado)
    return _respuesta_sin_js(resultado, _ANCLA[canal])


async def _leer_formulario(request: Request) -> FormData | Response:
    """El formulario, o la respuesta de rechazo si Starlette no lo admite (campos o partes)."""
    try:
        return await request.form(max_fields=MAX_CAMPOS, max_files=0, max_part_size=MAX_PARTE_BYTES)
    except ErrorHttpStarlette as exc:
        # Starlette convierte MultiPartException en 400 dentro de FastAPI. Lo que llegue acá es un
        # formulario que no admitimos.
        if exc.status_code != 400:
            raise
        if _quiere_json(request):
            return JSONResponse({"ok": False, "errores": ["campos"]}, status_code=422)
        return RedirectResponse(f"{_PAGINA}?error=campos#cotizar", status_code=303)


def _entrada(
    request: Request,
    datos: dict[str, str],
    idempotency_key: str | None,
    ip_config: IpConfig,
) -> Entrada:
    try:
        tiempo = int(datos.get("t", "0") or 0)
    except ValueError:
        tiempo = 0
    clave = (
        idempotency_key if idempotency_key and _CLAVE_IDEMPOTENCIA.match(idempotency_key) else None
    )
    return Entrada(
        datos=datos,
        ip=ip_del_cliente(
            request.client.host if request.client else "",
            request.headers.get("x-forwarded-for"),
            ip_config.confiar_proxy,
            ip_config.proxies,
        ),
        tiempo_relleno_ms=tiempo,
        exige_tiempo=_quiere_json(request),
        token_verificacion=datos.get("cf-turnstile-response", ""),
        clave_idempotencia=clave,
    )


def crear_router(
    caso: RegistrarCotizacion,
    ip_config: IpConfig,
    commit: str,
    resenas: FuenteResenas | None = None,
    precios: Mapping[str, object] | None = None,
    clics: ContarClicWhatsapp | None = None,
    configuracion: Mapping[str, object] | None = None,
    consultas: bool = False,
    verificar_db: Callable[[], bool] | None = None,
) -> APIRouter:
    router = APIRouter(prefix="/api")
    _rutas_publicas(router, commit, resenas, precios, configuracion, verificar_db)
    _rutas_de_redireccion(router, clics)
    _rutas_de_cotizacion(router, caso, ip_config, consultas)
    return router


def _rutas_publicas(
    router: APIRouter,
    commit: str,
    resenas: FuenteResenas | None,
    precios: Mapping[str, object] | None,
    configuracion: Mapping[str, object] | None,
    verificar_db: Callable[[], bool] | None = None,
) -> None:
    @router.api_route("/health", methods=["GET", "HEAD"])
    def salud() -> Response:
        # Solo lo necesario para verificar un despliegue: sin rutas ni versiones de librerías.
        # `precios`: qué fuente está activa y cuántas combinaciones tienen precio. Sin costos.
        if verificar_db is not None and not verificar_db():
            return JSONResponse({"estado": "no_disponible", "commit": commit}, status_code=503)
        return JSONResponse({"estado": "ok", "commit": commit, "precios": dict(precios or {})})

    @router.api_route("/configuracion", methods=["GET", "HEAD"])
    def configuracion_del_sitio() -> dict[str, object]:
        """Lo que el frontend necesita del backend para el CTA. Sin token ni secretos."""
        return dict(configuracion or {"widget": None})

    @router.api_route("/resenas", methods=["GET", "HEAD"])
    def resenas_de_google() -> dict[str, object]:
        """Reseñas para la sección de opiniones. Sin fuente o ante cualquier error: lista vacía."""
        try:
            datos = resenas.obtener() if resenas is not None else Resenas.vacia()
        except Exception:
            log.exception("no se pudieron obtener las reseñas")
            datos = Resenas.vacia()
        return {
            "promedio": datos.promedio,
            "total": datos.total,
            "url": datos.url,
            "resenas": [asdict(r) for r in datos.resenas],
        }

    @router.api_route("/medidas", methods=["GET", "HEAD"])
    def medidas() -> dict[str, object]:
        return {
            "medidas": list(MEDIDAS),
            "manijas": list(MANIJAS),
            "papeles": list(PAPELES),
            "logos": list(LOGOS),
            "cantidad_minima": CANTIDAD_MINIMA,
        }


def _rutas_de_redireccion(router: APIRouter, clics: ContarClicWhatsapp | None) -> None:
    @router.get("/cotizaciones", include_in_schema=False)
    def sin_formulario() -> RedirectResponse:
        return RedirectResponse(f"{_PAGINA}#cotizar", status_code=303)

    @router.api_route("/whatsapp", methods=["GET", "HEAD"], include_in_schema=False)
    def whatsapp(request: Request) -> RedirectResponse:
        # El sitio enlaza acá; la URL con el mensaje predefinido se arma una sola vez en el backend.
        # Solo GET cuenta un clic (SPEC 20): HEAD lo usan las vistas previas y los verificadores.
        if clics is not None and request.method == "GET":
            q = request.query_params
            clics.ejecutar(q.get("utm_source", ""), q.get("utm_medium", ""), q.get("gclid", ""))
        return RedirectResponse(url_whatsapp(), status_code=302)


def _rutas_de_cotizacion(
    router: APIRouter, caso: RegistrarCotizacion, ip_config: IpConfig, consultas: bool
) -> None:
    @router.post("/cotizaciones")
    async def crear_cotizacion(
        request: Request,
        idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
    ) -> Response:
        rechazo = _rechazo_de_otro_sitio(request, "cotizar")
        if rechazo is not None:
            return rechazo
        return await _recibir_cotizacion(request, caso, ip_config, idempotency_key)

    if not consultas:
        return  # «Escribinos» solo existe en el modo asistido del CTA (ES_WHATSAPP=false)

    @router.post("/consultas")
    async def crear_consulta(
        request: Request,
        idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
    ) -> Response:
        # «Escribinos» (SPEC 20): las mismas protecciones que /cotizaciones, canal «correo».
        rechazo = _rechazo_de_otro_sitio(request, "escribinos")
        if rechazo is not None:
            return rechazo
        return await _recibir_cotizacion(request, caso, ip_config, idempotency_key, "correo")


def _rechazo_de_otro_sitio(request: Request, ancla: str) -> Response | None:
    """Un formulario de otro sitio no puede disparar un envío desde el navegador de un visitante.
    Sin la cabecera (clientes que no son navegadores) no se bloquea."""
    if request.headers.get("sec-fetch-site", "").lower() != "cross-site":
        return None
    if _quiere_json(request):
        return JSONResponse({"ok": False, "errores": ["origen"]}, status_code=403)
    return RedirectResponse(f"{_PAGINA}?error=1#{ancla}", status_code=303)
