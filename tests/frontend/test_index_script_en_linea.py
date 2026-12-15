# SPDX-License-Identifier: AGPL-3.0-or-later
"""Caracterización del JavaScript en línea de index.html (Issue #76, PR 1 del plan de migración).

No prueba comportamiento del navegador: fija los datos que hoy están duplicados entre el script
en línea, `cotizacion/dominio.js` y el catálogo del backend, y la forma del evento "pedido".
Si un PR de la migración rompe alguna igualdad, falla acá.
"""

from __future__ import annotations

import re
from pathlib import Path

from domain.catalogo.value_objects import (
    CANTIDAD_MINIMA,
    LOGOS,
    MANIJAS,
    MAX_BOLSAS,
    MEDIDAS,
    PAPELES,
)

RAIZ = Path(__file__).resolve().parents[2]
INDEX = (RAIZ / "public" / "index.html").read_text(encoding="utf-8")
DOMINIO = (RAIZ / "public" / "assets" / "js" / "cotizacion" / "dominio.js").read_text(
    encoding="utf-8"
)


def _scripts_en_linea() -> list[str]:
    abiertos = re.findall(r'<script(?: type="module")?>(.*?)</script>', INDEX, flags=re.S)
    return [s for s in abiertos if s.strip()]


def test_hay_dos_scripts_en_linea_el_del_tema_y_el_principal() -> None:
    scripts = _scripts_en_linea()
    assert len(scripts) == 2, (
        "cambió la cantidad de scripts en línea: actualizar docs/inventario-js-index.md"
    )
    assert "madypack-theme" in scripts[0]
    assert "mp-form" in scripts[1]


def test_limites_del_pedido_en_linea_igualan_a_dominio_y_catalogo() -> None:
    principal = _scripts_en_linea()[1]
    en_linea = re.search(r"MIN_TOTAL = (\d+)", principal)
    assert en_linea is not None
    minimo = int(en_linea.group(1))
    # El máximo de líneas ya no está en el script en línea: lo toma lineas.js desde dominio.js.
    dominio_max = re.search(r"MAX_LINEAS = (\d+)", DOMINIO)
    dominio_min = re.search(r"MINIMO_TOTAL = (\d+)", DOMINIO)
    assert dominio_max is not None and dominio_min is not None
    assert int(dominio_max.group(1)) == MAX_BOLSAS
    assert minimo == int(dominio_min.group(1)) == CANTIDAD_MINIMA


def test_las_opciones_del_selector_igualan_al_catalogo() -> None:
    for opcion in (*PAPELES, *MANIJAS, *MEDIDAS, *LOGOS):
        assert f">{opcion}<" in INDEX or f'value="{opcion}"' in INDEX, f"falta en el HTML: {opcion}"


def test_el_evento_pedido_lleva_id_transaccion_y_valor_estimado() -> None:
    envio = (RAIZ / "public" / "assets" / "js" / "cotizacion" / "envio.js").read_text(
        encoding="utf-8"
    )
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
    envio = (RAIZ / "public" / "assets" / "js" / "cotizacion" / "envio.js").read_text(
        encoding="utf-8"
    )
    assert envio.index("if (!(data && data.ok))") < envio.index("track('pedido'")


def test_el_tiempo_antispam_se_calcula_al_enviar() -> None:
    envio = (RAIZ / "public" / "assets" / "js" / "cotizacion" / "envio.js").read_text(
        encoding="utf-8"
    )
    assert "started.value = String(Date.now() - startTime)" in envio
