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


def test_area_de_mensajes_tiene_alto_minimo_y_crece() -> None:
    mensajes = _regla(".mp-asistente__mensajes")
    assert "min-height: 120px" in mensajes
    assert "flex: 1 1 auto" in mensajes
    assert "overflow-y: auto" in mensajes
