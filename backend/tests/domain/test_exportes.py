from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal
from typing import cast

import pytest

from cotizaciones.domain.canales import CANALES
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
        "por_canal": {canal: 0 for canal in CANALES},
        "valor_estimado_total": 0,
        "cotizaciones_sin_valor": 0,
        "rechazos_robots": {
            "honeypot": 0,
            "rapido": 0,
            "limite": 0,
            "minimo": 0,
            "verificacion": 0,
            "verificacion_no_disponible": 0,
        },
    }


def test_cuenta_por_estado_y_total() -> None:
    filas = [("enviado", "directo"), ("pendiente", "directo"), ("enviado", "directo")]
    datos = construir_export(date(2026, 10, 22), filas)
    assert datos["total"] == 3
    assert datos["por_estado"] == {"enviado": 2, "pendiente": 1}


def test_estado_desconocido_tambien_se_cuenta() -> None:
    datos = construir_export(date(2026, 10, 22), [("enviado", "directo"), ("otro", "directo")])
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


def test_por_canal_tiene_las_seis_claves_y_suma_el_total() -> None:
    datos = construir_export(
        date(2026, 10, 22),
        [("enviado", "google_ads"), ("pendiente", "meta"), ("enviado", "directo")],
    )
    assert datos["version"] == 6 == VERSION_ESQUEMA
    por_canal = cast(dict[str, int], datos["por_canal"])
    assert set(por_canal) == set(CANALES)
    assert por_canal["google_ads"] == 1 and por_canal["meta"] == 1 and por_canal["directo"] == 1
    assert sum(por_canal.values()) == datos["total"] == 3


def test_canal_fuera_de_la_lista_no_se_cuenta_en_silencio() -> None:
    with pytest.raises(ValueError):
        construir_export(date(2026, 10, 22), [("enviado", "canal-inventado")])


def test_suma_el_valor_estimado_y_cuenta_las_cotizaciones_sin_valor() -> None:
    datos = construir_export(
        date(2026, 10, 22),
        [
            ("enviado", "directo", Decimal(125000)),
            ("pendiente", "meta", Decimal(30000)),
            ("enviado", "directo", None),
            ("enviado", "directo"),  # sin tercer elemento: sin valor (compatibilidad)
        ],
    )
    assert datos["valor_estimado_total"] == 155000
    assert datos["cotizaciones_sin_valor"] == 2
    assert datos["total"] == 4


def test_sin_ningun_valor_el_total_es_cero_y_todas_quedan_sin_valor() -> None:
    datos = construir_export(date(2026, 10, 22), [("enviado", "directo"), ("enviado", "meta")])
    assert datos["valor_estimado_total"] == 0
    assert datos["cotizaciones_sin_valor"] == 2


def test_rechazos_aparecen_por_motivo_y_los_ausentes_valen_cero() -> None:
    datos = construir_export(date(2026, 10, 22), [], {"honeypot": 4, "limite": 2})
    assert datos["rechazos_robots"] == {
        "honeypot": 4,
        "rapido": 0,
        "limite": 2,
        "minimo": 0,
        "verificacion": 0,
        "verificacion_no_disponible": 0,
    }


def test_motivo_de_rechazo_desconocido_falla() -> None:
    with pytest.raises(ValueError):
        construir_export(date(2026, 10, 22), [], {"ip_1.2.3.4": 1})
