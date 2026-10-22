"""Rutas HTTP. Traducen la petición al caso de uso y el resultado a la respuesta del contrato."""

from __future__ import annotations

import re
from typing import Annotated, Any

from fastapi import APIRouter, Header, Request
from fastapi.responses import JSONResponse, RedirectResponse, Response

from cotizaciones.application.modelos import Resultado
from cotizaciones.application.registrar_cotizacion import Entrada, RegistrarCotizacion
from cotizaciones.domain.catalogo import CANTIDAD_MINIMA, LOGOS, MANIJAS, MEDIDAS, PAPELES

_CLAVE_IDEMPOTENCIA = re.compile(r"^[A-Za-z0-9._-]{8,128}$")
_PAGINA = "/index.html"


def _ip_cliente(request: Request, confiar_proxy: bool) -> str:
    if confiar_proxy:
        reenviada = request.headers.get("x-forwarded-for", "")
        if reenviada:
            # Apache agrega la IP del cliente al final de la lista.
            return reenviada.split(",")[-1].strip()
    return request.client.host if request.client else "desconocida"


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


def crear_router(caso: RegistrarCotizacion, confiar_proxy: bool, commit: str) -> APIRouter:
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
        formulario = await request.form()
        datos = {k: v for k, v in formulario.items() if isinstance(v, str)}
        try:
            tiempo = int(datos.get("t", "0") or 0)
        except ValueError:
            tiempo = 0
        clave = (
            idempotency_key
            if idempotency_key and _CLAVE_IDEMPOTENCIA.match(idempotency_key)
            else None
        )
        entrada = Entrada(
            datos=datos,
            ip=_ip_cliente(request, confiar_proxy),
            tiempo_relleno_ms=tiempo,
            clave_idempotencia=clave,
        )
        resultado = caso.ejecutar(entrada)
        if _quiere_json(request):
            return _respuesta_json(resultado)
        return _respuesta_sin_js(resultado)

    return router
