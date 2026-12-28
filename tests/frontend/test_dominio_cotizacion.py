# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/frontend/test_dominio_cotizacion.py
"""Reglas del pedido (assets/js/cotizacion/dominio.js), ejecutadas con Node si está instalado.

El módulo es ES nativo y no tiene dependencias: se copia a una carpeta temporal como .mjs
y se importa desde Node. Sin Node, la prueba se omite; no se agrega ninguna dependencia al repo.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

RAIZ_REPO = Path(__file__).resolve().parents[2]
DOMINIO = RAIZ_REPO / "static" / "js" / "cotizacion" / "dominio.js"

NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="node no está instalado")

SCRIPT = """
import * as d from './dominio.mjs';
const formatear = (n) => n.toLocaleString('es-AR');
const casos = {
  total_vacio: d.textoTotal(['', ''], formatear, 1000),
  total_bajo: d.textoTotal(['400', '300'], formatear, 1000),
  total_ok: d.textoTotal(['600', '400'], formatear, 1000),
  total_miles: d.textoTotal(['2000', '500'], formatear, 1000),
  unidades: d.totalUnidades(['2000', '', 'x', '-5', '3']),
  lineas: d.lineasConCantidad(['2000', '', '0', '1']),
  celular_vacio: d.celularValido(''),
  celular_corto: d.celularValido('1234567'),
  celular_ok: d.celularValido('+54 11 5555-0000'),
  resumen: d.resumenPedido(['2000', '500']),
  total_otro_minimo: d.textoTotal(['1000'], formatear, 2500),
  alcanza_bajo: d.alcanzaMinimo(['400', '599'], 1000),
  alcanza_justo: d.alcanzaMinimo(['600', '400'], 1000),
  alcanza_vacio: d.alcanzaMinimo(['', 'x'], 1000),
};
console.log(JSON.stringify(casos));
"""


def _ejecutar(tmp_path: Path) -> dict[str, Any]:
    shutil.copy(DOMINIO, tmp_path / "dominio.mjs")
    (tmp_path / "prueba.mjs").write_text(SCRIPT, encoding="utf-8")
    assert NODE is not None
    salida = subprocess.run(
        [NODE, str(tmp_path / "prueba.mjs")], capture_output=True, text=True, timeout=30, check=True
    )
    casos: dict[str, Any] = json.loads(salida.stdout)
    return casos


def test_el_total_muestra_el_minimo_y_marca_el_pedido_bajo(tmp_path: Path) -> None:
    casos = _ejecutar(tmp_path)
    assert casos["total_vacio"] == {"texto": "", "bajo": False}
    assert casos["total_bajo"]["bajo"] is True
    assert casos["total_bajo"]["texto"].endswith("El pedido mínimo es de 1.000 unidades en total.")
    assert casos["total_ok"] == {"texto": "Total: 1.000 unidades", "bajo": False}
    assert casos["total_otro_minimo"]["texto"].endswith("es de 2.500 unidades en total.")
    assert casos["total_miles"]["texto"] == "Total: 2.500 unidades"


def test_las_cantidades_invalidas_no_suman(tmp_path: Path) -> None:
    casos = _ejecutar(tmp_path)
    assert casos["unidades"] == 2003  # 2000 + 3; vacío, texto, negativo y 0 no suman
    assert casos["lineas"] == 2


def test_el_celular_es_opcional_y_necesita_8_digitos(tmp_path: Path) -> None:
    casos = _ejecutar(tmp_path)
    assert casos["celular_vacio"] is True
    assert casos["celular_corto"] is False
    assert casos["celular_ok"] is True


def test_el_evento_no_lleva_datos_personales(tmp_path: Path) -> None:
    casos = _ejecutar(tmp_path)
    assert casos["resumen"] == {
        "tipos_de_bolsa": 2,
        "unidades": 2500,
        "content_name": "Cotización web",
    }


def test_el_pedido_solo_alcanza_el_minimo_con_1000_unidades_en_total(tmp_path: Path) -> None:
    casos = _ejecutar(tmp_path)
    assert casos["alcanza_bajo"] is False
    assert casos["alcanza_justo"] is True
    assert casos["alcanza_vacio"] is False
