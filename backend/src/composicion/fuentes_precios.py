"""Elige la fuente de precios desde el entorno (SPEC 09, 11 y 12).

Variable: MADYPACK_FUENTE_PRECIOS. Sin valor rige `sin_precios`.

Reglas:
- Un nombre que no existe, o una fuente reservada, es un error de configuración: el arranque falla
  con un mensaje que nombra la variable y los valores válidos.
- Si la fuente existe pero no sirve (archivo de costos ausente, con permisos abiertos o inválido),
  se registra el motivo y se usa `sin_precios`. Nunca se inventa un valor: el valor de la cotización
  queda null y la cotización se guarda igual.
- `resumen` informa qué fuente está activa y cuántas combinaciones tienen precio. No muestra costos
  ni márgenes.

Para agregar una fuente: ver docs/composicion.md.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Callable, Mapping
from dataclasses import dataclass

from catalogo.valores import Cantidad, todas_las_combinaciones
from cotizaciones.adapters.precios.sin_precios import SinPrecios
from cotizaciones.application.puertos import FuentePrecios
from presupuestador.composicion import precios_desde_archivo
from presupuestador.costeo.adaptadores.parametros_yaml import (
    ParametrosInvalidos,
    ruta_desde_entorno,
)

log = logging.getLogger("composicion")

VARIABLE = "MADYPACK_FUENTE_PRECIOS"
POR_DEFECTO = "sin_precios"
# Cantidad con la que se informa el resumen (la de referencia de la lista de precios).
CANTIDAD_DE_REFERENCIA = 1000

# Fábrica: recibe el entorno y devuelve una fuente. Puede lanzar ParametrosInvalidos, ValueError
# u OSError; en ese caso se usa POR_DEFECTO y se registra el motivo.
Fabrica = Callable[[Mapping[str, str]], FuentePrecios]


class ConfiguracionInvalida(ValueError):
    """La variable de entorno de fuentes de precios no sirve. Impide arrancar."""


def _sin_precios(entorno: Mapping[str, str]) -> FuentePrecios:
    return SinPrecios()


def _costeador_yaml(entorno: Mapping[str, str]) -> FuentePrecios:
    return precios_desde_archivo(ruta_desde_entorno(entorno))


REGISTRO: dict[str, Fabrica] = {
    "sin_precios": _sin_precios,
    "costeador_yaml": _costeador_yaml,
}

# Nombres previstos, sin implementar. Elegirlos impide arrancar con un mensaje claro.
RESERVADAS: dict[str, str] = {
    "xubio": "precios desde xubio-api (postergado por el dueño, 23/11/2026)",
    "tabla_propia": "tabla de precios propia (sin decidir)",
}


@dataclass(frozen=True, slots=True)
class Fuente:
    nombre: str  # la que está activa
    precios: FuentePrecios
    solicitada: str  # la que pidió la configuración
    motivo_de_respaldo: str = ""  # por qué se usa POR_DEFECTO en lugar de la solicitada

    def resumen(self) -> dict[str, object]:
        """Lo que puede ver /api/salud: nombre, respaldo y cuántas combinaciones tienen precio."""
        cantidad = Cantidad(CANTIDAD_DE_REFERENCIA)
        combinaciones = list(todas_las_combinaciones())
        con_valor = sum(
            1 for c in combinaciones if self.precios.precio_unitario(c, cantidad) is not None
        )
        datos: dict[str, object] = {
            "fuente": self.nombre,
            "combinaciones_con_valor": con_valor,
            "combinaciones": len(combinaciones),
        }
        if self.nombre != self.solicitada:
            datos["solicitada"] = self.solicitada
        return datos


def elegir(entorno: Mapping[str, str] | None = None) -> Fuente:
    """Fuente de precios según el entorno. Lanza ConfiguracionInvalida si el nombre no sirve."""
    env: Mapping[str, str] = os.environ if entorno is None else entorno
    solicitada = (env.get(VARIABLE) or POR_DEFECTO).strip()
    if solicitada in RESERVADAS:
        raise ConfiguracionInvalida(
            f"{VARIABLE}='{solicitada}' no está implementada: {RESERVADAS[solicitada]}"
        )
    if solicitada not in REGISTRO:
        validas = ", ".join(sorted(REGISTRO))
        raise ConfiguracionInvalida(f"{VARIABLE}='{solicitada}' no es válida. Valores: {validas}")
    try:
        precios = REGISTRO[solicitada](env)
    except (ParametrosInvalidos, ValueError, OSError) as error:
        # El mensaje de los cargadores nombra el parámetro, nunca su valor.
        motivo = str(error) or type(error).__name__
        log.warning("fuente '%s' no usable, se usa %s: %s", solicitada, POR_DEFECTO, motivo)
        return Fuente(POR_DEFECTO, REGISTRO[POR_DEFECTO](env), solicitada, motivo)
    return Fuente(solicitada, precios, solicitada)
