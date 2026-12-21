# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/domain/asistente/test_habla.py
"""Pruebas de procesamiento, modificación y reconocimiento DTW del habla (#277)."""

from __future__ import annotations

import pytest
from src.domain.asistente.services.habla import (
    SenalAudio,
    energia_corto_plazo,
    generar_tono,
    normalizar_amplitud,
    pre_enfasis,
    reconocer_palabra_dtw,
    recortar_silencios,
    tasa_cruces_por_cero,
)


def test_modificacion_de_senal_normalizacion_pre_enfasis_y_vad() -> None:
    silencio = (0.0,) * 256
    tono = generar_tono(440.0, 0.05, amplitud=0.25)
    norm = normalizar_amplitud(tono)
    assert max(abs(x) for x in norm.muestras) == pytest.approx(1.0, abs=1e-4)

    enfatizada = pre_enfasis(norm)
    assert len(enfatizada.muestras) == len(norm.muestras)

    con_silencios = SenalAudio(muestras=silencio + norm.muestras + silencio)
    recortada = recortar_silencios(con_silencios, umbral_energia=0.05, tamano_trama=128)
    assert len(recortada.muestras) < len(con_silencios.muestras)
    assert energia_corto_plazo(recortada.muestras) > 0.05


def test_zcr_distingue_frecuencia_baja_de_alta() -> None:
    baja = generar_tono(200.0, 0.05)
    alta = generar_tono(2000.0, 0.05)
    assert tasa_cruces_por_cero(alta.muestras) > tasa_cruces_por_cero(baja.muestras)


def test_reconocimiento_dtw_identifica_plantilla_cercana() -> None:
    plantillas = {
        "bolsa": generar_tono(300.0, 0.05, amplitud=0.5),
        "envio": generar_tono(2400.0, 0.05, amplitud=0.5),
    }
    consulta = generar_tono(2350.0, 0.05, amplitud=0.45)
    etiqueta, dist = reconocer_palabra_dtw(consulta, plantillas)
    assert etiqueta == "envio"
    assert dist >= 0.0

    with pytest.raises(ValueError, match="al menos una plantilla"):
        reconocer_palabra_dtw(consulta, {})
