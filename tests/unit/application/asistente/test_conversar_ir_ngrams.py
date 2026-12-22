# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/application/asistente/test_conversar_ir_ngrams.py
"""Pruebas de inyección de ClasificadorNGrams y ranking IR en Conversar (#297)."""

from __future__ import annotations

from decimal import Decimal

from src.application.asistente.use_cases.conversar import Conversar
from src.domain.asistente.services.ir_grafos import GrafoConocimiento, pagerank
from src.domain.asistente.services.ir_vectorial import DocumentoVectorial, MotorVectorial
from src.domain.asistente.services.ngrams import ClasificadorNGrams
from tests.unit.application.fakes import RelojFijo
from tests.unit.asistente.test_conversar import CotizadorFijo, RepoEnMemoria
from tests.unit.catalogo.vigente import CATALOGO


def test_clasificador_ngrams_respalda_cuando_reglas_dan_otro() -> None:
    clasificador = ClasificadorNGrams.entrenar(
        [
            ("pasame con un operador humano", "persona"),
            ("pasame con un operador por favor", "persona"),
            ("hacen bolsas personalizadas", "consulta"),
        ]
    )
    caso = Conversar(
        RepoEnMemoria(),
        CotizadorFijo(Decimal("1000")),
        RelojFijo(),
        clasificador_ngrams=clasificador,
        catalogo=CATALOGO,
    )
    id_ = caso.iniciar().id
    turno = caso.mensaje(id_, "pasame con un operador")
    assert turno is not None
    assert (turno.estado, turno.respuesta.clave) == ("derivada", "derivar_pedido_del_cliente")


def test_motor_vectorial_y_pagerank_reordenan_faq_sin_exponer_puntajes() -> None:
    docs = [
        DocumentoVectorial("envios", "hacen envios a todo el pais"),
        DocumentoVectorial("plazos", "demora y envios de entrega"),
    ]
    motor = MotorVectorial.construir(docs)
    grafo = GrafoConocimiento.construir(
        ["envios", "plazos"],
        [("plazos", "envios")],
    )
    autoridad = pagerank(grafo)
    caso = Conversar(
        RepoEnMemoria(),
        CotizadorFijo(None),
        RelojFijo(),
        motor_vectorial=motor,
        autoridad_faq=autoridad,
        catalogo=CATALOGO,
    )
    id_ = caso.iniciar().id
    turno = caso.mensaje(id_, "hacen envios?")
    assert turno is not None
    assert turno.respuesta.clave == "faq_envios"
    assert turno.respuesta.dato is None


def test_motor_vectorial_sin_autoridad_usa_top_vectorial() -> None:
    motor = MotorVectorial.construir(
        [DocumentoVectorial("pagos", "aceptan transferencia y emiten factura")]
    )
    caso = Conversar(
        RepoEnMemoria(),
        CotizadorFijo(None),
        RelojFijo(),
        motor_vectorial=motor,
        catalogo=CATALOGO,
    )
    id_ = caso.iniciar().id
    turno = caso.mensaje(id_, "aceptan transferencia?")
    assert turno is not None
    assert turno.respuesta.clave == "faq_pagos"


def test_clasificador_ngrams_cae_en_respaldo_bajo_umbral() -> None:
    clasificador = ClasificadorNGrams.entrenar(
        [
            ("pasame con un operador humano", "persona"),
            ("hacen bolsas personalizadas", "otro"),
        ]
    )
    caso = Conversar(
        RepoEnMemoria(),
        CotizadorFijo(Decimal("1000")),
        RelojFijo(),
        clasificador_ngrams=clasificador,
        umbral_ngrams=0.95,
        catalogo=CATALOGO,
    )
    id_ = caso.iniciar().id
    turno = caso.mensaje(id_, "texto totalmente ajeno xyz")
    assert turno is not None
    assert turno.estado == "pedido"
    assert turno.respuesta.clave == "saludo"
