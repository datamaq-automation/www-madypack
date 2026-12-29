# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/domain/test_exportes_v8.py
"""Export v8 (SPEC 20): canal de entrada y clics a WhatsApp. Solo aditiva sobre la v7."""

from __future__ import annotations

from datetime import date
from typing import cast

import pytest
from src.domain.cotizaciones.services import construir_export
from src.domain.cotizaciones.value_objects import CANALES, CANALES_ENTRADA

DIA = date(2026, 10, 22)
FILAS = [("enviado", "directo"), ("pendiente", "meta"), ("enviado", "directo")]
V8 = ("por_canal_entrada", "clics_whatsapp")


def _por_entrada(**cantidades: int) -> dict[str, int]:
    return {canal: 0 for canal in CANALES_ENTRADA} | cantidades


def test_sin_canales_de_entrada_todo_es_formulario_y_sin_clics() -> None:
    datos = construir_export(DIA, FILAS)
    assert datos["por_canal_entrada"] == _por_entrada(formulario=3)
    assert datos["clics_whatsapp"] == {canal: 0 for canal in CANALES}


def test_cuenta_por_canal_de_entrada_y_suma_el_total() -> None:
    datos = construir_export(DIA, FILAS, canales_entrada=["formulario", "correo", "correo"])
    por_entrada = cast(dict[str, int], datos["por_canal_entrada"])
    assert por_entrada == _por_entrada(formulario=1, correo=2)
    assert tuple(por_entrada) == CANALES_ENTRADA
    assert sum(por_entrada.values()) == datos["total"]


def test_un_canal_de_entrada_desconocido_cuenta_como_otro_y_no_corta_el_export() -> None:
    datos = construir_export(DIA, FILAS, canales_entrada=["fax", "anuncio", "formulario"])
    assert datos["por_canal_entrada"] == _por_entrada(formulario=1, anuncio=1, otro=1)


def test_clics_trae_los_seis_canales() -> None:
    datos = construir_export(DIA, [], clics_whatsapp={"directo": 4, "google_ads": 1})
    clics = cast(dict[str, int], datos["clics_whatsapp"])
    assert set(clics) == set(CANALES)
    assert clics["directo"] == 4 and clics["google_ads"] == 1 and clics["meta"] == 0


@pytest.mark.parametrize(
    "cambios",
    [
        {"canales_entrada": ["formulario"]},
        {"clics_whatsapp": {"tiktok": 1}},
    ],
)
def test_datos_inconsistentes_fallan(cambios: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        construir_export(DIA, FILAS, **cambios)  # type: ignore[arg-type]


def test_v8_es_aditiva_un_lector_v7_ve_lo_mismo() -> None:
    sin = construir_export(DIA, FILAS)
    con = construir_export(DIA, FILAS, canales_entrada=["correo"] * 3, clics_whatsapp={"ia": 2})
    como_v7 = [{k: v for k, v in d.items() if k not in V8 and k != "version"} for d in (sin, con)]
    assert como_v7[0] == como_v7[1]
    assert set(con) - set(como_v7[1]) == {*V8, "version"}
