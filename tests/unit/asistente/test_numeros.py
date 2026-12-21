# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/asistente/test_numeros.py
"""Números con letras (SPEC 20, etapa 2)."""

from __future__ import annotations

import pytest
from src.domain.asistente.services.dialogo import es_palabra_numerica, leer_numero


@pytest.mark.parametrize(
    ("texto", "valor"),
    [
        ("cero", 0),
        ("quince", 15),
        ("veintiuna", 21),
        ("treinta y cinco", 35),
        ("cien", 100),
        ("ciento veinte", 120),
        ("quinientas", 500),
        ("quinientos", 500),
        ("setecientas cincuenta", 750),
        ("mil", 1000),
        ("un mil", 1000),
        ("mil quinientas", 1500),
        ("dos mil quinientas", 2500),
        ("diez mil", 10_000),
        ("trescientos mil", 300_000),
        ("un millon", 1_000_000),
        ("dos millones", 2_000_000),
    ],
)
def test_lee_numeros(texto: str, valor: int) -> None:
    palabras = texto.split()
    assert leer_numero(palabras) == (valor, len(palabras))


def test_se_detiene_en_la_primera_palabra_que_no_es_numero() -> None:
    assert leer_numero(["quinientas", "bolsas", "y", "dos"]) == (500, 1)


def test_un_y_una_solos_son_articulos() -> None:
    assert leer_numero(["una", "bolsa"]) is None
    assert leer_numero(["un", "pedido"]) is None


def test_y_sin_unidad_despues_no_se_consume() -> None:
    assert leer_numero(["treinta", "y", "bolsas"]) == (30, 1)


def test_empieza_donde_se_le_indica() -> None:
    assert leer_numero(["quiero", "doscientas"], 1) == (200, 1)
    assert leer_numero(["quiero"], 0) is None


def test_palabras_numericas() -> None:
    assert es_palabra_numerica("mil") and es_palabra_numerica("una")
    assert not es_palabra_numerica("bolsa")
