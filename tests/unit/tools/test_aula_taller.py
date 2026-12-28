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


def test_aula_taller_modificar_audio_y_evaluar_intenciones(tmp_path: Path, capsys: object) -> None:
    from src.adapters.asistente.gateways.audio_wav import AudioWavGateway, guardar_wav
    from src.domain.asistente.value_objects import SenalAudio

    entrada = tmp_path / "entrada.wav"
    salida = tmp_path / "salida.wav"
    silencio = (0.0,) * 256
    tono = tuple(0.05 if i % 2 == 0 else -0.05 for i in range(256))
    guardar_wav(entrada, SenalAudio(muestras=silencio + tono + silencio, frecuencia_muestreo=16000))

    assert (
        aula_taller.main(["modificar-audio", "--entrada", str(entrada), "--salida", str(salida)])
        == 0
    )
    leida = AudioWavGateway(salida).leer_senal()
    assert 0 < len(leida.muestras) < 768

    res = aula_taller.ejecutar_evaluacion(corpus_intenciones=True)
    assert res["k"] == 5
    macro_f1 = res["macro_f1"]
    assert isinstance(macro_f1, float) and macro_f1 >= 0.8

    cal = aula_taller.ejecutar_evaluacion(corpus_intenciones=True, calibrar=True)
    assert "knn" in cal and "calibracion_umbrales" in cal
    umbrales = cal["calibracion_umbrales"]
    assert isinstance(umbrales, list) and len(umbrales) == 6

    grp = aula_taller.ejecutar_agrupar("kmeans", 7)
    assert grp["k"] == 7
    clusters = grp["clusters"]
    assert isinstance(clusters, list) and len(clusters) == 7
    assert aula_taller.main(["agrupar", "--metodo", "aglomerativo", "--k", "5"]) == 0


def test_evaluar_incluye_mlp_en_comparativa() -> None:
    salida = aula_taller.ejecutar_evaluacion(
        corpus_intenciones=True, calibrar=True, incluir_mlp=True
    )
    assert "mlp" in salida
    assert aula_taller.main(["evaluar", "--corpus-intenciones", "--calibrar", "--incluir-mlp"]) == 0


def test_imagen_aula_taller_procesa_svg_y_guarda_png(tmp_path: Path) -> None:
    svg = tmp_path / "logo.svg"
    svg.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" width="32" height="32">'
        '<rect x="4" y="4" width="24" height="24" fill="#111111"/></svg>',
        encoding="utf-8",
    )
    salida = tmp_path / "salida.png"
    res = aula_taller.ejecutar_imagen(svg, salida, colores=1, lpi=65, tintas="negro")
    assert res["ancho"] == 32 and res["alto"] == 32
    cobertura = res["cobertura_tinta_pct"]
    assert isinstance(cobertura, float) and cobertura > 0
    assert salida.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
    assert aula_taller.main(["imagen", "--entrada", str(svg), "--colores", "1"]) == 0
