# SPDX-License-Identifier: AGPL-3.0-or-later
# src/adapters/costeo/gateways/parametros_yaml.py
"""Carga del archivo YAML de parámetros de costos y márgenes (fuera del repo, nunca versionado).

La ruta sale de la variable de entorno PARAMETROS_COSTOS_RUTA, sin valor por defecto. Falla de forma
explícita si falta la variable, el archivo, los permisos son demasiado abiertos o el contenido es
inválido. Los mensajes dicen QUÉ parámetro falla, nunca su valor ni un fragmento del archivo.
"""

from __future__ import annotations

import os
import stat
from collections.abc import Mapping
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

import yaml
from src.adapters.costeo.gateways.parametros_combinacion_json import (
    ParametrosDeCombinacionJsonGateway,
)
from src.adapters.costeo.gateways.parametros_json import ParametrosJsonGateway
from src.domain.costeo.value_objects import GrupoDeCosto

VARIABLE_DE_RUTA = "PARAMETROS_COSTOS_RUTA"
SECCIONES = frozenset(
    {
        "solapa_cm",
        "ancho_maximo_de_bobina_cm",
        "precio_del_kilo_de_papel",
        "calidad_por_tirada",
        "maquinas",
        "pegamento",
        "catalogo",
        "precios",
        "valores_lista",
        "corte_tercerizado_e1",
        "gastos_fijos",
    }
)


class ParametrosInvalidos(ValueError):
    """El archivo de parámetros falta o no sirve. El mensaje nunca incluye valores."""


def ruta_desde_entorno(entorno: Mapping[str, str]) -> Path:
    valor = entorno.get(VARIABLE_DE_RUTA, "").strip()
    if not valor:
        raise ParametrosInvalidos(f"falta la variable de entorno {VARIABLE_DE_RUTA}")
    return Path(valor)


def leer_parametros(ruta: Path) -> dict[str, Any]:
    """Lee y valida la forma del archivo (no los valores). Exige un archivo 0600 en POSIX."""
    try:
        info = ruta.stat()
    except OSError:
        raise ParametrosInvalidos("el archivo de parámetros no existe o no se puede leer") from None
    if not stat.S_ISREG(info.st_mode):
        raise ParametrosInvalidos("la ruta de parámetros no es un archivo")
    if os.name == "posix" and info.st_mode & 0o077:
        raise ParametrosInvalidos("el archivo de parámetros debe ser 0600 (chmod 600)")
    try:
        datos = yaml.safe_load(ruta.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, yaml.YAMLError):
        # Sin encadenar: el error de YAML cita líneas del archivo.
        raise ParametrosInvalidos("el archivo de parámetros no es un YAML válido") from None
    if not isinstance(datos, dict):
        raise ParametrosInvalidos("el archivo de parámetros debe ser un mapa")
    desconocidas = sorted(str(clave) for clave in datos if clave not in SECCIONES)
    if desconocidas:
        raise ParametrosInvalidos("secciones desconocidas: " + ", ".join(desconocidas))
    return datos


def cargar_costeo(
    datos: dict[str, Any], papeles: tuple[str, ...]
) -> tuple[ParametrosJsonGateway, ParametrosDeCombinacionJsonGateway]:
    """Parámetros del costeador y de las combinaciones; falla con el nombre del parámetro."""
    return ParametrosJsonGateway(datos), ParametrosDeCombinacionJsonGateway(datos, papeles)


def cargar_tarifa_corte_e1(datos: dict[str, Any]) -> Decimal | None:
    """Tarifa del corte tercerizado E1 (por kg). Devuelve None si falta o está PENDIENTE."""
    seccion = datos.get("corte_tercerizado_e1")
    if seccion is None:
        return None
    if not isinstance(seccion, dict):
        raise ValueError("la sección 'corte_tercerizado_e1' debe ser un mapa")
    unidad = seccion.get("unidad", "por_kg")
    if unidad != "por_kg":
        raise ValueError("la unidad de 'corte_tercerizado_e1' debe ser 'por_kg'")
    valor = seccion.get("tarifa_por_kg")
    if valor is None or valor == "PENDIENTE":
        return None
    try:
        tarifa = Decimal(str(valor))
    except InvalidOperation:
        raise ValueError("el parámetro 'corte_tercerizado_e1.tarifa_por_kg' es inválido") from None
    if tarifa < 0:
        raise ValueError("el parámetro 'corte_tercerizado_e1.tarifa_por_kg' no puede ser negativo")
    return tarifa


CLAVES_GASTOS_FIJOS: dict[GrupoDeCosto, str] = {
    grupo: f"gastos_fijos/{grupo.value}" for grupo in GrupoDeCosto
}


def cargar_gastos_fijos(datos: dict[str, Any]) -> dict[GrupoDeCosto, Decimal]:
    """Gastos fijos mensuales del contador en tres grupos; rechaza PENDIENTE y negativos."""
    seccion = datos.get("gastos_fijos")
    if not isinstance(seccion, dict):
        raise ValueError("falta la sección 'gastos_fijos'")
    resultado: dict[GrupoDeCosto, Decimal] = {}
    for grupo in GrupoDeCosto:
        clave = grupo.value
        valor = seccion.get(clave)
        if valor == "PENDIENTE":
            raise ValueError(f"el parámetro 'gastos_fijos.{clave}' está PENDIENTE")
        try:
            monto = Decimal(str(valor)) if valor is not None else None
        except InvalidOperation:
            raise ValueError(f"el parámetro 'gastos_fijos.{clave}' es inválido") from None
        if monto is None:
            raise ValueError(f"falta el parámetro 'gastos_fijos.{clave}'")
        if monto < 0:
            raise ValueError(f"el parámetro 'gastos_fijos.{clave}' no puede ser negativo")
        resultado[grupo] = monto
    return resultado
