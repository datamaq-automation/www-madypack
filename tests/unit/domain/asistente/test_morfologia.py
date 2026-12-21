# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/domain/asistente/test_morfologia.py
"""Pruebas del analizador morfológico y semántico (#267)."""

from __future__ import annotations

from src.domain.asistente.services.dialogo import Lexico
from src.domain.asistente.services.morfologia import (
    analizar_morfologia,
    analizar_semantica,
    lematizar,
)
from tests.unit.catalogo.vigente import CATALOGO

LEXICO = Lexico(CATALOGO)


def test_lematizar_reduce_plurales_y_flexiones_del_dominio() -> None:
    assert lematizar("bolsas") == "bolsa"
    assert lematizar("impresiones") == "impresion"
    assert lematizar("blancas") == "blanco"
    assert lematizar("luces") == "luz"
    assert lematizar("colores") == "color"


def test_analizar_morfologia_etiqueta_categorias_y_rasgos() -> None:
    tokens = analizar_morfologia("Quiero 500 bolsas blancas sin manija", LEXICO)
    por_forma = {t.normalizada: t for t in tokens}
    assert por_forma["quiero"].categoria == "verbo"
    assert por_forma["500"].categoria == "numeral_o_medida"
    assert por_forma["bolsas"].categoria == "dominio:producto"
    assert por_forma["bolsas"].numero == "plural"
    assert por_forma["bolsas"].genero == "femenino"
    assert por_forma["blancas"].lema == "blanco"
    assert por_forma["sin"].es_negacion is True


def test_analizar_semantica_extrae_intencion_y_roles() -> None:
    sem = analizar_semantica(
        "Necesito cotizar 500 bolsas marron 22x10x30 con manija y logo a 2 colores", LEXICO
    )
    assert sem.intencion == "cotizar"
    roles = {r.rol: r.valor for r in sem.roles}
    assert roles["cantidad"] == "500"
    assert roles["medida"] == "22 x 10 x 30 cm"
    assert roles["papel"] == "Kraft marrón"
    assert roles["manija"] == "Con manija"
    assert roles["logo"] == "Con logo"
    assert roles["colores"] == "2"
