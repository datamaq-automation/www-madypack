# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/frontend/test_asistente_sin_subida_wav.py
"""El chat público no ofrece subir archivos .wav (#350, tarea 3).

Decisión del dueño (16/12/2026). El código de docencia (enviarAudio y el flujo de subida en
static/js/asistente/asistente.js) se conserva; solo se quita el marcado del sitio público.
"""

from __future__ import annotations

from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
PLANTILLA = (RAIZ / "templates/sitio/sections/assistant.html.j2").read_text(encoding="utf-8")
INDEX = (RAIZ / "public/index.html").read_text(encoding="utf-8")


def test_la_plantilla_no_tiene_boton_ni_input_de_subida_wav() -> None:
    assert "mp-asistente__audio-btn" not in PLANTILLA
    assert "mp-asistente__audio-input" not in PLANTILLA
    assert 'accept=".wav' not in PLANTILLA


def test_el_sitio_publicado_no_tiene_subida_wav() -> None:
    assert "mp-asistente__audio-btn" not in INDEX
    assert "mp-asistente__audio-input" not in INDEX
