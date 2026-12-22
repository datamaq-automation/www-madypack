# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/tools/test_aula_taller_mlp.py
"""Pruebas unitarias para el MLP en Python puro de aula-taller."""

from __future__ import annotations

import pytest
from scripts.tools.aula_taller_mlp import PerceptronMulticapa, evaluar_kfold_mlp


def test_mlp_entrena_y_predice_clases_sinteticas() -> None:
    ejemplos = [
        ("quiero cotizar bolsas kraft", "cotizar"),
        ("necesito presupuesto de bolsas blancas", "cotizar"),
        ("cual es el pedido minimo", "pedido_minimo"),
        ("cuantas bolsas minimo venden", "pedido_minimo"),
        ("hacen envios al interior", "envios"),
        ("cuanto sale el envio a amba", "envios"),
    ]
    modelo = PerceptronMulticapa.entrenar(ejemplos, ocultas=8, epocas=80, tasa=0.3, semilla=7)
    etiqueta, confianza = modelo.predecir_con_confianza("presupuesto bolsas kraft")
    assert etiqueta == "cotizar"
    assert 0.5 <= confianza <= 1.0
    assert modelo.predecir("envios al interior") == "envios"


def test_mlp_validaciones_y_kfold() -> None:
    with pytest.raises(ValueError):
        PerceptronMulticapa.entrenar([])
    with pytest.raises(ValueError):
        evaluar_kfold_mlp([("a", "x"), ("b", "y")], k_pliegues=1)
    with pytest.raises(ValueError):
        evaluar_kfold_mlp([("a", "x"), ("b", "y")], k_pliegues=3)
    ejemplos = [
        ("cotizar bolsas", "cotizar"),
        ("presupuesto bolsas", "cotizar"),
        ("pedido minimo", "minimo"),
        ("cantidad minima", "minimo"),
        ("envio interior", "envios"),
        ("envio domicilio", "envios"),
    ]
    res = evaluar_kfold_mlp(ejemplos, k_pliegues=2, ocultas=6, epocas=60)
    assert 0.0 <= res.exactitud <= 1.0
    assert 0.0 <= res.macro_f1 <= 1.0
