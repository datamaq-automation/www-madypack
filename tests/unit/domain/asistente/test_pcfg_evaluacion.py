# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/domain/asistente/test_pcfg_evaluacion.py
"""Pruebas de gramáticas probabilísticas (PCFG) y evaluación de modelos (#272)."""

from __future__ import annotations

import pytest
from src.domain.asistente.services.cfg import ProduccionCFG
from src.domain.asistente.services.pcfg_evaluacion import (
    GramaticaPCFG,
    ProduccionPCFG,
    evaluar_clasificacion,
    evaluar_kfold,
    mejor_arbol_pcfg,
)


def test_pcfg_desambigua_eligiendo_derivacion_mas_probable() -> None:
    lexico = {"A": frozenset({"x"}), "B": frozenset({"x"})}
    pcfg = GramaticaPCFG.desde_producciones(
        "S",
        (
            ProduccionPCFG(ProduccionCFG("S", ("A",)), 0.2),
            ProduccionPCFG(ProduccionCFG("S", ("B",)), 0.8),
        ),
        lexico,
    )
    resultado = mejor_arbol_pcfg(["x"], pcfg)
    assert resultado is not None
    arbol, prob = resultado
    assert arbol.hijos[0].simbolo == "B"
    assert prob == pytest.approx(0.8)


def test_evaluar_clasificacion_calcula_metricas_y_matriz() -> None:
    reales = ["cotizar", "cotizar", "envios", "plazos"]
    predichas = ["cotizar", "envios", "envios", "plazos"]
    res = evaluar_clasificacion(reales, predichas)
    assert res.exactitud == pytest.approx(0.75)
    assert res.por_clase["cotizar"].precision == pytest.approx(1.0)
    assert res.por_clase["cotizar"].recall == pytest.approx(0.5)
    assert res.matriz_confusion[("cotizar", "envios")] == 1


def test_errores_de_validacion_en_pcfg_y_evaluacion() -> None:
    with pytest.raises(ValueError, match="probabilidad inválida"):
        GramaticaPCFG.desde_producciones(
            "S", (ProduccionPCFG(ProduccionCFG("S", ("A",)), 0.0),), {"A": frozenset({"x"})}
        )
    with pytest.raises(ValueError, match="igual longitud"):
        evaluar_clasificacion(["a"], ["a", "b"])
    with pytest.raises(ValueError, match="vacío"):
        evaluar_clasificacion([], [])
    with pytest.raises(ValueError, match="k debe ser >= 2"):
        evaluar_kfold([("a", "x"), ("b", "y")], k=1)
    with pytest.raises(ValueError, match=">= k"):
        evaluar_kfold([("a", "x"), ("b", "y")], k=3)


def test_evaluar_kfold_determinista_y_calcula_metricas() -> None:
    ejemplos = [
        ("quiero cotizar bolsas kraft", "cotizar"),
        ("necesito cotizar bolsas blancas", "cotizar"),
        ("cotizar bolsas con manija", "cotizar"),
        ("hacen envios a cordoba", "envios"),
        ("hacen envios a domicilio", "envios"),
        ("envios al interior del pais", "envios"),
    ]
    r1 = evaluar_kfold(ejemplos, k=3, n=1, k_suavizado=1.0)
    r2 = evaluar_kfold(ejemplos, k=3, n=1, k_suavizado=1.0)
    assert r1 == r2
    assert r1.exactitud >= 0.8
    assert r1.macro_f1 >= 0.8
    assert sum(r1.matriz_confusion.values()) == len(ejemplos)
