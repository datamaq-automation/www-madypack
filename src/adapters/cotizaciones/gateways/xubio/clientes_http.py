# SPDX-License-Identifier: AGPL-3.0-or-later
# src/adapters/cotizaciones/gateways/xubio/clientes_http.py
"""Lectura de clientes contra la réplica (GET /v2/clienteBean), por el puerto ClientesGateway.

El filtro numeroIdentificacion no se confía al servidor: se comprueba del lado cliente contra `cuit`
(supuesto a confirmar con Xubio real, #149). Paginado: pagina desde 1 hasta agotar el total.
El alta de clientes no está confirmada en el contrato: queda explícitamente sin implementar.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from src.domain.cotizaciones.entities import Cliente

RUTA = "/v2/clienteBean"
MAX_PAGINAS = 50


@dataclass(frozen=True, slots=True)
class _ClienteLeido:
    """Lo que la réplica devuelve de un cliente: cliente_id y usr_code (código de usuario)."""

    cliente_id: int
    nombre: str | None
    cuit: str | None
    usr_code: str | None


class ErrorClientesXubio(RuntimeError):
    """La lectura de clientes falló. Nunca muestra el token ni el cuerpo de la respuesta."""


class ClientesXubioHttpGateway:
    def __init__(
        self,
        base_url: str,
        token: str,
        *,
        timeout: float = 2.0,
        limite: int = 100,
        abrir: Callable[..., Any] = urllib.request.urlopen,
    ) -> None:
        self._base = base_url.rstrip("/")
        self._token = token
        self._timeout = timeout
        self._limite = limite
        self._abrir = abrir

    def buscar(self, identificacion: str) -> str | None:
        encontrado = self.cliente_por_cuit(identificacion)
        return None if encontrado is None else str(encontrado.cliente_id)

    def cliente_por_cuit(self, cuit: str) -> _ClienteLeido | None:
        objetivo = cuit.strip()
        for pagina in range(1, MAX_PAGINAS + 1):
            datos = self._pedir(pagina)
            registros = datos.get("registros") or []
            for cliente in registros:
                if isinstance(cliente, dict) and str(cliente.get("cuit", "")).strip() == objetivo:
                    return _cliente_leido(cliente)
            paginado = datos.get("paginado") or {}
            total = paginado.get("totalDeRegistros", 0)
            if not registros or pagina * self._limite >= total:
                return None
        return None

    def crear(self, cliente: Cliente) -> str:
        raise ErrorClientesXubio("el alta de clientes no está confirmada en el contrato (#149)")

    def _pedir(self, pagina: int) -> dict[str, Any]:
        query = urllib.parse.urlencode({"pagina": pagina, "limitePagina": self._limite})
        pedido = urllib.request.Request(
            f"{self._base}{RUTA}?{query}",
            headers={"Authorization": f"Bearer {self._token}", "Accept": "application/json"},
        )
        try:
            with self._abrir(pedido, timeout=self._timeout) as respuesta:
                datos = json.load(respuesta)
        except urllib.error.HTTPError as error:
            if error.code == 401:
                raise ErrorClientesXubio("no autorizado (401): revisar XUBIO_API_TOKEN") from None
            raise ErrorClientesXubio(f"HTTP {error.code}") from None
        except Exception as error:  # red, JSON: sin datos; nunca se muestra el token
            raise ErrorClientesXubio(type(error).__name__) from None
        if not isinstance(datos, dict):
            raise ErrorClientesXubio("respuesta inesperada")
        return datos


def _cliente_leido(crudo: dict[str, Any]) -> _ClienteLeido:
    def texto(clave: str) -> str | None:
        valor = crudo.get(clave)
        return valor if isinstance(valor, str) else None

    return _ClienteLeido(
        cliente_id=int(crudo["cliente_id"]),
        nombre=texto("nombre"),
        cuit=texto("cuit"),
        usr_code=texto("usrCode"),
    )
