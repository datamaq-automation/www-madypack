# SPDX-License-Identifier: AGPL-3.0-or-later
# src/adapters/precios/gateways/valores_lista.py
"""Adaptadores del puerto FuenteDeValoresGateway de la lista v2: en memoria y YAML (respaldo).

El repositorio de valores con vigencia (SQL) se conecta en la raíz de composición, porque vive en
el contexto de costeo. Acá no se lee ningún archivo: el YAML llega ya cargado como mapa.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date
from typing import Any

SECCION_YAML = "valores_lista"


class ValoresMemoriaGateway:
    """Clave → contenido, sin vigencia: rige en cualquier fecha. Para pruebas y ensayos."""

    def __init__(self, valores: Mapping[str, str] | None = None) -> None:
        self._valores = dict(valores or {})

    def contenido(self, clave: str, fecha: date) -> str | None:
        return self._valores.get(clave)


def valores_desde_yaml(datos: Mapping[str, Any]) -> ValoresMemoriaGateway:
    """Sección `valores_lista` del archivo de parámetros: clave → número. Sin vigencia.

    Una clave con `PENDIENTE` o vacía cuenta como sin valor. Los mensajes nombran la clave, nunca
    el valor."""
    seccion = datos.get(SECCION_YAML) or {}
    if not isinstance(seccion, Mapping):
        raise ValueError(f"la sección '{SECCION_YAML}' debe ser un mapa clave: valor")
    valores: dict[str, str] = {}
    for clave, valor in seccion.items():
        if isinstance(valor, bool) or not isinstance(valor, (int, float, str)):
            raise ValueError(f"el valor de '{clave}' debe ser un número")
        texto = str(valor).strip()
        if texto and texto.upper() != "PENDIENTE":
            valores[str(clave)] = texto
    return ValoresMemoriaGateway(valores)
