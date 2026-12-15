# SPDX-License-Identifier: AGPL-3.0-or-later
"""Valor de la conversión del formulario (SPEC 09): funciones puras con Node, y cableado en el HTML.

- valor.js se ejecuta con Node (si está instalado), copiado a una carpeta temporal.
- El cableado (import map, handler del formulario, mpTrack) se verifica en el texto del repo:
  no hay navegador en CI. El smoke con Chrome real queda como prueba manual.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

import pytest

RAIZ_REPO = Path(__file__).resolve().parents[2]
JS = RAIZ_REPO / "public" / "assets" / "js" / "medicion"
INDEX = RAIZ_REPO / "public" / "index.html"
NODE = shutil.which("node") or "node"

RUNNER = r"""
import { readFileSync, writeFileSync } from 'node:fs';
import { datosDePedido, camposDeConversion } from './valor.js';
const casos = JSON.parse(readFileSync(process.argv[2], 'utf8'));
const salida = casos.map(function (entrada) {
  const pedido = datosDePedido(entrada);
  return { pedido: pedido, conversion: camposDeConversion(pedido) };
});
writeFileSync(process.argv[3], JSON.stringify(salida));
"""

BASE = {"tipos_de_bolsa": 2, "unidades": 3000, "content_name": "Cotización web"}


def _correr(tmp_path: Path, casos: list[dict[str, Any]]) -> list[dict[str, Any]]:
    carpeta = Path(tempfile.mkdtemp(dir=tmp_path, prefix="js-"))
    (carpeta / "package.json").write_text('{"type": "module"}', encoding="utf-8")
    shutil.copy(JS / "valor.js", carpeta / "valor.js")
    (carpeta / "runner.mjs").write_text(RUNNER, encoding="utf-8")
    (carpeta / "casos.json").write_text(json.dumps(casos), encoding="utf-8")
    proceso = subprocess.run(
        [NODE, "runner.mjs", "casos.json", "salida.json"],
        cwd=carpeta,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert proceso.returncode == 0, proceso.stderr
    salida: list[dict[str, Any]] = json.loads((carpeta / "salida.json").read_text(encoding="utf-8"))
    return salida


needs_node = pytest.mark.usefixtures("node_disponible")


@needs_node
def test_sin_valor_el_pedido_lleva_id_y_no_value_ni_currency(tmp_path: Path) -> None:
    (salida,) = _correr(tmp_path, [{**BASE, "id_transaccion": 123, "valor_estimado": None}])
    assert salida["pedido"] == {**BASE, "transaction_id": "123"}
    assert "value" not in salida["pedido"] and "currency" not in salida["pedido"]


@needs_node
def test_con_valor_el_pedido_lleva_value_y_currency_ars(tmp_path: Path) -> None:
    (salida,) = _correr(tmp_path, [{**BASE, "id_transaccion": 123, "valor_estimado": 200000}])
    assert salida["pedido"] == {
        **BASE,
        "transaction_id": "123",
        "value": 200000,
        "currency": "ARS",
    }


@needs_node
def test_la_conversion_de_ads_lleva_id_siempre_y_valor_solo_si_existe(tmp_path: Path) -> None:
    sin, con = _correr(
        tmp_path,
        [
            {**BASE, "id_transaccion": 7, "valor_estimado": None},
            {**BASE, "id_transaccion": 8, "valor_estimado": 1200},
        ],
    )
    assert sin["conversion"] == {"transaction_id": "7"}
    assert con["conversion"] == {"transaction_id": "8", "value": 1200, "currency": "ARS"}


@needs_node
def test_sin_id_no_se_inventa_transaction_id(tmp_path: Path) -> None:
    (salida,) = _correr(tmp_path, [{**BASE, "valor_estimado": None}])
    assert "transaction_id" not in salida["pedido"]
    assert salida["conversion"] == {}


@needs_node
def test_valor_cero_cuenta_como_valor(tmp_path: Path) -> None:
    (salida,) = _correr(tmp_path, [{**BASE, "id_transaccion": 1, "valor_estimado": 0}])
    assert salida["conversion"] == {"transaction_id": "1", "value": 0, "currency": "ARS"}


RUNNER_GTM = r"""
import { readFileSync, writeFileSync } from 'node:fs';
import { datosParaGtm } from './valor.js';
const casos = JSON.parse(readFileSync(process.argv[2], 'utf8'));
writeFileSync(process.argv[3], JSON.stringify(casos.map(datosParaGtm)));
"""


@needs_node
def test_datos_para_gtm_solo_pasan_campos_de_la_lista_blanca(tmp_path: Path) -> None:
    carpeta = Path(tempfile.mkdtemp(dir=tmp_path, prefix="js-"))
    (carpeta / "package.json").write_text('{"type": "module"}', encoding="utf-8")
    shutil.copy(JS / "valor.js", carpeta / "valor.js")
    (carpeta / "runner.mjs").write_text(RUNNER_GTM, encoding="utf-8")
    entrada = {
        "transaction_id": "9",
        "value": 500,
        "currency": "ARS",
        "tipos_de_bolsa": 2,
        "unidades": 300,
        "nombre": "Juan Pérez",
        "email": "juan@example.com",
        "telefono": "123",
        "ubicacion": "hero",
        "file_name": None,
    }
    (carpeta / "casos.json").write_text(json.dumps([entrada]), encoding="utf-8")
    proceso = subprocess.run(
        [NODE, "runner.mjs", "casos.json", "salida.json"],
        cwd=carpeta,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert proceso.returncode == 0, proceso.stderr
    (salida,) = json.loads((carpeta / "salida.json").read_text(encoding="utf-8"))
    assert salida == {"transaction_id": "9", "value": 500, "currency": "ARS", "ubicacion": "hero"}


def test_medicion_empuja_el_evento_al_datalayer_solo_con_gtm() -> None:
    js = (JS / "medicion.js").read_text(encoding="utf-8")
    assert "if (cfg.gtm && window.dataLayer) {" in js
    assert "window.dataLayer.push(Object.assign({ event: EVENTOS[nombre].ga }, paraGtm));" in js
    assert "event: EVENTOS[nombre].ga" in js
    assert "datosParaGtm(datos)" in js


def test_import_map_versiona_valor_js() -> None:
    html = INDEX.read_text(encoding="utf-8")
    assert '"/assets/js/medicion/valor.js":"/assets/js/medicion/valor.js?v=__VERSION__"' in html


def test_el_handler_del_formulario_pasa_id_y_valor_del_post() -> None:
    envio = (RAIZ_REPO / "public" / "assets" / "js" / "cotizacion" / "envio.js").read_text(
        encoding="utf-8"
    )
    assert "id_transaccion: data.id_transaccion" in envio
    assert "valor_estimado: data.valor_estimado" in envio


def test_medicion_usa_el_modulo_solo_en_el_pedido() -> None:
    js = (JS / "medicion.js").read_text(encoding="utf-8")
    assert "from './valor.js'" in js
    assert "if (nombre === 'pedido') datos = datosDePedido(datos);" in js
    # Sin envío directo a Ads, medicion.js ya no usa camposDeConversion (GTM recibe datosParaGtm).
    assert "camposDeConversion" not in js
