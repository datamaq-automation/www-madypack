# SPDX-License-Identifier: AGPL-3.0-or-later
# src/adapters/precios/gateways/productos_xubio.py
"""Lectura de productos por GET /API/1.1/ProductoVentaBean (ProductosRepository).

La réplica devuelve arreglo (desvío, #149) y no filtra: el código se filtra en cliente.
Forma oficial (swagger 1.1): `activo` y `categoria` son enteros y `unidadMedida`, un objeto.
Tolera objeto o arreglo. Un 401 da mensaje claro sin token.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from collections.abc import Callable
from typing import Any

from src.domain.precios.value_objects import Producto

RUTA = "/API/1.1/ProductoVentaBean"


class ErrorProductosXubio(RuntimeError):
    """La lectura de productos falló. Nunca muestra el token ni el cuerpo."""


class ProductosXubioGateway:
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

    def listar(self) -> list[Producto]:
        return [p for p in (_producto(c) for c in self._pedir()) if p is not None]

    def por_codigo(self, codigo: str) -> Producto | None:
        return next((p for p in self.listar() if p.codigo == codigo.strip()), None)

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
                raise ErrorProductosXubio("no autorizado (401): revisar XUBIO_API_TOKEN") from None
            raise ErrorProductosXubio(f"HTTP {error.code}") from None
        except Exception as error:  # red, JSON: nunca se muestra el token
            raise ErrorProductosXubio(type(error).__name__) from None
        if isinstance(datos, dict):
            return [datos]
        if isinstance(datos, list):
            return datos
        raise ErrorProductosXubio("respuesta inesperada")


def _producto(crudo: Any) -> Producto | None:
    """Un producto con código de texto, o None si no sirve. Los campos que faltan quedan None."""
    if not isinstance(crudo, dict) or not isinstance(crudo.get("codigo"), str):
        return None
    tasa = crudo.get("tasaIva")
    porcentaje = tasa.get("porcentaje") if isinstance(tasa, dict) else None
    unidad = crudo.get("unidadMedida")
    nombre_unidad = unidad.get("nombre") if isinstance(unidad, dict) else None
    categoria = _entero(crudo.get("categoria"))
    activo = _entero(crudo.get("activo"))
    return Producto(
        codigo=crudo["codigo"].strip(),
        nombre=crudo.get("nombre") if isinstance(crudo.get("nombre"), str) else None,
        unidad_medida=nombre_unidad if isinstance(nombre_unidad, str) else None,
        categoria=str(categoria) if categoria is not None else None,
        tasa_iva=str(porcentaje) if porcentaje is not None else None,
        activo=bool(activo) if activo in (0, 1) else None,
        productoid=_entero(crudo.get("productoid")),
    )


def _entero(valor: Any) -> int | None:
    """El swagger declara enteros; un booleano no cuenta como entero."""
    return valor if isinstance(valor, int) and not isinstance(valor, bool) else None
