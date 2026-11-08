from __future__ import annotations

from datetime import UTC, date, datetime

import pytest

from cotizaciones.domain.exportes import (
    ESTADOS_MAIL,
    VERSION_ESQUEMA,
    construir_export,
    dia_de_ayer,
    dia_de_negocio,
)


def test_export_vacio_tiene_la_estructura_completa() -> None:
    assert construir_export(date(2026, 10, 22), []) == {
        "version": VERSION_ESQUEMA,
        "fecha": "2026-10-22",
        "total": 0,
        "por_estado": {"enviado": 0, "pendiente": 0},
    }


def test_cuenta_por_estado_y_total() -> None:
    datos = construir_export(date(2026, 10, 22), ["enviado", "pendiente", "enviado"])
    assert datos["total"] == 3
    assert datos["por_estado"] == {"enviado": 2, "pendiente": 1}


def test_estado_desconocido_tambien_se_cuenta() -> None:
    datos = construir_export(date(2026, 10, 22), ["enviado", "otro"])
    assert datos["por_estado"] == {"enviado": 1, "otro": 1, "pendiente": 0}
    assert datos["total"] == 2


def test_los_estados_conocidos_siempre_aparecen() -> None:
    por_estado = construir_export(date(2026, 10, 22), [])["por_estado"]
    assert isinstance(por_estado, dict)
    assert set(por_estado) >= set(ESTADOS_MAIL)


def test_dia_de_negocio_usa_argentina() -> None:
    # 02:00 UTC del 23 todavía es el 22 en Buenos Aires (UTC-3).
    assert dia_de_negocio(datetime(2026, 10, 23, 2, 0, tzinfo=UTC)) == date(2026, 10, 22)
    assert dia_de_negocio(datetime(2026, 10, 23, 3, 0, tzinfo=UTC)) == date(2026, 10, 23)


def test_dia_sin_zona_horaria_se_rechaza() -> None:
    with pytest.raises(ValueError):
        dia_de_negocio(datetime(2026, 10, 22, 12, 0))


def test_dia_de_ayer_es_el_dia_de_negocio_anterior() -> None:
    # 2026-10-23 02:00 UTC = 2026-10-22 23:00 en Argentina: hoy es el 22, ayer el 21.
    assert dia_de_ayer(datetime(2026, 10, 23, 2, 0, tzinfo=UTC)) == date(2026, 10, 21)


def test_dia_de_ayer_cambia_justo_despues_de_medianoche_argentina() -> None:
    # 2026-10-23 03:30 UTC = 2026-10-23 00:30 en Argentina: hoy es el 23, ayer el 22.
    assert dia_de_ayer(datetime(2026, 10, 23, 3, 30, tzinfo=UTC)) == date(2026, 10, 22)


def test_dia_de_ayer_sin_zona_horaria_se_rechaza() -> None:
    with pytest.raises(ValueError):
        dia_de_ayer(datetime(2026, 10, 23, 3, 30))
