# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/frontend/test_origen.py
"""El formulario envía el origen de la visita (SPEC 08) como campos ocultos que arma el script.
Sin consentimiento de por medio: el gclid se guarda siempre (decisión del dueño, 07/11), y la
política de privacidad todavía no lo dice. No se guarda nada en el navegador."""

from __future__ import annotations

from pathlib import Path

RAIZ_REPO = Path(__file__).resolve().parents[2]
VALIDACION_JS = (RAIZ_REPO / "static" / "js" / "cotizacion" / "validacion.js").read_text(
    encoding="utf-8"
)
INICIO = VALIDACION_JS.index("export function construirOrigen")
BLOQUE = VALIDACION_JS[INICIO : VALIDACION_JS.index("export function construirHtmlFallo", INICIO)]


def test_el_script_arma_los_campos_del_origen() -> None:
    for campo in (
        "utm_source",
        "utm_medium",
        "utm_campaign",
        "gclid",
        "pagina_entrada",
        "referrer",
    ):
        assert campo in BLOQUE, campo


def test_el_referrer_solo_manda_el_sitio_externo() -> None:
    assert "new URL(referrer).hostname" in BLOQUE
    assert "host !== hostname" in BLOQUE


def test_el_origen_no_se_guarda_en_el_navegador() -> None:
    assert "localStorage" not in BLOQUE
    assert "sessionStorage" not in BLOQUE
    assert "document.cookie" not in BLOQUE
