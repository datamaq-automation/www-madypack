# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/frontend/test_asistente_accesibilidad.py
"""Accesibilidad del panel y del formulario de contacto de MadyBot (#350, tarea 2).

WCAG 2.2 AA: diálogo con nombre (4.1.2), Escape y foco de vuelta (2.1.1, 2.4.3), etiquetas
asociadas (1.3.1, 3.3.2), autocomplete (1.3.5), error en región role=alert (4.1.3) y aria-invalid.
"""

from __future__ import annotations

import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
PLANTILLA = (RAIZ / "templates/sitio/sections/assistant.html.j2").read_text(encoding="utf-8")
ASISTENTE_JS = (RAIZ / "static/js/asistente/asistente.js").read_text(encoding="utf-8")
CONTACTO_JS = (RAIZ / "static/js/asistente/contacto.js").read_text(encoding="utf-8")


def test_el_panel_es_un_dialogo_con_nombre() -> None:
    panel = re.search(r'<div id="mp-asistente-panel"[^>]*>', PLANTILLA)
    assert panel, "falta el panel del asistente"
    assert 'role="dialog"' in panel.group(0)
    assert 'aria-labelledby="mp-asistente-titulo"' in panel.group(0)
    assert 'id="mp-asistente-titulo"' in PLANTILLA


def test_escape_cierra_y_devuelve_el_foco_al_boton_que_abre() -> None:
    assert "evento.key === 'Escape'" in ASISTENTE_JS
    assert "abrir.focus()" in ASISTENTE_JS
    assert "cerrarPanel" in ASISTENTE_JS


def test_cada_campo_de_contacto_tiene_etiqueta_y_autocomplete() -> None:
    assert "etiqueta.htmlFor = id" in CONTACTO_JS
    for autocomplete in ("name", "email", "tel", "organization"):
        assert f"autocomplete: '{autocomplete}'" in CONTACTO_JS


def test_el_error_se_anuncia_y_marca_los_campos() -> None:
    assert "err.setAttribute('role', 'alert')" in CONTACTO_JS
    assert "aria-invalid" in CONTACTO_JS


def test_los_mensajes_son_un_registro_con_nombre_y_enfocable() -> None:
    mensajes = re.search(r'<div class="mp-asistente__mensajes"[^>]*>', PLANTILLA)
    assert mensajes
    for atributo in ('role="log"', 'aria-live="polite"', "aria-label=", 'tabindex="0"'):
        assert atributo in mensajes.group(0)
