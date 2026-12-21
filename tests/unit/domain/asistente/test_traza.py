# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/domain/asistente/test_traza.py
"""Pruebas del modo de trazabilidad pedagógica paso a paso (#276)."""

from __future__ import annotations

import json

from src.domain.asistente.services.dialogo import Lexico
from src.domain.asistente.services.ir_booleano import DocumentoIR, IndiceBooleano
from src.domain.asistente.services.ir_vectorial import DocumentoVectorial, MotorVectorial
from src.domain.asistente.services.ngrams import ClasificadorNGrams
from src.domain.asistente.services.traza import inspeccionar_mensaje
from tests.unit.catalogo.vigente import CATALOGO

LEXICO = Lexico(CATALOGO)


def test_inspeccionar_mensaje_integra_pipeline_y_serializa_a_json() -> None:
    clf = ClasificadorNGrams.entrenar(
        [
            ("quiero 500 bolsas kraft", "cotizar"),
            ("hacen envios a cordoba", "envios"),
        ]
    )
    idx_bool = IndiceBooleano.construir([DocumentoIR("d1", "bolsas kraft marron")])
    motor_vec = MotorVectorial.construir([DocumentoVectorial("d1", "bolsas kraft marron")])

    traza = inspeccionar_mensaje(
        "quiero 500 bolsas marron 22x10x30 sin manija",
        LEXICO,
        clasificador_ngrams=clf,
        indice_booleano=idx_bool,
        motor_vectorial=motor_vec,
        consulta_booleana="bolsas AND kraft",
    )
    datos = traza.a_dict()
    serializado = json.dumps(datos)
    assert '"intencion": "cotizar"' in serializado
    assert traza.arbol_cfg is not None
    assert traza.slots_dcg is not None
    assert traza.slots_dcg["cantidad"] == 500
    assert traza.hits_booleanos == ("d1",)
    assert traza.ranking_vectorial[0]["id"] == "d1"
    assert "cotizar" in traza.puntajes_ngrams
