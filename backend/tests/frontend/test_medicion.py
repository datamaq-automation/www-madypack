"""Medición del frontend final: GA4 y píxel de Meta dentro de index.html, detrás del aviso."""

from __future__ import annotations

import re
from pathlib import Path

RAIZ_REPO = Path(__file__).resolve().parents[3]
HTML = (RAIZ_REPO / "frontend" / "index.html").read_text(encoding="utf-8")

FORMATOS = {"ga4": r"G-[A-Z0-9]+", "metaPixel": r"[0-9]{6,20}"}


def _config() -> dict[str, str]:
    bloque = re.search(r"window\.MP_MEDICION = \{(.*?)\};", HTML, flags=re.DOTALL)
    assert bloque, "falta el bloque MP_MEDICION"
    return dict(re.findall(r"^\s*(\w+):\s*'([^']*)'", bloque.group(1), flags=re.MULTILINE))


def test_config_define_las_claves_de_medicion() -> None:
    assert set(_config()) == set(FORMATOS)


def test_cada_id_esta_vacio_o_tiene_el_formato_esperado() -> None:
    for clave, valor in _config().items():
        if valor:
            assert re.fullmatch(FORMATOS[clave], valor), f"formato inesperado en {clave}"


def test_sin_ids_o_fuera_del_dominio_no_se_mide() -> None:
    assert "if (!(ga4 || pixel) || !(enDominio || forzado)) return function () {};" in HTML


def test_las_etiquetas_se_cargan_desde_sus_dominios_oficiales() -> None:
    assert "https://www.googletagmanager.com/gtag/js?id=" in HTML
    assert "https://connect.facebook.net/en_US/fbevents.js" in HTML


def test_el_envio_exitoso_registra_el_pedido() -> None:
    assert "mpTrack('pedido'," in HTML
