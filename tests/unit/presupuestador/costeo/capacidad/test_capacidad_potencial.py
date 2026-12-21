# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/presupuestador/costeo/capacidad/test_capacidad_potencial.py
"""Capacidad potencial: segunda estrategia de CapacidadNormalRepository. Valores ficticios.

Los parámetros reales (velocidad de la máquina y minutos productivos) son confidenciales: no van
al repo.
"""

import re
from datetime import date
from decimal import Decimal

import pytest
from src.domain.costeo.ports import CapacidadNormalRepository
from src.domain.costeo.services import VIGENTE, CapacidadPotencial, PromedioMovil, version_potencial
from src.domain.costeo.value_objects import CapacidadNormal, ProduccionMensual

HOY = date(2026, 11, 29)
VELOCIDAD = Decimal(7)  # bolsas por minuto, ficticio
MINUTOS = Decimal(60)  # minutos productivos por mes, ficticio


def _historia_completa() -> list[ProduccionMensual]:
    return [ProduccionMensual(mes=f"2026-{m:02d}", bolsas=Decimal(1000)) for m in range(1, 11)]


def test_es_una_politica_de_capacidad_normal() -> None:
    politica: CapacidadNormalRepository = CapacidadPotencial(VELOCIDAD, MINUTOS)
    assert politica.nombre == "capacidad-potencial"
    assert politica.capacidad([], HOY) is not None


def test_la_capacidad_es_velocidad_por_minutos_productivos() -> None:
    capacidad = CapacidadPotencial(VELOCIDAD, MINUTOS).capacidad([], HOY)
    assert capacidad == CapacidadNormal(
        bolsas_por_mes=Decimal(420),
        criterio="capacidad-potencial",
        version=version_potencial("capacidad-potencial", VELOCIDAD, MINUTOS),
    )


def test_no_depende_de_la_historia_ni_nunca_da_none() -> None:
    politica = CapacidadPotencial(VELOCIDAD, MINUTOS)
    sin_historia = politica.capacidad([], HOY)
    con_historia = politica.capacidad(_historia_completa(), HOY)
    historia_incompleta = politica.capacidad(_historia_completa()[:2], HOY)
    assert sin_historia is not None
    assert con_historia is not None and historia_incompleta is not None
    assert sin_historia.bolsas_por_mes == con_historia.bolsas_por_mes
    assert con_historia.bolsas_por_mes == historia_incompleta.bolsas_por_mes


def test_no_depende_de_la_fecha() -> None:
    politica = CapacidadPotencial(VELOCIDAD, MINUTOS)
    assert politica.capacidad([], HOY) == politica.capacidad([], date(2031, 1, 1))


def test_la_versión_no_muestra_los_parametros() -> None:
    capacidad = CapacidadPotencial(VELOCIDAD, MINUTOS).capacidad([], HOY)
    assert capacidad is not None
    version = capacidad.version
    assert re.fullmatch(r"capacidad;politica=capacidad-potencial;parametros=[0-9a-f]{16}", version)


def test_la_versión_cambia_con_los_parametros_y_es_estable() -> None:
    a = version_potencial("capacidad-potencial", VELOCIDAD, MINUTOS)
    assert a == version_potencial("capacidad-potencial", VELOCIDAD, MINUTOS)
    assert a != version_potencial("capacidad-potencial", VELOCIDAD + 1, MINUTOS)
    assert a != version_potencial("capacidad-potencial", VELOCIDAD, MINUTOS + 1)


@pytest.mark.parametrize(("velocidad", "minutos"), [(0, 60), (7, 0), (-1, 60), (7, -5)])
def test_parametros_no_positivos_se_rechazan(velocidad: int, minutos: int) -> None:
    with pytest.raises(ValueError):
        CapacidadPotencial(Decimal(velocidad), Decimal(minutos))


def test_no_tiene_valores_por_defecto() -> None:
    # Los parámetros reales son confidenciales: nadie puede construir la política sin pasarlos.
    with pytest.raises(TypeError):
        CapacidadPotencial()  # type: ignore[call-arg]


def test_la_vigente_sigue_siendo_el_promedio_de_12_meses() -> None:
    assert VIGENTE.nombre == "promedio-movil-12"
    assert isinstance(VIGENTE, PromedioMovil)
