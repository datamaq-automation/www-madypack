# SPDX-License-Identifier: AGPL-3.0-or-later
# src/infrastructure/composicion/valores_lista.py
"""Fuente de valores de la lista v2 (#289): conecta precios con el repositorio de valores de costeo.

Principal: el repositorio de valores con vigencia (MySQL, con `--valores-mysql`). Respaldo: la
sección `valores_lista` del YAML de parámetros (`--valores-yaml`). Sin ninguna, todo queda
pendiente. Los valores leídos se pasan a los tipos del cálculo por SKU.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

from src.adapters.costeo.gateways.parametros_yaml import leer_parametros
from src.adapters.precios.gateways.valores_con_respaldo import ConRespaldoGateway as ConRespaldo
from src.adapters.precios.gateways.valores_lista import ValoresMemoriaGateway, valores_desde_yaml
from src.application.precios.use_cases.valores_de_lista import (
    FuenteDeValoresGateway,
    ValoresDeLista,
)
from src.domain.costeo.ports import ValoresRepository
from src.domain.precios.value_objects import ParametrosDeMargen
from src.infrastructure.composicion.costo_sku import CostosDeBolsa


class ValoresDelRepositorio:
    """FuenteDeValoresGateway sobre el repositorio de valores con vigencia (SQL o en memoria)."""

    def __init__(self, repositorio: ValoresRepository) -> None:
        self._repositorio = repositorio

    def contenido(self, clave: str, fecha: date) -> str | None:
        valor = self._repositorio.vigente(clave, fecha)
        return None if valor is None else valor.contenido


def armar_fuente(
    repositorio: ValoresRepository | None, ruta_yaml: Path | None
) -> FuenteDeValoresGateway:
    """El repositorio manda; el YAML completa lo que falta. Sin ninguno, no hay valores."""
    respaldo = (
        ValoresMemoriaGateway()
        if ruta_yaml is None
        else valores_desde_yaml(leer_parametros(ruta_yaml))
    )
    if repositorio is None:
        return respaldo
    return ConRespaldo(ValoresDelRepositorio(repositorio), respaldo)


def a_costos_y_margen(
    valores: ValoresDeLista,
) -> tuple[CostosDeBolsa, ParametrosDeMargen | None]:
    """Pasa los valores leídos a los tipos del cálculo. El margen fuera de rango es error."""
    costos = CostosDeBolsa(
        base=valores.base,
        manijas=valores.manijas,
        impresion=valores.impresion,
        descartables={},
    )
    m = valores.margen
    margen = None if m is None else ParametrosDeMargen(margen=m.margen, piso=m.piso, techo=m.techo)
    return costos, margen
