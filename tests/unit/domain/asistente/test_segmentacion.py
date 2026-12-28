# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/domain/asistente/test_segmentacion.py
"""Pruebas de segmentación de oraciones y palabras (#270)."""

from __future__ import annotations

from src.domain.asistente.services.segmentacion import segmentar_oraciones, segmentar_palabras


def test_segmentar_oraciones_separa_puntuacion_y_conectores() -> None:
    texto = "Hola! Quiero 500 bolsas kraft; pero sin manija. También envío?"
    assert segmentar_oraciones(texto) == (
        "Hola",
        "Quiero 500 bolsas kraft",
        "sin manija",
        "También envío",
    )
    assert segmentar_oraciones("   ") == ()


def test_segmentar_palabras_separa_tokens_pegados_con_numeros() -> None:
    assert segmentar_palabras("500bolsaskraftconmanija") == (
        "500",
        "bolsas",
        "kraft",
        "con",
        "manija",
    )
    assert segmentar_palabras("") == ()
