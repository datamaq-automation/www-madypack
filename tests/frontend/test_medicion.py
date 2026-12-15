# SPDX-License-Identifier: AGPL-3.0-or-later
"""Medición del frontend final: GA4 y píxel de Meta, detrás del aviso de cookies.

Los IDs no están en index.html: viven en assets/js/medicion-config.js con marcadores que instalar.sh
reemplaza al instalar cada release (MADY_GA4, MADY_META_PIXEL en instalar.env).
"""

from __future__ import annotations

import re
from pathlib import Path

RAIZ_REPO = Path(__file__).resolve().parents[2]
HTML = (RAIZ_REPO / "public" / "index.html").read_text(encoding="utf-8")
CONFIG = (RAIZ_REPO / "public" / "assets" / "js" / "medicion-config.js").read_text(encoding="utf-8")
MODULO = (RAIZ_REPO / "public" / "assets" / "js" / "medicion" / "medicion.js").read_text(
    encoding="utf-8"
)

FORMATOS = {
    "ga4": r"G-[A-Z0-9]+",
    "metaPixel": r"[0-9]{6,20}",
    "googleAds": r"AW-[0-9]+",
    "gtm": r"GTM-[A-Z0-9]+",
}
MARCADORES = {
    "ga4": "__GA4__",
    "metaPixel": "__META_PIXEL__",
    "googleAds": "__GOOGLE_ADS__",
    "gtm": "__GTM__",
}


def _config() -> dict[str, str]:
    bloque = re.search(r"window\.MP_MEDICION = \{(.*?)\};", CONFIG, flags=re.DOTALL)
    assert bloque, "falta el bloque MP_MEDICION en medicion-config.js"
    return dict(re.findall(r"^\s*(\w+):\s*'([^']*)'", bloque.group(1), flags=re.MULTILINE))


def test_config_define_las_claves_de_medicion() -> None:
    assert set(_config()) == set(FORMATOS)


def test_en_el_repo_los_ids_son_marcadores_y_no_se_mide() -> None:
    config = _config()
    for clave, marcador in MARCADORES.items():
        assert config[clave] == marcador, f"{clave} debe quedar con su marcador en el repo"


def test_los_marcadores_son_los_que_reemplaza_el_instalador() -> None:
    instalador = (RAIZ_REPO / "deploy" / "instalar.sh").read_text(encoding="utf-8")
    for marcador in MARCADORES.values():
        assert f"s/{marcador}/" in instalador, f"instalar.sh no reemplaza {marcador}"


def test_index_carga_la_configuracion_y_no_tiene_ids_propios() -> None:
    assert '<script src="assets/js/medicion-config.js?v=__VERSION__"></script>' in HTML
    assert "G-0JCXJ6VGG3" not in HTML
    assert "window.MP_MEDICION = {" not in HTML


def test_solo_se_carga_el_contenedor_de_gtm_desde_su_dominio_oficial() -> None:
    # GA4, Ads y Meta se disparan desde el contenedor: el sitio no carga sus scripts.
    assert "https://www.googletagmanager.com/gtm.js?id=" in MODULO
    assert "https://www.googletagmanager.com/gtag/js?id=" not in MODULO
    assert "https://connect.facebook.net/en_US/fbevents.js" not in MODULO


def test_clarity_no_esta_en_la_configuracion_ni_en_el_modulo() -> None:
    assert "clarity" not in _config()
    assert "clarity" not in MODULO.lower()


def test_el_sitio_no_envia_directo_a_las_plataformas() -> None:
    # GTM es la única vía de medición: el módulo no manda eventos ni conversiones por su cuenta.
    assert "gtag('event'" not in MODULO
    assert "'conversion'" not in MODULO
    assert "fbq('track', EVENTOS" not in MODULO


def test_un_error_de_medicion_no_llega_al_formulario() -> None:
    # El registro va en try/catch; el catch avisa por la depuración, sin el detalle del error.
    assert "try {" in MODULO and "} catch {" in MODULO
    assert (
        "depurar('error', { evento: nombre, motivo: 'excepción al registrar (sin detalle)' });"
        in MODULO
    )


def test_la_medicion_es_un_modulo_y_index_lo_carga_con_version() -> None:
    assert (
        '<script type="module" src="assets/js/medicion/medicion.js?v=__VERSION__"></script>' in HTML
    )
    assert (
        '<script type="module" src="assets/js/cotizacion/arranque.js?v=__VERSION__"></script>'
        in HTML
    )


def test_el_envio_exitoso_registra_el_pedido() -> None:
    envio = (RAIZ_REPO / "public" / "assets" / "js" / "cotizacion" / "envio.js").read_text(
        encoding="utf-8"
    )
    assert "track('pedido'," in envio


def test_gtm_no_tiene_noscript_porque_cargaria_sin_consentimiento() -> None:
    # Decisión C: GTM se carga solo después del consentimiento; un <noscript> lo cargaría antes.
    assert "googletagmanager.com/ns.html" not in HTML
    for bloque in re.findall(r"<noscript.*?</noscript>", HTML, flags=re.DOTALL):
        assert "googletagmanager" not in bloque
