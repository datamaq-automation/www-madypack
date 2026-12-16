# SPDX-License-Identifier: AGPL-3.0-or-later
"""El panel del asistente no debe quedar bajo el encabezado sticky (#350, tarea 1).

El panel es fixed con bottom: 96px; su alto máximo tiene que dejar libre el encabezado
(var(--header-h)) más el margen inferior. Si no, el botón de cerrar queda tapado.
"""

from __future__ import annotations

import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
CSS = (RAIZ / "static/css/asistente.css").read_text(encoding="utf-8")


def _regla(selector: str) -> str:
    m = re.search(re.escape(selector) + r"\s*\{([^}]*)\}", CSS)
    assert m, f"falta la regla {selector}"
    return m.group(1)


def test_alto_del_panel_deja_libre_el_encabezado() -> None:
    panel = _regla(".mp-asistente__panel")
    assert "max-height: min(520px, calc(100vh - var(--header-h) - 112px))" in panel


def test_cabecera_del_panel_no_se_encoge() -> None:
    assert "flex-shrink: 0" in _regla(".mp-asistente__head")


def test_el_panel_es_columna_con_overflow_oculto() -> None:
    panel = _regla(".mp-asistente__panel")
    assert "display: flex" in panel
    assert "flex-direction: column" in panel
    assert "overflow: hidden" in panel, "el panel no puede tener overflow visible"


def test_las_opciones_tienen_alto_maximo_y_scroll_propio() -> None:
    opciones = _regla(".mp-asistente__opciones")
    assert re.search(r"max-height:\s*\d+%", opciones), "las opciones necesitan max-height"
    assert "overflow-y: auto" in opciones


def test_el_formulario_no_se_encoge_y_queda_al_pie() -> None:
    assert "flex-shrink: 0" in _regla(".mp-asistente__form")


def test_area_de_mensajes_comparte_el_alto_y_hace_scroll() -> None:
    mensajes = _regla(".mp-asistente__mensajes")
    assert "flex: 1 1 0" in mensajes
    assert "min-height: 0" in mensajes
    assert "overflow-y: auto" in mensajes
