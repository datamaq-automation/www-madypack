"""Banner de consentimiento: Aceptar y Rechazar con igual peso y sin etiquetas incrustadas."""

from __future__ import annotations

import re
from pathlib import Path

RAIZ_REPO = Path(__file__).resolve().parents[3]
FRONTEND = RAIZ_REPO / "frontend"
HTML = (FRONTEND / "index.html").read_text(encoding="utf-8")


def _boton(valor: str) -> str:
    coincidencias: list[str] = re.findall(
        r"<button([^>]*)data-consentimiento=\"" + valor + r"\"", HTML
    )
    assert len(coincidencias) == 1, f"botón {valor} ausente o duplicado"
    return coincidencias[0]


def test_banner_existe_y_empieza_oculto() -> None:
    assert re.search(r'<div class="mp-consent" id="mp-consent"[^>]* hidden>', HTML)


def test_aceptar_y_rechazar_tienen_la_misma_clase() -> None:
    clase_aceptar = re.search(r'class="([^"]*)"', _boton("aceptado"))
    clase_rechazar = re.search(r'class="([^"]*)"', _boton("rechazado"))
    assert clase_aceptar and clase_rechazar
    assert clase_aceptar.group(1) == clase_rechazar.group(1)


def test_botones_con_texto_aceptar_y_rechazar() -> None:
    assert re.search(r'data-consentimiento="aceptado">Aceptar</button>', HTML)
    assert re.search(r'data-consentimiento="rechazado">Rechazar</button>', HTML)


def test_css_y_js_de_consentimiento_enlazados() -> None:
    assert 'href="assets/css/consentimiento.css' in HTML
    assert re.search(r'<script src="assets/js/medicion\.js" defer></script>', HTML)
    assert re.search(r'<script src="assets/js/medicion-config\.js" defer></script>', HTML)


def test_ninguna_etiqueta_de_medicion_esta_incrustada_en_el_html() -> None:
    for marca in ("googletagmanager", "gtag(", "clarity.ms", "connect.facebook.net", "fbq("):
        assert marca not in HTML, f"etiqueta incrustada en el HTML: {marca}"


def test_formulario_enmascarado_para_clarity() -> None:
    assert re.search(r'<form[^>]*id="mp-form"[^>]*data-clarity-mask="true"', HTML)
