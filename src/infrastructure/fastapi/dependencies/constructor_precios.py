# SPDX-License-Identifier: AGPL-3.0-or-later
# src/infrastructure/fastapi/dependencies/constructor_precios.py
"""Carga dinámica del constructor de la fuente de precios (decisión técnica, 23/11/2026).

Variable: PRECIOS_CONSTRUCTOR, con la forma "modulo:funcion"
(por ejemplo "src.infrastructure.composicion.precios:construir").
- Vacía: sin fuente de precios (SinPreciosGateway). El valor de cada cotización queda null.
- Con valor: se valida AL ARRANCAR. El módulo tiene que estar dentro del paquete
  permitido (`infrastructure.composicion`), la función tiene que existir, ser invocable
  sin argumentos y devolver un objeto con `precios` y `resumen()`. Si algo falla, el
  arranque se detiene con un mensaje que nombra el problema, sin valores.

Este módulo NO importa `infrastructure.composicion` ni `presupuestador` de forma
estática: la carga es por nombre.
"""

from __future__ import annotations

import importlib
import inspect
from collections.abc import Callable
from typing import cast

from src.adapters.cotizaciones.gateways.precios.sin_precios import SinPreciosGateway
from src.domain.compartido.value_objects import Catalogo
from src.domain.cotizaciones.ports import ConfiguracionDePreciosGateway

VARIABLE = "PRECIOS_CONSTRUCTOR"
PAQUETE_PERMITIDO = "src.infrastructure.composicion"


class ConstructorInvalido(ValueError):
    """La configuración del constructor de precios no sirve. Impide arrancar."""


class SinConfiguracion:
    """Sin constructor configurado: ninguna combinación tiene precio."""

    def __init__(self, catalogo: Catalogo) -> None:
        self.precios = SinPreciosGateway()
        self._catalogo = catalogo

    def resumen(self) -> dict[str, object]:
        combinaciones = len(list(self._catalogo.combinaciones()))
        return {
            "fuente": "sin_precios",
            "combinaciones_con_valor": 0,
            "combinaciones": combinaciones,
        }


def cargar(valor: str | None) -> Callable[[], object] | None:
    """Función constructora según la variable, o None si está vacía. Lanza ConstructorInvalido."""
    if valor is None or not valor.strip():
        return None
    modulo, funcion = _separar(valor.strip())
    return _invocable(modulo, funcion)


def _separar(valor: str) -> tuple[str, str]:
    """«modulo:funcion», dentro del paquete permitido. Lanza ConstructorInvalido."""
    modulo, separador, funcion = valor.partition(":")
    if not separador or not modulo or not funcion:
        raise ConstructorInvalido(f"{VARIABLE} debe tener la forma 'modulo:funcion'")
    if modulo != PAQUETE_PERMITIDO and not modulo.startswith(PAQUETE_PERMITIDO + "."):
        raise ConstructorInvalido(
            f"{VARIABLE}: el módulo '{modulo}' está fuera del paquete "
            f"permitido '{PAQUETE_PERMITIDO}'"
        )
    return modulo, funcion


def _invocable(modulo: str, funcion: str) -> Callable[[], object]:
    """La función importada, que existe, es invocable y se puede llamar sin argumentos."""
    try:
        mod = importlib.import_module(modulo)
    except ImportError:
        raise ConstructorInvalido(f"{VARIABLE}: no se pudo importar el módulo '{modulo}'") from None
    objeto: object = getattr(mod, funcion, None)
    if objeto is None:
        raise ConstructorInvalido(f"{VARIABLE}: '{modulo}' no tiene la función '{funcion}'")
    if not callable(objeto):
        raise ConstructorInvalido(f"{VARIABLE}: '{funcion}' no es invocable")
    if _requiere_argumentos(objeto):
        raise ConstructorInvalido(f"{VARIABLE}: '{funcion}' debe poder llamarse sin argumentos")
    return cast(Callable[[], object], objeto)


def _requiere_argumentos(objeto: object) -> bool:
    try:
        firma = inspect.signature(cast(Callable[..., object], objeto))
    except (TypeError, ValueError):
        return False
    return any(
        p.default is p.empty
        and p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD, p.KEYWORD_ONLY)
        for p in firma.parameters.values()
    )


def construir(constructor: Callable[[], object]) -> ConfiguracionDePreciosGateway:
    """Llama al constructor y valida la forma del resultado. Lanza ConstructorInvalido."""
    resultado = constructor()
    if not hasattr(resultado, "precios") or not callable(getattr(resultado, "resumen", None)):
        raise ConstructorInvalido(
            f"{VARIABLE}: el constructor debe devolver un objeto con 'precios' y 'resumen()'"
        )
    return cast(ConfiguracionDePreciosGateway, resultado)


def desde_entorno(valor: str | None, catalogo: Catalogo) -> ConfiguracionDePreciosGateway:
    """Configuración de precios para la app. Sin variable: SinConfiguracion."""
    constructor = cargar(valor)
    if constructor is None:
        return cast(ConfiguracionDePreciosGateway, SinConfiguracion(catalogo))
    return construir(constructor)
