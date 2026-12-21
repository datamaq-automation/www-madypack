# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/frontend/test_consentimiento.py
"""Aviso de cookies: Aceptar y Rechazar con igual peso y sin etiquetas incrustadas."""

from __future__ import annotations

import re
from pathlib import Path

RAIZ_REPO = Path(__file__).resolve().parents[2]
HTML = (RAIZ_REPO / "public" / "index.html").read_text(encoding="utf-8")


def _boton(valor: str) -> str:
    coincidencias: list[str] = re.findall(r"<button([^>]*)data-consent=\"" + valor + r"\"", HTML)
    assert len(coincidencias) == 1, f"botón {valor} ausente o duplicado"
    return coincidencias[0]


def test_banner_existe_y_empieza_oculto() -> None:
    assert re.search(r'<section class="mp-consent-banner" id="mp-consent"[^>]* hidden>', HTML)


def test_botones_con_texto_aceptar_y_rechazar() -> None:
    assert re.search(r'data-consent="si">Aceptar</button>', HTML)
    assert re.search(r'data-consent="no">Rechazar</button>', HTML)


def test_aceptar_y_rechazar_tienen_la_misma_clase_de_peso() -> None:
    clases = {valor: re.findall(r'class="([^"]*)"', _boton(valor)) for valor in ("si", "no")}
    assert clases["si"] == clases["no"], clases
    assert len(clases["si"]) == 1, "cada botón debe tener una sola clase"


def test_ninguna_etiqueta_de_medicion_se_carga_desde_el_html() -> None:
    assert not re.search(r"<script[^>]+src=\"[^\"]*(googletagmanager|clarity\.ms|facebook)", HTML)
