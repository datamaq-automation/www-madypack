# SPDX-License-Identifier: AGPL-3.0-or-later
# src/adapters/cotizaciones/gateways/precios/cliente_xubio_oficial.py
"""Cliente de la API oficial de Xubio 1.1 para la lista de precios (anticorrupción).

Traduce el bean oficial `listaPrecioBean` a la forma normalizada que consume `PreciosXubioGateway`:
    {"moneda": "ARS", "iva": 21, "items": [{"codigo": "120819M100CML", "precio": 100.0}, ...]}
Así, cuando cambie la fuente (simulador u API oficial), solo cambia XUBIO_API_URL.

Reglas:
- GET {base}/API/1.1/listaPrecioBean/{id}. Solo lectura.
- Acepta el bean directo o envuelto en {"datos": ...} (forma del simulador).
- Un 404 es «sin dato»: se informa como ErrorListaPrecios, nunca como precio cero.
- Ítems sin código o con precio no positivo se descartan; no se inventa nada.
- Nunca aparece el token en mensajes de error.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping
from typing import Any

from src.adapters.cotizaciones.gateways.precios.precios_xubio import ErrorListaPrecios

RUTA = "/API/1.1/listaPrecioBean/{id}"


class ClienteXubioOficialGateway:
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
            self._base + RUTA.format(id=lista_id),
            headers={"Authorization": f"Bearer {self._token}", "Accept": "application/json"},
        )
        try:
            with self._abrir(pedido, timeout=self._timeout) as respuesta:
                bean = json.load(respuesta)
        except urllib.error.HTTPError as error:
            if error.code == 404:
                raise ErrorListaPrecios("sin dato: lista o ruta no disponible") from None
            if error.code == 401:
                raise ErrorListaPrecios("no autorizado (401): revisar XUBIO_API_TOKEN") from None
            raise ErrorListaPrecios(f"HTTP {error.code}") from None
        except Exception as error:  # red, JSON: sin lista; nunca se muestra el token
            raise ErrorListaPrecios(type(error).__name__) from None
        return traducir_lista_precio_bean(bean, lista_id=lista_id)


def traducir_lista_precio_bean(bean: Any, lista_id: int | None = None) -> dict[str, Any]:
    """Bean oficial (o envuelto en «datos») → forma normalizada. Sin datos válidos: error.

    La réplica devuelve un arreglo de listas (desvío conocido, a confirmar con #149): se toma la que
    tenga listaPrecioID igual al pedido; si no está, es «sin dato».
    """
    if isinstance(bean, list):
        bean = next(
            (
                b
                for b in bean
                if isinstance(b, Mapping)
                and lista_id is not None
                and b.get("listaPrecioID") == lista_id
            ),
            None,
        )
        if bean is None:
            raise ErrorListaPrecios("sin dato: la lista pedida no está en la respuesta")
    datos = _datos(bean)
    moneda = datos.get("moneda")
    codigo_moneda = moneda.get("codigo") if isinstance(moneda, Mapping) else None
    items = [item for linea in datos.get("listaPrecioItem") or [] if (item := _item(linea))]
    return {"moneda": codigo_moneda, "iva": datos.get("iva"), "items": items}


def _datos(bean: Any) -> Mapping[str, Any]:
    if not isinstance(bean, Mapping):
        raise ErrorListaPrecios("respuesta inesperada")
    datos = bean.get("datos", bean)
    if not isinstance(datos, Mapping):
        raise ErrorListaPrecios("respuesta inesperada")
    return datos


def _item(linea: Any) -> dict[str, Any] | None:
    """Un renglón válido (código de texto, precio numérico positivo), o None si no sirve."""
    if not isinstance(linea, Mapping):
        return None
    codigo = linea.get("codigo")
    producto = linea.get("producto")
    if codigo is None and isinstance(producto, Mapping):
        codigo = producto.get("codigo")
    precio = linea.get("precio")
    if isinstance(codigo, str) and isinstance(precio, int | float) and precio > 0:
        return {"codigo": codigo, "precio": precio}
    return None
