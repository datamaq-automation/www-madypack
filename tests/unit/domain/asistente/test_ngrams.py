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


def test_predecir_con_confianza_y_umbral() -> None:
    ejemplos = [
        ("quiero cotizar 500 bolsas kraft", "cotizar"),
        ("necesito presupuesto de 1000 bolsas kraft", "cotizar"),
        ("hacen envios a cordoba", "envios"),
        ("cuanto sale el envio a domicilio", "envios"),
    ]
    clf = ClasificadorNGrams.entrenar(ejemplos, n=2, k_suavizado=1.0)
    probs = clf.probabilidades("quiero presupuesto de bolsas kraft")
    assert pytest.approx(sum(probs.values()), abs=1e-9) == 1.0
    clase, conf = clf.predecir_con_confianza("quiero presupuesto de bolsas kraft")
    assert clase == "cotizar"
    assert 0.5 < conf <= 1.0
    assert clf.predecir_con_umbral("quiero presupuesto de bolsas kraft", umbral=0.5) == "cotizar"
    # Texto OOV o vacío: confianza ~0.5, cae en respaldo cuando umbral=0.80.
    assert clf.predecir_con_umbral("xyz qqq", umbral=0.80) == "otro"
    assert clf.predecir_con_umbral("", umbral=0.80) == "otro"


def test_predecir_con_umbral_valido_y_vacio_lanza_error() -> None:
    clf_vacio = ClasificadorNGrams.entrenar([])
    assert clf_vacio.probabilidades("hola") == {}
    with pytest.raises(ValueError, match="clases entrenadas"):
        clf_vacio.predecir_con_confianza("hola")
    clf = ClasificadorNGrams.entrenar([("hola", "otro")])
    with pytest.raises(ValueError, match="umbral"):
        clf.predecir_con_umbral("hola", umbral=1.1)
