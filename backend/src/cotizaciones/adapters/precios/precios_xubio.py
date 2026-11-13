"""Fuente de precios desde `xubio-api` (SPEC 09). Solo lectura, con timeout corto y caché.

Pide `GET /v1/listas-precio/{id}` (bearer) y busca el precio por `producto_id`. Nunca lanza:
si `xubio-api` no responde o el dato no sirve, devuelve None y el valor de la cotización queda null.
Pendiente (D-09-3): el contrato de `xubio-api` no dice si el precio de la lista incluye IVA.
"""

from __future__ import annotations

import json
import logging
import time
import urllib.request
from collections.abc import Callable, Mapping
from decimal import Decimal
from typing import Any

from catalogo.valores import Cantidad, Combinacion
from cotizaciones.adapters.precios.correspondencia import Correspondencia

log = logging.getLogger(__name__)

MONEDA = "ARS"


class ErrorListaPrecios(Exception):
    """No se pudo leer la lista de precios de xubio-api."""


class ClienteXubioHttp:
    def __init__(
        self,
        base_url: str,
        token: str,
        timeout: float = 2.0,
        abrir: Callable[..., Any] = urllib.request.urlopen,
    ) -> None:
        self._base = base_url.rstrip("/")
        self._token = token
        self._timeout = timeout
        self._abrir = abrir

    def lista(self, lista_id: int) -> Mapping[str, Any]:
        pedido = urllib.request.Request(
            f"{self._base}/v1/listas-precio/{lista_id}",
            headers={"Authorization": f"Bearer {self._token}", "Accept": "application/json"},
        )
        try:
            with self._abrir(pedido, timeout=self._timeout) as respuesta:
                datos = json.load(respuesta)
        except Exception as error:  # red, HTTP, JSON: todo es "sin lista", sin filtrar el token
            raise ErrorListaPrecios(type(error).__name__) from None
        if not isinstance(datos, Mapping):
            raise ErrorListaPrecios("respuesta inesperada")
        return datos


class PreciosXubio:
    origen = "xubio"

    def __init__(
        self,
        cliente: Any,
        correspondencia: Correspondencia,
        ttl: float = 300.0,
        ttl_error: float = 30.0,
        reloj: Callable[[], float] = time.monotonic,
    ) -> None:
        self._cliente = cliente
        self._corr = correspondencia
        self._ttl = ttl
        self._ttl_error = ttl_error
        self._reloj = reloj
        self._precios: dict[int, Decimal] = {}
        self._vence = float("-inf")

    def precio_unitario(self, combinacion: Combinacion, cantidad: Cantidad) -> Decimal | None:
        producto = self._corr.producto_id(combinacion)
        if producto is None:
            return None
        return self._tabla().get(producto)

    def _tabla(self) -> dict[int, Decimal]:
        ahora = self._reloj()
        if ahora < self._vence:
            return self._precios
        lista_id = self._corr.lista_precio_id
        try:
            if lista_id is None:
                raise ErrorListaPrecios("lista_precio_id sin configurar")
            self._precios = _precios_de(self._cliente.lista(lista_id))
            self._vence = ahora + self._ttl
        except ErrorListaPrecios as error:
            log.warning("sin lista de precios de xubio-api: %s", error)
            self._vence = ahora + self._ttl_error  # se conserva la última tabla buena, si hay
        return self._precios


def _precios_de(lista: Mapping[str, Any]) -> dict[int, Decimal]:
    if lista.get("moneda") != MONEDA:
        raise ErrorListaPrecios(f"moneda {lista.get('moneda')!r}, se espera {MONEDA}")
    tabla: dict[int, Decimal] = {}
    for item in lista.get("items") or []:
        producto, precio = item.get("producto_id"), item.get("precio")
        if isinstance(producto, int) and isinstance(precio, (int, float)) and precio > 0:
            tabla[producto] = Decimal(str(precio))
    return tabla
