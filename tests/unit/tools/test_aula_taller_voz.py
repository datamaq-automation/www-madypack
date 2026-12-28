# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/tools/test_aula_taller_voz.py
"""Pruebas del subcomando reconocer (corpus .wav y comparación DTW vs HMM) (#316)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from src.adapters.asistente.gateways.audio_wav import guardar_wav
from src.domain.asistente.services.hmm import ClasificadorHMM
from src.domain.asistente.services.sintesis import sintetizar_vocal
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


def test_entrenar_voz_exporta_y_reconstruye_modelo_json(tmp_path: Path) -> None:
    corpus_dir = tmp_path / "datos"
    for etiqueta, vocal in (("bolsas", "a"), ("kraft", "i")):
        for idx, f0 in enumerate((115.0, 125.0)):
            guardar_wav(
                corpus_dir / etiqueta / f"m_{idx}.wav", sintetizar_vocal(vocal, 0.08, f0_hz=f0)
            )
    modelo_json = tmp_path / "modelo.json"
    codigo = aula_taller.main(
        [
            "entrenar-voz",
            "--carpeta",
            str(corpus_dir),
            "--salida",
            str(modelo_json),
            "--umbral",
            "0.6",
        ]
    )
    assert codigo == 0
    assert modelo_json.exists()
    cargado = json.loads(modelo_json.read_text(encoding="utf-8"))
    assert cargado["umbral_confianza"] == 0.6
    clf = ClasificadorHMM.desde_dict(cargado["modelo"])
    assert sorted(clf.modelos) == ["bolsas", "kraft"]
