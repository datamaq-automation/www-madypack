# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/asistente/test_normalizacion.py
"""Normalización del texto del cliente (SPEC 20, etapa 2)."""

from __future__ import annotations

import pytest
from src.domain.asistente.services.dialogo import (
    LARGO_MAXIMO,
    MARCADOR_MEDIDA,
    normalizar,
    sin_tildes,
)


def test_minusculas_sin_tildes_y_sin_signos() -> None:
    texto = normalizar("¡Hola! ¿Cuánto salen las BOLSAS de papel?")
    assert texto.palabras == ("hola", "cuanto", "salen", "las", "bolsas", "de", "papel")


def test_la_enie_queda_como_n() -> None:
    assert sin_tildes("pequeño cartón") == "pequeno carton"


def test_las_medidas_se_reemplazan_por_un_marcador_y_no_cuentan_como_cantidad() -> None:
    texto = normalizar("500 bolsas kraft de 30x40 con manija retorcida")
    assert texto.palabras == (
        "500",
        "bolsas",
        "kraft",
        "de",
        MARCADOR_MEDIDA,
        "con",
        "manija",
        "retorcida",
    )
    assert [m.texto() for m in texto.medidas] == ["30 x 40 cm"]
    assert texto.cantidades == (500,)


@pytest.mark.parametrize(
    ("texto", "cantidades"),
    [
        ("quiero 500", (500,)),
        ("1.000 bolsas", (1000,)),
        ("2.500.000", (2_500_000,)),
        ("2 mil bolsas", (2000,)),
        ("1,5 mil", (1500,)),
        ("3k", (3000,)),
        ("3 k", (3000,)),
        ("dos mil quinientas bolsitas", (2500,)),
        ("una bolsa", ()),
        ("1,5 kilos", ()),
        ("0 bolsas", ()),
        ("trescientas cincuenta y dos y 40", (352, 40)),
    ],
)
def test_cantidades(texto: str, cantidades: tuple[int, ...]) -> None:
    assert normalizar(texto).cantidades == cantidades


def test_el_signo_por_se_lee_como_medida() -> None:
    texto = normalizar("Necesito 12,5 \u00d7 8 \u00d7 19 cm")
    assert [m.texto() for m in texto.medidas] == ["12,5 x 8 x 19 cm"]


def test_medidas_con_letras_no_se_leen_todavia() -> None:
    """Limitación conocida: «veinticinco por treinta» quedan como dos números; el diálogo
    repregunta la medida con botones (SPEC 20, etapa 3)."""
    texto = normalizar("de veinticinco por treinta")
    assert texto.medidas == ()
    assert texto.cantidades == (25, 30)


def test_el_texto_se_recorta_al_largo_maximo() -> None:
    texto = normalizar("a " * LARGO_MAXIMO)
    assert len(texto.original) == LARGO_MAXIMO


def test_es_determinista() -> None:
    frase = "Hola, 1.000 bolsas kraft 22x10x30 con logo"
    assert normalizar(frase) == normalizar(frase)


def test_texto_vacio() -> None:
    texto = normalizar("")
    assert (texto.palabras, texto.medidas, texto.cantidades) == ((), (), ())
