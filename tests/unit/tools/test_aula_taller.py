# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/tools/test_aula_taller.py
"""Pruebas de la CLI de aula-taller y corpus sintético (#302)."""

from __future__ import annotations

import json
from pathlib import Path

from tools import aula_taller


def test_aula_taller_inspeccionar_y_evaluar() -> None:
    traza = aula_taller.ejecutar_inspeccion("quiero 2000 bolsas blancas 22x10x30 con manija")
    assert traza["slots_dcg"] is not None
    assert "ranking_vectorial" in traza

    evaluacion = aula_taller.ejecutar_evaluacion()
    assert evaluacion["total_muestras"] == len(aula_taller.CORPUS_SINTETICO)
    exactitud = evaluacion["exactitud"]
    assert isinstance(exactitud, float) and exactitud >= 0.8


def test_aula_taller_audio_genera_wav_y_reporte_json(tmp_path: Path) -> None:
    wav = tmp_path / "muestra.wav"
    reporte = tmp_path / "reporte.json"
    codigo = aula_taller.main(
        ["audio", "--frecuencia", "300", "--salida", str(wav), "--reporte", str(reporte)]
    )
    assert codigo == 0
    assert wav.exists() and reporte.exists()
    datos = json.loads(reporte.read_text(encoding="utf-8"))
    assert datos["dimension_mfcc"] == 13
    assert datos["clase_hmm"] == "grave"
    assert abs(datos["frecuencia_dominante_hz"] - 300.0) <= 65.0


def test_aula_taller_sintetizar_genera_wav(tmp_path: Path) -> None:
    wav = tmp_path / "vocal_a.wav"
    codigo = aula_taller.main(
        ["sintetizar", "--vocal", "a", "--duracion", "0.1", "--salida", str(wav)]
    )
    assert codigo == 0
    assert wav.exists() and wav.stat().st_size > 44
