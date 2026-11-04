"""La configuración de medición vive fuera del código y no lleva IDs inventados."""

from __future__ import annotations

import re
from pathlib import Path

RAIZ_REPO = Path(__file__).resolve().parents[3]
CONFIG = RAIZ_REPO / "frontend" / "assets" / "js" / "medicion-config.js"

# Formato esperado de cada ID. Vacío = la etiqueta no se carga.
FORMATOS = {
    "ga4": r"G-[A-Z0-9]+",
    "googleAds": r"AW-[0-9]+",
    "googleAdsConversion": r"[A-Za-z0-9_-]+",
    "googleAdsConversionFormulario": r"[A-Za-z0-9_-]+",
    "clarity": r"[a-z0-9]+",
    "metaPixel": r"[0-9]+",
    "gtm": r"GTM-[A-Z0-9]+",
}

MARCADORES = {
    "ga4": "__GA4__",
    "googleAds": "__GOOGLE_ADS__",
    "googleAdsConversion": "__ADS_CONVERSION__",
    "googleAdsConversionFormulario": "__ADS_CONVERSION_FORMULARIO__",
    "clarity": "__CLARITY__",
    "metaPixel": "__META_PIXEL__",
    "gtm": "__GTM__",
}


def _valores() -> dict[str, str]:
    texto = CONFIG.read_text(encoding="utf-8")
    return dict(re.findall(r"^\s*(\w+):\s*'([^']*)'", texto, flags=re.MULTILINE))


def test_config_define_todas_las_claves() -> None:
    assert set(_valores()) == set(FORMATOS)


def test_cada_id_es_marcador_o_vacio_o_con_el_formato_esperado() -> None:
    for clave, valor in _valores().items():
        if valor and valor != MARCADORES.get(clave):
            assert re.fullmatch(FORMATOS[clave], valor), f"formato inesperado en {clave}"


def test_el_repo_conserva_los_marcadores() -> None:
    assert _valores() == MARCADORES


def test_el_codigo_no_lleva_ids_de_medicion() -> None:
    codigo = RAIZ_REPO / "frontend" / "assets" / "js" / "medicion.js"
    assert not re.search(r"G-[A-Z0-9]{6,}|AW-[0-9]{6,}", codigo.read_text(encoding="utf-8"))
