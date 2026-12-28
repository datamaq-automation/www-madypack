# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/domain/test_retencion_plazos.py
from datetime import UTC, datetime, timedelta, timezone

import pytest
from src.domain.cotizaciones.services import sumar_meses, vencimientos
from src.domain.cotizaciones.value_objects import PLAZO_DATOS_MESES


def test_los_plazos_son_12_meses_y_90_dias() -> None:
    assert PLAZO_DATOS_MESES == 12
    creada = datetime(2026, 11, 23, 15, 0, tzinfo=UTC)
    datos, ip = vencimientos(creada)
    assert datos == datetime(2027, 11, 23, 15, 0, tzinfo=UTC)
    assert ip == creada + timedelta(days=90)


def test_sumar_meses_cae_al_ultimo_dia_si_el_mes_destino_es_mas_corto() -> None:
    assert sumar_meses(datetime(2026, 2, 28, tzinfo=UTC), 24) == datetime(2028, 2, 28, tzinfo=UTC)
    assert sumar_meses(datetime(2028, 2, 29, tzinfo=UTC), 24) == datetime(2030, 2, 28, tzinfo=UTC)
    assert sumar_meses(datetime(2026, 1, 31, tzinfo=UTC), 1) == datetime(2026, 2, 28, tzinfo=UTC)
    assert sumar_meses(datetime(2026, 1, 15, tzinfo=UTC), -13) == datetime(2024, 12, 15, tzinfo=UTC)


def test_sumar_meses_sin_zona_asume_utc() -> None:
    assert sumar_meses(datetime(2026, 5, 1), 24) == datetime(2028, 5, 1, tzinfo=UTC)


@pytest.mark.parametrize("zona_horas", [-3, 0, 5])
def test_los_vencimientos_salen_en_utc_sin_importar_la_zona_de_entrada(zona_horas: int) -> None:
    local = datetime(2026, 11, 23, 12, 0, tzinfo=timezone(timedelta(hours=zona_horas)))
    datos, ip = vencimientos(local)
    assert datos.tzinfo == UTC and ip.tzinfo == UTC
    assert datos == datetime(
        2027, 11, 23, 12, 0, tzinfo=timezone(timedelta(hours=zona_horas))
    ).astimezone(UTC)


def test_una_fecha_sin_zona_se_toma_como_utc() -> None:
    datos, ip = vencimientos(datetime(2026, 11, 23, 15, 0))
    assert datos == datetime(2027, 11, 23, 15, 0, tzinfo=UTC)
    assert ip == datetime(2026, 11, 23, 15, 0, tzinfo=UTC) + timedelta(days=90)
