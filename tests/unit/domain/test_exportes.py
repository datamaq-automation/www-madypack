# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/domain/test_exportes.py
from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import cast

import pytest
from src.domain.cotizaciones.services import construir_export, dia_de_ayer, dia_de_negocio
from src.domain.cotizaciones.value_objects import (
    CANALES,
    ESTADOS_MAIL,
    VERSION_ESQUEMA,
    Seguimiento,
)

CLAVES_NUEVAS_V7 = ("por_estado_comercial", "sin_responder", "primera_respuesta_horas_mediana")
CLAVES_NUEVAS_V8 = ("por_canal_entrada", "clics_whatsapp")
CLAVES_NUEVAS_V9 = ("por_canal_tipo_bolsa",)


def _como_v6(datos: dict[str, object]) -> dict[str, object]:
    """Lo que ve un lector v6: el mismo archivo sin las claves que agregan la v7 y la v8."""
    return {
        k: v
        for k, v in datos.items()
        if k not in CLAVES_NUEVAS_V7 + CLAVES_NUEVAS_V8 + CLAVES_NUEVAS_V9
    }


def test_export_vacio_tiene_la_estructura_completa() -> None:
    assert _como_v6(construir_export(date(2026, 10, 22), [])) == {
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
    assert datos["version"] == 10 == VERSION_ESQUEMA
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


AHORA = datetime(2026, 10, 23, 12, 0, tzinfo=UTC)
DIA_ARG = date(2026, 10, 22)


def _seg(estado: str, hora: int, respuesta_horas: float | None = None) -> Seguimiento:
    creada = datetime(2026, 10, 22, hora, 0, tzinfo=UTC)
    primera = None if respuesta_horas is None else creada + timedelta(hours=respuesta_horas)
    return Seguimiento(estado, creada, primera)


def test_v7_es_aditiva_un_lector_v6_ve_lo_mismo() -> None:
    filas = [("enviado", "directo"), ("pendiente", "meta")]
    sin = construir_export(DIA_ARG, filas)
    con = construir_export(
        DIA_ARG, filas, seguimiento=[_seg("nueva", 15), _seg("ganada", 16, 2)], ahora=AHORA
    )
    assert _como_v6(sin) == _como_v6(con)
    assert set(con) - set(_como_v6(con)) == set(
        CLAVES_NUEVAS_V7 + CLAVES_NUEVAS_V8 + CLAVES_NUEVAS_V9
    )


def test_por_estado_comercial_trae_los_cinco_y_suma_el_total() -> None:
    filas = [("enviado", "directo")] * 3
    datos = construir_export(
        DIA_ARG,
        filas,
        seguimiento=[_seg("nueva", 15), _seg("contactada", 16, 1), _seg("perdida", 17, 3)],
        ahora=AHORA,
    )
    por_estado = cast(dict[str, int], datos["por_estado_comercial"])
    assert por_estado == {"nueva": 1, "contactada": 1, "cotizada": 0, "ganada": 0, "perdida": 1}
    assert sum(por_estado.values()) == datos["total"]


def test_sin_seguimiento_todo_cuenta_como_nueva_sin_responder_0_y_sin_mediana() -> None:
    datos = construir_export(DIA_ARG, [("enviado", "directo")] * 2)
    assert cast(dict[str, int], datos["por_estado_comercial"])["nueva"] == 2
    assert datos["sin_responder"] == 0
    assert datos["primera_respuesta_horas_mediana"] is None


def test_sin_responder_cuenta_solo_las_nuevas_pasado_el_umbral() -> None:
    # AHORA = 23/10 12:00 UTC. Una del 22 a las 15:00 UTC lleva 21 h; una a las 03:30 lleva 32 h.
    filas = [("enviado", "directo")] * 4
    seguimiento = [
        _seg("nueva", 15),  # 21 h: todavía en plazo
        Seguimiento("nueva", datetime(2026, 10, 22, 3, 30, tzinfo=UTC)),  # 32 h: sin responder
        _seg("cotizada", 4, 5),  # respondida
        Seguimiento("nueva", datetime(2026, 10, 22, 3, 31, tzinfo=UTC), AHORA),  # volvió a nueva
    ]
    datos = construir_export(DIA_ARG, filas, seguimiento=seguimiento, ahora=AHORA)
    assert datos["sin_responder"] == 1
    otro = construir_export(
        DIA_ARG, filas, seguimiento=seguimiento, ahora=AHORA, horas_sin_responder=12
    )
    assert otro["sin_responder"] == 2


def test_mediana_de_la_primera_respuesta_en_horas() -> None:
    filas = [("enviado", "directo")] * 4
    seguimiento = [
        _seg("contactada", 15, 1),
        _seg("cotizada", 16, 4),
        _seg("ganada", 17, 2),
        _seg("nueva", 18),
    ]
    datos = construir_export(DIA_ARG, filas, seguimiento=seguimiento, ahora=AHORA)
    assert datos["primera_respuesta_horas_mediana"] == 2.0
    par = construir_export(
        DIA_ARG,
        filas[:2],
        seguimiento=[_seg("contactada", 15, 1), _seg("cotizada", 16, 2)],
        ahora=AHORA,
    )
    assert par["primera_respuesta_horas_mediana"] == 1.5


def test_seguimiento_inconsistente_se_rechaza() -> None:
    with pytest.raises(ValueError, match="no coincide"):
        construir_export(
            DIA_ARG, [("enviado", "directo")] * 2, seguimiento=[_seg("nueva", 15)], ahora=AHORA
        )
    with pytest.raises(ValueError, match="desconocido"):
        construir_export(
            DIA_ARG, [("enviado", "directo")], seguimiento=[_seg("rara", 15)], ahora=AHORA
        )
    with pytest.raises(ValueError, match="ahora"):
        construir_export(DIA_ARG, [("enviado", "directo")], seguimiento=[_seg("nueva", 15)])


def test_tipos_de_bolsa_cuentan_unidades_por_canal_y_dimension() -> None:
    datos = construir_export(
        date(2026, 10, 22),
        [("enviado", "google_ads"), ("pendiente", "directo")],
        tipos_de_bolsa=[
            ("google_ads", "Kraft marrón", "Con manija", "22 x 10 x 30 cm", 100),
            ("google_ads", "Kraft marrón", "Sin manija", "26 x 12 x 36 cm", 50),
            ("directo", "Kraft blanco", "Con manija", "22 x 10 x 30 cm", 20),
        ],
    )
    por_canal = cast(dict[str, dict[str, dict[str, int]]], datos["por_canal_tipo_bolsa"])
    assert set(por_canal) == set(CANALES)
    assert por_canal["google_ads"]["papel"] == {"Kraft marrón": 150}
    assert por_canal["google_ads"]["manija"] == {"Con manija": 100, "Sin manija": 50}
    assert por_canal["directo"]["medida"] == {"22 x 10 x 30 cm": 20}
    assert por_canal["meta"] == {"papel": {}, "manija": {}, "medida": {}}


def test_sin_tipos_de_bolsa_todo_va_en_cero_y_canal_desconocido_falla() -> None:
    assert construir_export(date(2026, 10, 22), [])["por_canal_tipo_bolsa"] == {
        canal: {"papel": {}, "manija": {}, "medida": {}} for canal in CANALES
    }
    with pytest.raises(ValueError, match="canal de atribución desconocido"):
        construir_export(date(2026, 10, 22), [], tipos_de_bolsa=[("tiktok", "x", "y", "z", 1)])
