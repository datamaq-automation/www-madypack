# SPDX-License-Identifier: AGPL-3.0-or-later
# src/application/precios/use_cases/valores_de_lista.py
"""Caso de uso: lectura y validación de valores vigentes de la lista v2."""

from __future__ import annotations

from datetime import date

from src.application.precios.mappers.valores_de_lista import (
    CLAVE_IMPRESION as CLAVE_IMPRESION,
)
from src.application.precios.mappers.valores_de_lista import (
    CLAVE_MANIJAS as CLAVE_MANIJAS,
)
from src.application.precios.mappers.valores_de_lista import (
    CLAVE_MARGEN as CLAVE_MARGEN,
)
from src.application.precios.mappers.valores_de_lista import (
    CLAVE_MARGEN_PISO as CLAVE_MARGEN_PISO,
)
from src.application.precios.mappers.valores_de_lista import (
    CLAVE_MARGEN_TECHO as CLAVE_MARGEN_TECHO,
)
from src.application.precios.mappers.valores_de_lista import (
    MARGEN_TOPE as MARGEN_TOPE,
)
from src.application.precios.mappers.valores_de_lista import (
    PREFIJO as PREFIJO,
)
from src.application.precios.mappers.valores_de_lista import (
    FuenteDeValoresGateway as FuenteDeValoresGateway,
)
from src.application.precios.mappers.valores_de_lista import (
    MargenDeLista as MargenDeLista,
)
from src.application.precios.mappers.valores_de_lista import (
    ValorDeListaInvalido as ValorDeListaInvalido,
)
from src.application.precios.mappers.valores_de_lista import (
    ValoresDeLista as ValoresDeLista,
)
from src.application.precios.mappers.valores_de_lista import (
    bases_del_catalogo as bases_del_catalogo,
)
from src.application.precios.mappers.valores_de_lista import (
    clave_base as clave_base,
)
from src.application.precios.mappers.valores_de_lista import (
    claves_de_lista as claves_de_lista,
)
from src.application.precios.mappers.valores_de_lista import (
    leer_valores_de_lista as leer_valores_de_lista,
)
from src.application.precios.mappers.valores_de_lista import (
    validar_contenido as validar_contenido,
)
from src.application.precios.mappers.valores_de_lista import (
    version_de_valores as version_de_valores,
)
from src.domain.compartido.value_objects import Catalogo


class ValoresDeListaUseCase:
    def __init__(self, fuente: FuenteDeValoresGateway, catalogo: Catalogo) -> None:
        self._fuente = fuente
        self._catalogo = catalogo

    def execute(self, fecha: date) -> ValoresDeLista:
        return leer_valores_de_lista(self._fuente, fecha, self._catalogo)
