# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/domain/asistente/test_ir_vectorial.py
"""Pruebas del modelo de espacio vectorial TF-IDF top-K (#274)."""

from __future__ import annotations

import pytest
from src.domain.asistente.services.ir_vectorial import (
    ClasificadorKNN,
    DocumentoVectorial,
    MotorVectorial,
)


def _corpus() -> list[DocumentoVectorial]:
    return [
        DocumentoVectorial("faq_envios", "Realizamos envios a todo el pais por transporte"),
        DocumentoVectorial("faq_plazos", "El plazo de entrega es de 7 a 10 dias habiles"),
        DocumentoVectorial("cat_kraft", "Bolsas de papel kraft marron con manija retorcida"),
        DocumentoVectorial("cat_blanca", "Bolsas blancas impresas con logo personalizado"),
    ]


def test_motor_vectorial_rankea_top_k_con_tfidf() -> None:
    motor = MotorVectorial.construir(_corpus(), usar_idf=True)
    res = motor.buscar("cuanto tarda el envio a cordoba", k=2)
    assert len(res) >= 1
    assert res[0].id == "faq_envios"
    assert res[0].similitud > 0.0


def test_comparacion_tfidf_vs_frecuencia_cruda_y_umbral() -> None:
    docs = _corpus()
    m_tfidf = MotorVectorial.construir(docs, usar_idf=True)
    m_tf = MotorVectorial.construir(docs, usar_idf=False)
    assert m_tfidf.buscar("bolsas kraft")[0].id == "cat_kraft"
    assert m_tf.buscar("bolsas kraft")[0].id == "cat_kraft"
    assert m_tfidf.buscar("termino inexistente", umbral=0.1) == ()


def test_k_invalido_lanza_error() -> None:
    motor = MotorVectorial.construir(_corpus())
    with pytest.raises(ValueError, match="k debe ser"):
        motor.buscar("bolsas", k=0)


def test_clasificador_knn_predice_con_confianza_y_umbral() -> None:
    ejemplos = [
        ("quiero cotizar bolsas kraft", "cotizar"),
        ("presupuesto de bolsas blancas", "cotizar"),
        ("hacen envios a todo el pais", "envios"),
        ("envio por transporte al interior", "envios"),
    ]
    clf = ClasificadorKNN.entrenar(ejemplos, k=2)
    clase, conf = clf.predecir_con_confianza("hacen envio al interior")
    assert clase == "envios"
    assert 0.5 < conf <= 1.0
    assert clf.predecir_con_umbral("hacen envio al interior", umbral=0.6) == "envios"
    assert clf.predecir_con_umbral("termino totalmente ajeno xyz", umbral=0.5) == "otro"


def test_clasificador_knn_valida_k_y_vacio() -> None:
    with pytest.raises(ValueError, match="k debe ser"):
        ClasificadorKNN.entrenar([("hola", "otro")], k=0)
    vacio = ClasificadorKNN.entrenar([])
    with pytest.raises(ValueError, match="ejemplos entrenados"):
        vacio.predecir("hola")
    clf = ClasificadorKNN.entrenar([("hola", "otro")])
    with pytest.raises(ValueError, match="umbral"):
        clf.predecir_con_umbral("hola", umbral=1.5)
