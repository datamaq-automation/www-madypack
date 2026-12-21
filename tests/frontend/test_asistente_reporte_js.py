# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/frontend/test_asistente_reporte_js.py
"""Reportador de errores del widget (T8d): límite por tipo y sesión, solo campos permitidos.

reporte.js corre con Node, como los demás tests de frontend. Los puntos de enganche del widget
(envío fallido, WebSocket caído) se verifican en el texto de asistente.js y transporte.js.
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
JS = RAIZ_REPO / "static" / "js" / "asistente"
NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="node no está instalado")

RUNNER = r"""
import { crearReportador, versionDelScript, TIPOS_ERROR } from './reporte.js';
const caso = JSON.parse(process.argv[2]);
const enviados = [];
let t = 0;
const reportar = crearReportador({
  enviar: (c) => enviados.push(c), version: 'v1', ahora: () => t, ventana: 60000, maximo: 3,
});
const resultados = caso.pasos.map(([tipo, en]) => {
  t = en;
  return reportar(tipo);
});
const version = versionDelScript('https://x.test/a.js?v=abc');
console.log(JSON.stringify({ resultados, enviados, tipos: TIPOS_ERROR, version }));
"""


def _correr(tmp_path: Path, pasos: list[list[Any]]) -> dict[str, Any]:
    carpeta = Path(tempfile.mkdtemp(dir=tmp_path, prefix="reporte-"))
    shutil.copy(JS / "reporte.js", carpeta / "reporte.js")
    (carpeta / "package.json").write_text('{"type": "module"}', encoding="utf-8")
    (carpeta / "runner.mjs").write_text(RUNNER, encoding="utf-8")
    assert NODE is not None
    salida = subprocess.run(
        [NODE, "runner.mjs", json.dumps({"pasos": pasos})],
        cwd=carpeta,
        capture_output=True,
        text=True,
        timeout=60,
        check=True,
    )
    resultado: dict[str, Any] = json.loads(salida.stdout.strip().splitlines()[-1])
    return resultado


def test_un_mismo_tipo_no_se_repite_dentro_del_minuto(tmp_path: Path) -> None:
    r = _correr(
        tmp_path, [["envio_fallido", 0], ["envio_fallido", 30000], ["envio_fallido", 60000]]
    )
    assert r["resultados"] == [True, False, True]
    assert len(r["enviados"]) == 2


def test_hay_un_maximo_por_sesion(tmp_path: Path) -> None:
    pasos = [
        ["envio_fallido", 0],
        ["websocket_caido", 0],
        ["respuesta_inesperada", 0],
        ["envio_fallido", 0],
    ]
    r = _correr(tmp_path, pasos)
    assert r["resultados"] == [True, True, True, False]  # maximo=3 en el runner


def test_tipo_desconocido_no_se_envia(tmp_path: Path) -> None:
    r = _correr(tmp_path, [["texto_del_chat", 0]])
    assert r["resultados"] == [False]
    assert r["enviados"] == []


def test_el_payload_solo_tiene_tipo_version_y_marca_de_tiempo(tmp_path: Path) -> None:
    r = _correr(tmp_path, [["websocket_caido", 5000]])
    assert r["enviados"] == [{"tipo": "websocket_caido", "version": "v1", "ts": 5000}]
    assert set(r["tipos"]) == {"envio_fallido", "websocket_caido", "respuesta_inesperada"}
    assert r["version"] == "abc"


def test_los_puntos_de_enganche_estan_en_el_widget() -> None:
    asistente = (JS / "asistente.js").read_text(encoding="utf-8")
    transporte = (JS / "transporte.js").read_text(encoding="utf-8")
    assert "reportar('envio_fallido')" in asistente
    assert "alError: reportar" in asistente
    assert "alError('websocket_caido')" in transporte
    assert "alError('respuesta_inesperada')" in transporte
