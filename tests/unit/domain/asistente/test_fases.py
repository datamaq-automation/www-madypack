# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/domain/asistente/test_fases.py
"""Pruebas del modelo secuencial de fases de comunicación (#266)."""

from __future__ import annotations

import pytest
from src.domain.asistente.entities import (
    FASES_COMUNICACION,
    TABLA_TRANSICIONES,
    SecuenciaComunicacion,
    estados_alcanzables,
    eventos_permitidos,
    siguiente_estado,
)
from src.domain.asistente.value_objects import ESTADOS


def test_todos_los_estados_tienen_fase_y_son_alcanzables() -> None:
    assert set(FASES_COMUNICACION) == set(ESTADOS)
    assert estados_alcanzables("saludo") == frozenset(ESTADOS)


def test_tabla_es_determinista_sin_claves_duplicadas() -> None:
    claves = [(t.origen, t.evento) for t in TABLA_TRANSICIONES]
    assert len(claves) == len(set(claves))


def test_secuencia_feliz_hasta_cierre_registra_traza() -> None:
    sec = SecuenciaComunicacion()
    assert sec.fase == "inicio"
    sec = (
        sec.aplicar("datos_incompletos")
        .aplicar("datos_completos")
        .aplicar("confirmar_si")
        .aplicar("contacto_enviado")
        .aplicar("precio_calculado")
    )
    assert sec.estado == "cierre"
    assert sec.fase == "cierre"
    assert [r.destino for r in sec.historial] == [
        "pedido",
        "confirmacion",
        "contacto",
        "precio",
        "cierre",
    ]
    assert sec.historial[0].fase_origen == "inicio"
    assert sec.historial[0].fase_destino == "especificacion"


def test_transicion_invalida_lanza_error_y_cierre_no_admite_eventos() -> None:
    assert eventos_permitidos("cierre") == ()
    assert eventos_permitidos("derivada") == ()
    assert siguiente_estado("cierre", "confirmar_si") is None
    with pytest.raises(ValueError, match="transición inválida"):
        SecuenciaComunicacion(estado="cierre").aplicar("confirmar_si")


def test_estado_desconocido_en_alcanzables_lanza_error() -> None:
    with pytest.raises(ValueError, match="estado desconocido"):
        estados_alcanzables("inventado")
