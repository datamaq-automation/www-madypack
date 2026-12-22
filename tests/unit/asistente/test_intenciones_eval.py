# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/asistente/test_intenciones_eval.py
"""Evaluación offline k-fold sobre el corpus sintético de intenciones (#459)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from src.domain.asistente.services.dialogo import INTENCIONES
from src.domain.asistente.services.pcfg_evaluacion import evaluar_kfold

RAIZ = Path(__file__).resolve().parents[3]
CORPUS_INTENCIONES = RAIZ / "data" / "asistente" / "intenciones.yaml"


def _cargar_ejemplos() -> list[tuple[str, str]]:
    datos: dict[str, Any] = yaml.safe_load(CORPUS_INTENCIONES.read_text(encoding="utf-8"))
    bloque = datos["intenciones"]
    return [(frase, intencion) for intencion, frases in bloque.items() for frase in frases]


def test_corpus_intenciones_cubre_todas_las_clases() -> None:
    ejemplos = _cargar_ejemplos()
    clases = {intencion for _, intencion in ejemplos}
    assert clases == set(INTENCIONES)


def test_evaluacion_kfold_supera_umbral_f1() -> None:
    ejemplos = _cargar_ejemplos()
    resultado = evaluar_kfold(ejemplos, k=5, n=1, k_suavizado=0.2)
    assert resultado.exactitud >= 0.80
    assert resultado.macro_f1 >= 0.80
