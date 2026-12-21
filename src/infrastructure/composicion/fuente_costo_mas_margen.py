# SPDX-License-Identifier: AGPL-3.0-or-later
# src/infrastructure/composicion/fuente_costo_mas_margen.py
"""Armado de la fuente de precios por costo + margen desde el YAML de parámetros (fuera del repo).

Es la raíz de composición del presupuestador: acá se conectan los contextos costeo y precios.
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from datetime import date
from pathlib import Path

from src.adapters.costeo.gateways.parametros_yaml import (
    cargar_costeo,
    leer_parametros,
    ruta_desde_entorno,
)
from src.adapters.precios.gateways.parametros_precios import ParametrosPreciosGateway
from src.application.costeo.use_cases.costo_de_combinacion import CostoDeCombinacion
from src.application.precios.use_cases.precios_costo_mas_margen import PreciosCostoMasMargen
from src.domain.compartido.value_objects import Catalogo
from src.domain.costeo.services import Costeador
from src.infrastructure.settings.config import entorno_actual

ORIGEN_VERSION = "costo-mas-margen"


def version_de(contenido_yaml: bytes, base: str, cargada: date) -> str:
    """Versión de una lista de precios (ISO 9001: trazabilidad).

    Es una huella, no un dato de costo: no lleva margen, costos ni valores. Con el YAML archivado
    (respaldo del dueño) se reconstruye qué lista se usó: la huella identifica el archivo exacto
    y `cargada` dice desde cuándo rige."""
    huella = hashlib.sha256(contenido_yaml).hexdigest()[:16]
    return f"{ORIGEN_VERSION};base={base};yaml={huella};cargada={cargada.isoformat()}"


def precios_desde_archivo(ruta: Path, catalogo: Catalogo) -> PreciosCostoMasMargen:
    datos = leer_parametros(ruta)  # valida existencia, permisos y formato con sus mensajes
    # La huella sale de los bytes del archivo: si el archivo cambia, cambia la versión.
    contenido = ruta.read_bytes()
    costeo, combinacion = cargar_costeo(datos, catalogo.papeles)
    precios = ParametrosPreciosGateway.desde_mapa(datos, catalogo.cantidad_minima)
    costos = CostoDeCombinacion(Costeador(costeo, catalogo.limites), combinacion)
    version = version_de(contenido, precios.base_margen, date.today())
    return PreciosCostoMasMargen(
        costos,
        precios.margen,
        precios.cantidad_de_referencia,
        precios.base_margen,
        version=version,
    )


def precios_desde_entorno(
    catalogo: Catalogo, entorno: Mapping[str, str] | None = None
) -> PreciosCostoMasMargen:
    mapa = entorno_actual() if entorno is None else entorno
    return precios_desde_archivo(ruta_desde_entorno(mapa), catalogo)
