# SPDX-License-Identifier: AGPL-3.0-or-later
# src/application/precios/use_cases/lista_intercambio.py
"""Caso de uso: generación de lista de intercambio para xubio-api."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date
from decimal import Decimal

from src.application.precios.mappers.lista_intercambio import (
    generar_lista as generar_lista,
)
from src.application.precios.mappers.lista_intercambio import (
    precios_por_codigo as precios_por_codigo,
)
from src.domain.precios.events import VERSION_ACTUAL, DatosDeLista, ListaDeIntercambio


class GenerarListaIntercambioUseCase:
    def execute(
        self,
        *,
        lista: DatosDeLista,
        precios: Mapping[str, Decimal | None],
        version_politica: str,
        version_capacidad: str,
        generador_version: str,
        fecha: date,
        solo_completa: bool = False,
        simulado: bool = False,
        version: int = VERSION_ACTUAL,
    ) -> ListaDeIntercambio:
        return generar_lista(
            lista=lista,
            precios=precios,
            version_politica=version_politica,
            version_capacidad=version_capacidad,
            generador_version=generador_version,
            fecha=fecha,
            solo_completa=solo_completa,
            simulado=simulado,
            version=version,
        )
