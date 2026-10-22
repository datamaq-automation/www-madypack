"""Rutas HTTP. Traducen la petición al caso de uso y el resultado a la respuesta del contrato."""

from __future__ import annotations

import re
from typing import Annotated, Any

from fastapi import APIRouter, Header, Request
from fastapi.responses import JSONResponse, RedirectResponse, Response
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException as ErrorHttpStarlette

from cotizaciones.adapters.api.endurecimiento import MAX_CAMPOS, MAX_PARTE_BYTES
from cotizaciones.adapters.api.ip_cliente import IpConfig, ip_del_cliente
from cotizaciones.application.modelos import Resultado
from cotizaciones.application.registrar_cotizacion import Entrada, RegistrarCotizacion
from cotizaciones.domain.catalogo import CANTIDAD_MINIMA, LOGOS, MANIJAS, MEDIDAS, PAPELES

_CLAVE_IDEMPOTENCIA = re.compile(r"^[A-Za-z0-9._-]{8,128}$")
_PAGINA = "/index.html"


def _quiere_json(request: Request) -> bool:
    return "application/json" in request.headers.get("accept", "")


def _respuesta_json(resultado: Resultado) -> JSONResponse:
    cuerpo: dict[str, Any] = {"ok": resultado.ok}
    if resultado.errores:
        cuerpo["errores"] = list(resultado.errores)
    return JSONResponse(cuerpo, status_code=resultado.codigo)


def _respuesta_sin_js(resultado: Resultado) -> RedirectResponse:
    """Camino sin JavaScript: vuelve a la página y muestra el mensaje (P7)."""
    marca = "enviado=1" if resultado.ok else "error=1"
    return RedirectResponse(f"{_PAGINA}?{marca}#cotizar", status_code=303)


async def _recibir_cotizacion(
    request: Request,
    caso: RegistrarCotizacion,
    ip_config: IpConfig,
    idempotency_key: str | None,
) -> Response:
    """Lógica única del formulario. La usan /api/cotizaciones y /enviar.php (compatibilidad), así
    que ambas rutas comparten validación, antispam, idempotencia y contador por hora.
    El caso de uso (SMTP y SQLite, bloqueantes) corre en el threadpool: un correo lento no frena
    a las demás peticiones del proceso."""
    try:
        formulario = await request.form(
            max_fields=MAX_CAMPOS, max_files=0, max_part_size=MAX_PARTE_BYTES
        )
    except ErrorHttpStarlette as exc:
        # Starlette convierte MultiPartException en 400 dentro de FastAPI: demasiados campos,
        # un archivo o una parte enorme. Lo que llegue por acá es un formulario que no admitimos.
        if exc.status_code != 400:
            raise
        if _quiere_json(request):
            return JSONResponse({"ok": False, "errores": ["campos"]}, status_code=422)
        return RedirectResponse(f"{_PAGINA}?error=1#cotizar", status_code=303)
    datos = {k: v for k, v in formulario.items() if isinstance(v, str)}
    try:
        tiempo = int(datos.get("t", "0") or 0)
    except ValueError:
        tiempo = 0
    clave = (
        idempotency_key if idempotency_key and _CLAVE_IDEMPOTENCIA.match(idempotency_key) else None
    )
    entrada = Entrada(
        datos=datos,
        ip=ip_del_cliente(
            request.client.host if request.client else "",
            request.headers.get("x-forwarded-for"),
            ip_config.confiar_proxy,
            ip_config.proxies,
        ),
        tiempo_relleno_ms=tiempo,
        clave_idempotencia=clave,
    )
    resultado = await run_in_threadpool(caso.ejecutar, entrada)
    if _quiere_json(request):
        return _respuesta_json(resultado)
    return _respuesta_sin_js(resultado)


def crear_router(caso: RegistrarCotizacion, ip_config: IpConfig, commit: str) -> APIRouter:
    router = APIRouter(prefix="/api")

    @router.get("/salud")
    def salud() -> dict[str, str]:
        # Solo lo necesario para verificar un despliegue: sin rutas ni versiones de librerías.
        return {"estado": "ok", "commit": commit}

    @router.get("/medidas")
    def medidas() -> dict[str, object]:
        return {
            "medidas": list(MEDIDAS),
            "manijas": list(MANIJAS),
            "papeles": list(PAPELES),
            "logos": list(LOGOS),
            "cantidad_minima": CANTIDAD_MINIMA,
        }

    @router.get("/cotizaciones", include_in_schema=False)
    def sin_formulario() -> RedirectResponse:
        return RedirectResponse(f"{_PAGINA}#cotizar", status_code=303)

    @router.post("/cotizaciones")
    async def crear_cotizacion(
        request: Request,
        idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
    ) -> Response:
        return await _recibir_cotizacion(request, caso, ip_config, idempotency_key)

    return router


def crear_router_compatibilidad(caso: RegistrarCotizacion, ip_config: IpConfig) -> APIRouter:
    """Ruta /enviar.php: lo que el formulario de la página usa hoy. Es un alias del mismo handler,
    no una redirección (una redirección perdería el cuerpo del POST). Solo compatibilidad."""
    router = APIRouter()

    @router.get("/enviar.php", include_in_schema=False)
    def sin_formulario_compat() -> RedirectResponse:
        return RedirectResponse(f"{_PAGINA}#cotizar", status_code=303)

    @router.post("/enviar.php", include_in_schema=False)
    async def enviar_compat(
        request: Request,
        idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
    ) -> Response:
        return await _recibir_cotizacion(request, caso, ip_config, idempotency_key)

    return router
