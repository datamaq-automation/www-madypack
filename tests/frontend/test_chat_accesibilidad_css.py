# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/frontend/test_chat_accesibilidad_css.py
"""Reglas de accesibilidad del chat que dependen solo de la hoja de estilos (#350)."""

from __future__ import annotations

import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
CSS = (RAIZ / "static" / "css" / "asistente.css").read_text(encoding="utf-8")


def test_el_grupo_de_opciones_vacio_no_se_expone() -> None:
    assert ".mp-asistente__opciones:empty { display: none; }" in CSS


def test_con_muy_poco_alto_se_desplaza_el_panel_entero() -> None:
    bloque = re.search(r"@media \(max-height: 400px\) \{(.*?)\n\}", CSS, flags=re.DOTALL)
    assert bloque and ".mp-asistente__panel { overflow-y: auto; }" in bloque.group(1)
