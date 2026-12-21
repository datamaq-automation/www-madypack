# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/domain/asistente/test_ngrams.py
"""Pruebas de modelos basados en n-grams (#271)."""

from __future__ import annotations

import pytest
from src.domain.asistente.services.ngrams import ClasificadorNGrams, ModeloNGram, generar_frase


def test_modelo_ngram_calcula_probabilidad_y_perplejidad() -> None:
    corpus = [
        "quiero 500 bolsas kraft con manija",
        "quiero 1000 bolsas blancas sin manija",
        "necesito bolsas kraft con logo",
    ]
    modelo = ModeloNGram.entrenar(corpus, n=2, k_suavizado=0.5)
    assert modelo.probabilidad(("bolsas",), "kraft") > modelo.probabilidad(
        ("bolsas",), "desconocida"
    )
    assert modelo.perplejidad("quiero 500 bolsas kraft") < modelo.perplejidad("xyz abc qqq")


def test_clasificador_ngrams_distingue_intenciones() -> None:
    ejemplos = [
        ("quiero cotizar 500 bolsas kraft", "cotizar"),
        ("necesito presupuesto de 1000 bolsas", "cotizar"),
        ("hacen envios a cordoba", "envios"),
        ("cuanto tarda el envio a domicilio", "envios"),
    ]
    clf = ClasificadorNGrams.entrenar(ejemplos, n=2, k_suavizado=1.0)
    assert clf.predecir("quiero presupuesto de bolsas") == "cotizar"
    assert clf.predecir("hacen envio a domicilio") == "envios"


def test_generar_frase_es_determinista_con_semilla() -> None:
    corpus = ["gracias por consultar en el maizal", "gracias por escribirnos hoy"]
    modelo = ModeloNGram.entrenar(corpus, n=2, k_suavizado=1.0)
    f1 = generar_frase(modelo, semilla=7, maximo_tokens=10)
    f2 = generar_frase(modelo, semilla=7, maximo_tokens=10)
    assert f1 == f2
    assert f1.startswith("gracias")


def test_parametros_invalidos_lanzan_error() -> None:
    with pytest.raises(ValueError, match="orden n"):
        ModeloNGram.entrenar(["hola"], n=0)
    with pytest.raises(ValueError, match="k_suavizado"):
        ModeloNGram.entrenar(["hola"], k_suavizado=0.0)
