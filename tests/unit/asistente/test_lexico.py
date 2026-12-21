# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/asistente/test_lexico.py
"""Léxico (SPEC 20, etapa 2): palabras del cliente a valores del catálogo."""

from __future__ import annotations

from decimal import Decimal

import pytest
from src.domain.asistente.services.dialogo import Lexico, distancia, normalizar
from src.domain.asistente.value_objects import CATEGORIAS, MedidaEscrita, Termino, formas, negados

from tests.unit.catalogo.vigente import CATALOGO, LOGOS, MANIJAS, MEDIDAS, PAPELES

LEXICO = Lexico(CATALOGO)


def test_cada_valor_del_catalogo_se_puede_pedir() -> None:
    alcanzables = {t.valor for t in formas(CATALOGO).values()} | set(negados(CATALOGO).values())
    assert set(PAPELES) | set(MANIJAS) | set(LOGOS) <= alcanzables


def test_los_valores_de_papel_manija_y_logo_son_del_catalogo() -> None:
    catalogo = {"papel": PAPELES, "manija": MANIJAS, "logo": LOGOS}
    for termino in formas(CATALOGO).values():
        assert termino.categoria in CATEGORIAS
        if termino.categoria in catalogo:
            assert termino.valor in catalogo[termino.categoria]


@pytest.mark.parametrize(
    ("palabra", "categoria", "valor"),
    [
        ("bolsitas", "producto", "bolsa"),
        ("marrones", "papel", "Kraft marrón"),
        ("blancas", "papel", "Kraft blanco"),
        ("asas", "manija", "Con manija"),
        ("lisas", "logo", "Sin logo"),
        ("impresas", "logo", "Con logo"),
        ("sin", "negacion", "sin"),
    ],
)
def test_busca_por_raiz(palabra: str, categoria: str, valor: str) -> None:
    assert LEXICO.buscar(palabra) == Termino(categoria, valor)


@pytest.mark.parametrize(
    ("palabra", "valor"),
    [("craft", "kraft"), ("retorsida", "Con manija"), ("personalisado", "Con logo")],
)
def test_corrige_errores_de_tipeo(palabra: str, valor: str) -> None:
    termino = LEXICO.buscar(palabra)
    assert termino is not None and termino.valor == valor


@pytest.mark.parametrize("palabra", ["hola", "precio", "quiero", "con", "500", "envio"])
def test_lo_que_no_conoce_es_none(palabra: str) -> None:
    assert LEXICO.buscar(palabra) is None


def test_un_empate_entre_candidatos_no_corrige() -> None:
    lexico = Lexico(CATALOGO, {"bala": Termino("producto", "a"), "bola": Termino("producto", "b")})
    assert lexico.buscar("bila") is None


def test_dos_formas_con_la_misma_raiz_y_distinto_termino_fallan() -> None:
    with pytest.raises(ValueError, match="misma raíz"):
        Lexico(CATALOGO, {"blanco": Termino("papel", "x"), "blancas": Termino("papel", "y")})


@pytest.mark.parametrize(
    ("a", "b", "esperada"),
    [("kraft", "kraft", 0), ("craft", "kraft", 1), ("karft", "kraft", 1), ("", "abc", 3)],
)
def test_distancia(a: str, b: str, esperada: int) -> None:
    assert distancia(a, b) == esperada


@pytest.mark.parametrize("medida", MEDIDAS)
def test_cada_medida_del_catalogo_se_reconoce_escrita_tal_cual(medida: str) -> None:
    assert LEXICO.medida_del_catalogo(normalizar(medida).medidas[0]) == medida


@pytest.mark.parametrize(
    ("escrita", "esperada"),
    [
        ("22x30", "22 x 10 x 30 cm"),
        ("16 x 24 cm", "16 x 10 x 24 cm"),
        *CATALOGO.textos_anteriores.items(),
        ("220 x 100 x 300 mm", "22 x 10 x 30 cm"),
    ],
)
def test_medidas_abreviadas_y_anteriores(escrita: str, esperada: str) -> None:
    assert LEXICO.medida_del_catalogo(normalizar(escrita).medidas[0]) == esperada


@pytest.mark.parametrize("escrita", ["30x40", "10 x 22 x 30", "12,5 x 8"])
def test_medida_que_no_esta_o_es_ambigua_es_none(escrita: str) -> None:
    assert LEXICO.medida_del_catalogo(normalizar(escrita).medidas[0]) is None


def test_dos_valores_que_no_estan_en_el_catalogo_son_none() -> None:
    assert LEXICO.medida_del_catalogo(MedidaEscrita((Decimal("99"), Decimal("1")))) is None
