# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/asistente/test_gramatica.py
"""Gramática de pedidos (SPEC 20): casos de borde que el corpus no muestra."""

from __future__ import annotations

from src.domain.asistente.services.dialogo import Lexico, extraer, normalizar
from src.domain.asistente.value_objects import Slots

from tests.unit.catalogo.vigente import CATALOGO

LEXICO = Lexico(CATALOGO)


def _slots(frase: str) -> Slots:
    return extraer(normalizar(frase), LEXICO)


def test_sin_datos_da_slots_vacios() -> None:
    assert _slots("hola, buenas tardes").vacio()


def test_una_negacion_sin_categoria_no_cambia_nada() -> None:
    assert _slots("sin apuro").vacio()


def test_repetir_el_mismo_valor_no_es_conflicto() -> None:
    slots = _slots("500 bolsas, si, 500")
    assert (slots.cantidad, slots.conflictos) == (500, ())


def test_un_conflicto_se_registra_una_sola_vez() -> None:
    assert _slots("500 o 600 o 700").conflictos == ("cantidad",)


def test_dos_medidas_distintas_son_conflicto() -> None:
    slots = _slots("22x30 o 16x24")
    assert slots.medida == "22 x 10 x 30 cm"
    assert slots.conflictos == ("medida",)


def test_colores_no_cuenta_como_cantidad() -> None:
    slots = _slots("logo a 3 colores")
    assert (slots.colores, slots.cantidad, slots.logo) == (3, None, "Con logo")
