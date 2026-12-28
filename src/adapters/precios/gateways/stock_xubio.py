# SPDX-License-Identifier: AGPL-3.0-or-later
# src/adapters/precios/gateways/stock_xubio.py
"""Lectura de saldos por GET /API/1.1/productoStock (StockRepository), sin parámetros.

La réplica no aplica fecha ni depósito: no se envían. El cruce por nombre es en cliente.
Tolera arreglo o paginado (desvío, #149). Un 401 da mensaje claro sin token.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from collections.abc import Callable
from decimal import Decimal, InvalidOperation
from typing import Any

from src.domain.precios.value_objects import SaldoStock

RUTA = "/API/1.1/productoStock"


class ErrorStockXubio(RuntimeError):
    """La lectura de stock falló. Nunca muestra el token ni el cuerpo."""


class StockXubioGateway:
    def __init__(
        self,
        base_url: str,
        token: str,
        *,
        timeout: float = 2.0,
        abrir: Callable[..., Any] = urllib.request.urlopen,
    ) -> None:
        self._base = base_url.rstrip("/")
        self._token = token
        self._timeout = timeout
        self._abrir = abrir

    def saldos(self) -> list[SaldoStock]:
        return [s for s in (_saldo(c) for c in self._pedir()) if s is not None]

    def por_nombre(self, nombre: str) -> SaldoStock | None:
        return next((s for s in self.saldos() if s.nombre == nombre.strip()), None)

    def _pedir(self) -> list[Any]:
        pedido = urllib.request.Request(
            self._base + RUTA,
            headers={"Authorization": f"Bearer {self._token}", "Accept": "application/json"},
        )
        try:
            with self._abrir(pedido, timeout=self._timeout) as respuesta:
                datos = json.load(respuesta)
        except urllib.error.HTTPError as error:
            if error.code == 401:
                raise ErrorStockXubio("no autorizado (401): revisar XUBIO_API_TOKEN") from None
            raise ErrorStockXubio(f"HTTP {error.code}") from None
        except Exception as error:  # red, JSON: nunca se muestra el token
            raise ErrorStockXubio(type(error).__name__) from None
        if isinstance(datos, dict) and isinstance(datos.get("registros"), list):
            registros: list[Any] = datos["registros"]
            return registros
        if isinstance(datos, list):
            return datos
        raise ErrorStockXubio("respuesta inesperada")


def _saldo(crudo: Any) -> SaldoStock | None:
    """Un saldo con nombre de texto, o None si no sirve. El stock no numérico queda None."""
    if not isinstance(crudo, dict) or not isinstance(crudo.get("nombre"), str):
        return None
    stock: Decimal | None = None
    try:
        stock = Decimal(str(crudo["stock"])) if crudo.get("stock") is not None else None
    except (InvalidOperation, ValueError):
        stock = None
    activo = crudo.get("activo")
    return SaldoStock(
        nombre=crudo["nombre"].strip(),
        stock=stock,
        activo=activo if isinstance(activo, bool) else None,
    )
