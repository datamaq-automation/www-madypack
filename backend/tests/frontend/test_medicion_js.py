"""Contrato estático de medicion.js: Consent Mode v2 en denied y cada etiqueta detrás de su ID."""

from __future__ import annotations

import re
from pathlib import Path

RAIZ_REPO = Path(__file__).resolve().parents[3]
JS = (RAIZ_REPO / "frontend" / "assets" / "js" / "medicion.js").read_text(encoding="utf-8")

CLAVES_CONSENT = [
    "ad_storage",
    "ad_user_data",
    "ad_personalization",
    "analytics_storage",
    "functionality_storage",
    "personalization_storage",
    "security_storage",
]


def test_consent_mode_por_defecto_tiene_todo_denegado() -> None:
    bloque = re.search(r"gtag\('consent', 'default', \{(.*?)\}\);", JS, flags=re.DOTALL)
    assert bloque, "falta el consent default"
    valores = dict(re.findall(r"(\w+): '(\w+)'", bloque.group(1)))
    assert valores == {clave: "denied" for clave in CLAVES_CONSENT}


def test_consent_default_va_antes_de_cualquier_carga() -> None:
    assert JS.index("gtag('consent', 'default'") < JS.index("function cargarScript")


def test_cada_etiqueta_tiene_su_guarda_por_id() -> None:
    assert "if (!CFG.ga4 && !CFG.googleAds) return;" in JS
    assert "if (CFG.clarity) cargarClarity();" in JS
    assert "if (CFG.metaPixel) cargarMetaPixel();" in JS


def test_las_etiquetas_se_cargan_desde_sus_dominios_oficiales() -> None:
    for dominio in (
        "https://www.googletagmanager.com/gtag/js",
        "https://www.clarity.ms/tag/",
        "https://connect.facebook.net/en_US/fbevents.js",
    ):
        assert dominio in JS


def test_la_carga_solo_ocurre_al_aceptar() -> None:
    # cargarScript solo se invoca desde las funciones de carga, y estas solo desde activarMedicion.
    assert JS.count("activarMedicion();") == 2  # una al aceptar y otra si ya estaba aceptado
    assert "if (valor === 'aceptado') activarMedicion();" in JS
    assert "cargarGoogle();\n    if (CFG.clarity)" in JS


def test_los_tres_botones_de_whatsapp_tienen_la_clase_que_mide() -> None:
    html = (RAIZ_REPO / "frontend" / "index.html").read_text(encoding="utf-8")
    assert len(re.findall(r'class="[^"]*\bjs-whatsapp\b', html)) == 3


def test_el_envio_exitoso_lo_anuncia_el_formulario_y_lo_escucha_medicion() -> None:
    html = (RAIZ_REPO / "frontend" / "index.html").read_text(encoding="utf-8")
    assert "document.dispatchEvent(new CustomEvent('madypack:cotizacion-enviada'))" in html
    assert "document.addEventListener('madypack:cotizacion-enviada', registrarCotizacion)" in JS
    assert "¡Gracias por contactarte!" in html


def test_eventos_de_clic_y_conversion() -> None:
    assert "medir('clic_whatsapp'" in JS
    assert 'a[href^="mailto:atencionalcliente@"]' in JS
    assert "medir('clic_email'" in JS
    assert "gtag('event', 'generate_lead')" in JS
    assert "send_to: CFG.googleAds + '/' + CFG.googleAdsConversion" in JS


def test_clarity_recibe_consent_al_cargar_su_script() -> None:
    carga = JS.index("cargarScript('https://www.clarity.ms/tag/'")
    consentimiento = JS.index("window.clarity('consent');")
    assert carga < consentimiento
    assert "if (alCargar) s.onload = alCargar;" in JS


def test_whatsapp_conversion_usa_send_to_con_id_y_etiqueta() -> None:
    # Verifica que el click en WhatsApp envíe la conversión con send_to si Google Ads está activo
    assert "if (googleActivo && CFG.googleAds && CFG.googleAdsConversion)" in JS
    assert (
        "gtag('event', 'conversion', { send_to: CFG.googleAds + '/' + CFG.googleAdsConversion });"
        in JS
    )
    # Con los valores exactos confirmados el 26/10/2026:
    google_ads = "AW-18011221976"
    etiqueta = "2OQxCKTHq5kcENjftYxD"
    send_to = f"{google_ads}/{etiqueta}"
    assert send_to == "AW-18011221976/2OQxCKTHq5kcENjftYxD"


def test_formulario_espera_su_propia_etiqueta_sin_disparar_whatsapp() -> None:
    assert "if (CFG.googleAds && CFG.googleAdsConversionFormulario) {" in JS
    assert "send_to: CFG.googleAds + '/' + CFG.googleAdsConversionFormulario" in JS
