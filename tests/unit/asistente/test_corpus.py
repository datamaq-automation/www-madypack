# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/asistente/test_corpus.py
"""Corpus de regresión del asistente (SPEC 20): frases sintéticas con su resultado esperado."""

from __future__ import annotations

from dataclasses import asdict
from pathlib import Path
from typing import Any

import pytest
import yaml
from src.domain.asistente.services.dialogo import Lexico, clasificar, extraer, normalizar

from tests.unit.catalogo.vigente import CATALOGO

CASOS: list[dict[str, Any]] = yaml.safe_load(
    (Path(__file__).parent / "corpus" / "frases.yaml").read_text(encoding="utf-8")
)
LEXICO = Lexico(CATALOGO)


@pytest.mark.parametrize("caso", CASOS, ids=[c["frase"] for c in CASOS])
def test_cada_frase_da_su_intencion_y_sus_slots(caso: dict[str, Any]) -> None:
    texto = normalizar(caso["frase"])
    slots = extraer(texto, LEXICO)
    esperados = caso.get("slots", {})
    obtenidos = {k: v for k, v in asdict(slots).items() if v is not None and k != "conflictos"}
    assert obtenidos == esperados
    assert list(slots.conflictos) == caso.get("conflictos", [])
    assert clasificar(texto, slots) == caso["intencion"]


def test_el_corpus_cubre_todas_las_intenciones() -> None:
    from src.domain.asistente.services.dialogo import INTENCIONES

    assert {c["intencion"] for c in CASOS} == set(INTENCIONES)
