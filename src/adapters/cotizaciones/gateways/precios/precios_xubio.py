# SPDX-License-Identifier: AGPL-3.0-or-later
# src/adapters/cotizaciones/gateways/precios/precios_xubio.py
"""Fuente de precios desde `xubio-api` (SPEC 09). Solo lectura, con timeout corto y caché.

Pide `GET /v1/listas-precio/{id}` (bearer) y busca el precio por `codigo` del producto
(BOLSA-NNN), no por id: el id de la copia es simulado. Nunca lanza: si `xubio-api` no responde o
el dato no sirve, devuelve None y el valor de la cotización queda null. Sin IVA definido
(`iva` null) no hay precios.
"""

from __future__ import annotations

import json
import logging
import time
import urllib.request
from collections.abc import Callable, Mapping
from decimal import Decimal
from typing import Any

from src.adapters.cotizaciones.gateways.precios.correspondencia import CorrespondenciaGateway
from src.domain.compartido.value_objects import Cantidad, Combinacion

log = logging.getLogger(__name__)

MONEDA = "ARS"


class ErrorListaPrecios(Exception):
    """No se pudo leer la lista de precios de xubio-api."""


class ClienteXubioHttpGateway:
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


class PreciosXubioGateway:
    origen = "xubio"

    def __init__(
        self,
        cliente: Any,
        correspondencia: CorrespondenciaGateway,
        ttl: float = 300.0,
        ttl_error: float = 30.0,
        reloj: Callable[[], float] = time.monotonic,
    ) -> None:
        self._cliente = cliente
        self._corr = correspondencia
        self._ttl = ttl
        self._ttl_error = ttl_error
        self._reloj = reloj
        self._precios: dict[str, Decimal] = {}
        self._vence = float("-inf")
        self._consulta = "pendiente"  # pendiente | ok | sin_respuesta | sin_lista_precio

    def estado(self) -> str:
        """Último resultado de la consulta a xubio-api. No tiene valores ni credenciales."""
        return self._consulta

    def precio_unitario(self, combinacion: Combinacion, cantidad: Cantidad) -> Decimal | None:
        sku = self._corr.sku(
            combinacion
        )  # clave de búsqueda: el SKU propio (migración desde BOLSA-NNN)
        if sku is None:
            return None
        return self._tabla().get(sku)

    def _tabla(self) -> dict[str, Decimal]:
        ahora = self._reloj()
        if ahora < self._vence:
            return self._precios
        lista_id = self._corr.lista_precio_id
        try:
            if lista_id is None:
                self._consulta = "sin_lista_precio"
                raise ErrorListaPrecios("lista_precio_id sin configurar")
            self._precios = _precios_de(self._cliente.lista(lista_id))
            self._consulta = "ok"
            self._vence = ahora + self._ttl
        except ErrorListaPrecios as error:
            if self._consulta != "sin_lista_precio":
                self._consulta = "sin_respuesta"
            log.warning("sin lista de precios de xubio-api: %s", error)
            self._vence = ahora + self._ttl_error  # se conserva la última tabla buena, si hay
        return self._precios


def _precios_de(lista: Mapping[str, Any]) -> dict[str, Decimal]:
    if lista.get("moneda") != MONEDA:
        raise ErrorListaPrecios(f"moneda {lista.get('moneda')!r}, se espera {MONEDA}")
    if lista.get("iva") is None:
        # Sin alícuota definida por el dueño, la lista no está validada: no se usa.
        raise ErrorListaPrecios("alícuota de IVA sin definir")
    tabla: dict[str, Decimal] = {}
    for item in lista.get("items") or []:
        codigo, precio = item.get("codigo"), item.get("precio")
        if isinstance(codigo, str) and isinstance(precio, (int, float)) and precio > 0:
            tabla[codigo] = Decimal(str(precio))
    return tabla
