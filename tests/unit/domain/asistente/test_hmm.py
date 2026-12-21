# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/domain/asistente/test_hmm.py
"""Pruebas del modelo HMM y decodificación Viterbi (#301)."""

from __future__ import annotations

import pytest
from src.domain.asistente.services.hmm import (
    ClasificadorHMM,
    EstadoGaussiano,
    ModeloHMM,
    entrenar_hmm_izquierda_derecha,
    viterbi,
)


def test_viterbi_decodifica_camino_optimo_en_modelo_determinista() -> None:
    s0 = EstadoGaussiano("inicio", (0.0, 0.0), (0.1, 0.1))
    s1 = EstadoGaussiano("medio", (5.0, 5.0), (0.1, 0.1))
    s2 = EstadoGaussiano("fin", (10.0, 10.0), (0.1, 0.1))
    modelo = ModeloHMM(
        estados=(s0, s1, s2),
        inicial={"inicio": 1.0},
        transicion={
            "inicio": {"inicio": 0.4, "medio": 0.6},
            "medio": {"medio": 0.4, "fin": 0.6},
            "fin": {"fin": 1.0},
        },
    )
    obs = ((0.1, -0.1), (4.9, 5.1), (5.0, 4.8), (10.1, 9.9))
    res = viterbi(modelo, obs)
    assert res.camino == ("inicio", "medio", "medio", "fin")
    assert res.log_probabilidad < 0.0


def test_clasificador_hmm_distingue_palabras_sinteticas() -> None:
    subida = [[(0.0, 1.0), (1.0, 2.0), (2.0, 3.0), (3.0, 4.0)] for _ in range(3)]
    bajada = [[(3.0, 4.0), (2.0, 3.0), (1.0, 2.0), (0.0, 1.0)] for _ in range(3)]
    clf = ClasificadorHMM(
        {
            "subida": entrenar_hmm_izquierda_derecha("subida", subida, n_estados=3),
            "bajada": entrenar_hmm_izquierda_derecha("bajada", bajada, n_estados=3),
        }
    )
    assert clf.predecir([(0.1, 1.0), (1.1, 2.1), (2.2, 3.0), (2.9, 4.0)]) == "subida"
    assert clf.predecir([(3.1, 3.9), (2.0, 3.1), (1.0, 2.0), (0.1, 1.0)]) == "bajada"

    pred = clf.predecir_con_confianza([(0.1, 1.0), (1.1, 2.1), (2.2, 3.0), (2.9, 4.0)])
    assert pred.etiqueta == "subida"
    assert pred.confianza > 0.9

    reconstruido = ClasificadorHMM.desde_dict(clf.a_dict())
    assert reconstruido.predecir([(3.1, 3.9), (2.0, 3.1), (1.0, 2.0), (0.1, 1.0)]) == "bajada"


def test_validaciones_de_dimension_y_entradas_vacias() -> None:
    estado = EstadoGaussiano("s0", (0.0,), (1.0,))
    modelo = ModeloHMM((estado,), {"s0": 1.0}, {"s0": {"s0": 1.0}})
    with pytest.raises(ValueError, match="dimensión"):
        estado.log_verosimilitud((0.0, 1.0))
    with pytest.raises(ValueError, match="vacíos"):
        viterbi(modelo, ())
    with pytest.raises(ValueError, match="secuencias"):
        entrenar_hmm_izquierda_derecha("x", ())
