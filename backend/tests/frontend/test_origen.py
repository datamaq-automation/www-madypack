# SPDX-License-Identifier: AGPL-3.0-or-later
"""El formulario envía el origen de la visita (SPEC 08) como campos ocultos que arma el script.
Sin consentimiento de por medio: el gclid se guarda siempre (decisión del dueño, 07/11), y la
política de privacidad todavía no lo dice. No se guarda nada en el navegador."""

from __future__ import annotations

from pathlib import Path

RAIZ_REPO = Path(__file__).resolve().parents[3]
HTML = (RAIZ_REPO / "frontend" / "index.html").read_text(encoding="utf-8")
INICIO = HTML.index("Origen de la visita (SPEC 08)")
BLOQUE = HTML[INICIO : HTML.index("Líneas del pedido", INICIO)]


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
    assert "new URL(document.referrer).hostname" in BLOQUE
    assert "host !== location.hostname" in BLOQUE


def test_el_origen_no_se_guarda_en_el_navegador() -> None:
    assert "localStorage" not in BLOQUE
    assert "sessionStorage" not in BLOQUE
    assert "document.cookie" not in BLOQUE
