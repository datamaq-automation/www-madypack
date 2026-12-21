# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/frontend/test_index_script_en_linea.py
"""Caracterización del JavaScript en línea de index.html (Issue #76, PR 1 del plan de migración).

No prueba comportamiento del navegador: fija los datos que hoy están duplicados entre el script
en línea, el bloque de configuración y el catálogo del backend, y la forma del evento "pedido".
Si un PR de la migración rompe alguna igualdad, falla acá.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from tests.unit.catalogo.vigente import (
    CANTIDAD_MINIMA,
    LOGOS,
    MANIJAS,
    MAX_BOLSAS,
    MEDIDAS,
    PAPELES,
)

RAIZ = Path(__file__).resolve().parents[2]
INDEX = (RAIZ / "public" / "index.html").read_text(encoding="utf-8")


def _scripts_en_linea() -> list[str]:
    abiertos = re.findall(r'<script(?: type="module")?>(.*?)</script>', INDEX, flags=re.S)
    return [s for s in abiertos if s.strip()]


def test_hay_un_solo_script_en_linea_el_del_tema() -> None:
    scripts = _scripts_en_linea()
    assert len(scripts) == 1, "solo debe quedar el script síncrono del tema en <head>"
    assert "madypack-theme" in scripts[0]


def test_los_limites_del_pedido_llegan_al_js_en_el_bloque_de_configuracion() -> None:
    bloque = re.search(r'<script type="application/json" id="config">(.*?)</script>', INDEX)
    assert bloque is not None
    assert json.loads(bloque[1]) == {"cantidad_minima": CANTIDAD_MINIMA, "max_bolsas": MAX_BOLSAS}


def test_el_js_de_cotizacion_no_copia_los_limites() -> None:
    for archivo in sorted((RAIZ / "static" / "js" / "cotizacion").glob("*.js")):
        texto = archivo.read_text(encoding="utf-8")
        assert not re.search(r"\b1\.?000\b|MAX_LINEAS|MINIMO_TOTAL|MIN_TOTAL_PEDIDO", texto), (
            archivo
        )


def test_las_opciones_del_selector_son_las_del_catalogo() -> None:
    for campo, opciones in (
        ("papel", PAPELES),
        ("manija", MANIJAS),
        ("medida", MEDIDAS),
        ("logo", LOGOS),
    ):
        selector = re.search(rf'name="bolsas\[0\]\[{campo}\]">(.*?)</select>', INDEX, re.S)
        assert selector is not None, campo
        pares = re.findall(r'<option value="([^"]*)"[^>]*>([^<]*)</option>', selector[1])
        assert pares == [("", "Seleccionar"), *((o, o) for o in opciones)]


def test_el_evento_pedido_lleva_id_transaccion_y_valor_estimado() -> None:
    envio = (RAIZ / "static" / "js" / "cotizacion" / "envio.js").read_text(encoding="utf-8")
    llamada = re.search(r"track\('pedido', \{(.*?)\}\)", envio, flags=re.S)
    assert llamada is not None
    campos = llamada.group(1)
    for esperado in (
        "tipos_de_bolsa",
        "unidades",
        "content_name",
        "id_transaccion",
        "valor_estimado",
    ):
        assert esperado in campos
    assert "data.valor_estimado" in campos and "data.id_transaccion" in campos


def test_el_envio_mide_solo_si_el_servidor_respondio_ok() -> None:
    envio = (RAIZ / "static" / "js" / "cotizacion" / "envio.js").read_text(encoding="utf-8")
    assert envio.index("if (!(data && data.ok))") < envio.index("track('pedido'")


def test_el_tiempo_antispam_se_calcula_al_enviar() -> None:
    envio = (RAIZ / "static" / "js" / "cotizacion" / "envio.js").read_text(encoding="utf-8")
    assert "started.value = String(Date.now() - startTime)" in envio
