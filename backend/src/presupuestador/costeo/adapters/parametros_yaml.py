# SPDX-License-Identifier: AGPL-3.0-or-later
"""Carga del archivo YAML de parámetros de costos y márgenes (fuera del repo, nunca versionado).

La ruta sale de la variable de entorno PARAMETROS_COSTOS_RUTA, sin valor por defecto. Falla de forma
explícita si falta la variable, el archivo, los permisos son demasiado abiertos o el contenido es
inválido. Los mensajes dicen QUÉ parámetro falla, nunca su valor ni un fragmento del archivo.
"""

from __future__ import annotations

import os
import stat
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import yaml

from presupuestador.costeo.adapters.parametros_combinacion_json import (
    ParametrosDeCombinacionJson,
)
from presupuestador.costeo.adapters.parametros_json import ParametrosJson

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
    }
)


class ParametrosInvalidos(ValueError):
    """El archivo de parámetros falta o no sirve. El mensaje nunca incluye valores."""


def ruta_desde_entorno(entorno: Mapping[str, str] | None = None) -> Path:
    valor = (os.environ if entorno is None else entorno).get(VARIABLE_DE_RUTA, "").strip()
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


def cargar_costeo(datos: dict[str, Any]) -> tuple[ParametrosJson, ParametrosDeCombinacionJson]:
    """Parámetros del costeador y de las combinaciones; falla con el nombre del parámetro."""
    return ParametrosJson(datos), ParametrosDeCombinacionJson(datos)
