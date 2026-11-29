"""Armado de la fuente de precios por costo + margen desde el YAML de parámetros (fuera del repo).

Es la raíz de composición del presupuestador: acá se conectan los contextos costeo y precios.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path

from presupuestador.costeo.adaptadores.parametros_yaml import (
    cargar_costeo,
    leer_parametros,
    ruta_desde_entorno,
)
from presupuestador.costeo.aplicacion.costo_de_combinacion import CostoDeCombinacion
from presupuestador.costeo.dominio.costeador import Costeador
from presupuestador.precios.adaptadores.parametros_precios import ParametrosDePrecios
from presupuestador.precios.aplicacion.precios_costo_mas_margen import PreciosCostoMasMargen


def precios_desde_archivo(ruta: Path) -> PreciosCostoMasMargen:
    datos = leer_parametros(ruta)
    costeo, combinacion = cargar_costeo(datos)
    precios = ParametrosDePrecios.desde_mapa(datos)
    costos = CostoDeCombinacion(Costeador(costeo), combinacion)
    return PreciosCostoMasMargen(
        costos, precios.margen, precios.cantidad_de_referencia, precios.base_margen
    )


def precios_desde_entorno(entorno: Mapping[str, str] | None = None) -> PreciosCostoMasMargen:
    return precios_desde_archivo(ruta_desde_entorno(entorno))
