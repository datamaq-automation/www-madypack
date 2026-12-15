# SPDX-License-Identifier: AGPL-3.0-or-later
"""Pruebas del subcomando reconocer (corpus .wav y comparación DTW vs HMM) (#316)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from adapters.asistente.gateways.audio_wav import guardar_wav
from domain.asistente.sintesis import sintetizar_vocal
from tools import aula_taller


def test_reconocer_compara_dtw_y_hmm_sobre_lote_wav(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clases = {"bolsas": "a", "kraft": "i"}
    for etiqueta, vocal in clases.items():
        for idx, f0 in enumerate((115.0, 125.0)):
            ruta = tmp_path / etiqueta / f"muestra_{idx}.wav"
            guardar_wav(ruta, sintetizar_vocal(vocal, 0.08, f0_hz=f0))

    codigo = aula_taller.main(["reconocer", "--carpeta", str(tmp_path)])
    assert codigo == 0
    salida = json.loads(capsys.readouterr().out)
    assert salida["total_audios"] == 4
    assert salida["clases"] == ["bolsas", "kraft"]
    assert salida["dtw"]["exactitud"] == 1.0
    assert salida["hmm"]["exactitud"] == 1.0
    assert salida["hmm"]["matriz_confusion"] == {"bolsas->bolsas": 2, "kraft->kraft": 2}


def test_reconocer_falla_con_menos_de_dos_clases(tmp_path: Path) -> None:
    guardar_wav(tmp_path / "unica" / "a.wav", sintetizar_vocal("a", 0.05))
    with pytest.raises(ValueError, match="al menos 2 carpetas"):
        aula_taller.ejecutar_reconocimiento(tmp_path)
