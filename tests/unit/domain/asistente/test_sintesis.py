# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/domain/asistente/test_sintesis.py
"""Pruebas de síntesis básica por formantes (fuente-filtro) (#315)."""

from __future__ import annotations

import pytest
from src.domain.asistente.services.espectro import magnitud_espectro
from src.domain.asistente.services.sintesis import (
    FORMANTES_VOCALES,
    aplicar_resonador,
    fuente_glotico,
    sintetizar_vocal,
)


def _energia_alrededor(
    muestras: tuple[float, ...], centro_hz: float, fs: int, margen_hz: float = 150.0
) -> float:
    mags = magnitud_espectro(muestras)
    paso = fs / len(muestras)
    return sum(mag for k, mag in enumerate(mags) if abs(k * paso - centro_hz) <= margen_hz)


def test_sintetizar_vocal_produce_picos_en_formantes_f1_y_f2() -> None:
    fs = 16000
    vocal_a = sintetizar_vocal("a", 0.1, f0_hz=120.0, frecuencia_muestreo=fs)
    vocal_i = sintetizar_vocal("i", 0.1, f0_hz=120.0, frecuencia_muestreo=fs)

    assert len(vocal_a.muestras) == 1600
    assert max(abs(m) for m in vocal_a.muestras) == pytest.approx(1.0)

    trama_a = vocal_a.muestras[256:768]
    trama_i = vocal_i.muestras[256:768]
    assert _energia_alrededor(trama_a, 730.0, fs) > _energia_alrededor(trama_a, 2290.0, fs)
    assert _energia_alrededor(trama_i, 2290.0, fs) > _energia_alrededor(trama_i, 730.0, fs)


def test_todas_las_vocales_y_validaciones() -> None:
    for v in FORMANTES_VOCALES:
        senal = sintetizar_vocal(v, 0.05)
        assert senal.frecuencia_muestreo == 16000
        assert len(senal.muestras) == 800

    assert aplicar_resonador((), 500.0, 50.0, 16000) == ()
    with pytest.raises(ValueError, match="vocal desconocida"):
        sintetizar_vocal("x")
    with pytest.raises(ValueError, match="positivos"):
        fuente_glotico(0.0, 0.1)
