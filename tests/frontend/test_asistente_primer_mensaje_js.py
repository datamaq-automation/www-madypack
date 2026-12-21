# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/frontend/test_asistente_primer_mensaje_js.py
"""El primer mensaje espera a que la sesión esté creada (staging, 18:17).

Con latencia alta en /conversaciones, un mensaje enviado antes de que vuelva la sesión no debe
mostrar error: espera y se manda con el id ya creado. Si la creación falla de verdad, sí hay error.
"""

# El JS de prueba va embebido como texto: sus líneas pueden superar 100 caracteres.
# ruff: noqa: E501

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

RAIZ_REPO = Path(__file__).resolve().parents[2]
NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="Node no está instalado")

RUNNER = r"""
import { crearConversacion } from './static/js/asistente/cliente.js';

const pausa = (ms) => new Promise((r) => setTimeout(r, ms));

function fabrica({ demoraInicio, iniciarOk }) {
  const llamadas = [];
  const pedir = async (url, cuerpo) => {
    llamadas.push({ url, cuerpo: typeof cuerpo === 'string' ? cuerpo : JSON.stringify(cuerpo) });
    if (url === '/api/asistente/conversaciones') {
      await pausa(demoraInicio);
      if (!iniciarOk) return { ok: false };
      return { ok: true, id: 's1', estado: 'saludo', respuesta: { texto: 'Hola', opciones: [] } };
    }
    return { ok: true, id: 's1', estado: 'pedido', respuesta: { texto: 'Respuesta', opciones: [] } };
  };
  return { pedir, llamadas };
}

async function caso({ demoraInicio, iniciarOk }) {
  const { pedir, llamadas } = fabrica({ demoraInicio, iniciarOk });
  const c = crearConversacion(pedir);
  // Igual que en la página: se abre el chat (iniciar) y el visitante escribe antes de que vuelva.
  const inicio = c.iniciar('tok');
  const respuesta = await c.decir('hacen envios?');
  await inicio;
  return { error: respuesta.error, texto: respuesta.texto, llamadas };
}

const lento = await caso({ demoraInicio: 800, iniciarOk: true });
const fallo = await caso({ demoraInicio: 300, iniciarOk: false });
console.log(JSON.stringify({ lento, fallo }));
"""


def _ejecutar() -> dict[str, Any]:
    assert NODE is not None
    proc = subprocess.run(
        [NODE, "--input-type=module", "-e", RUNNER],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
        cwd=RAIZ_REPO,
    )
    assert proc.returncode == 0, proc.stderr
    resultado: dict[str, Any] = json.loads(proc.stdout)
    return resultado


def test_mensaje_con_latencia_alta_en_conversaciones_espera_y_no_da_error() -> None:
    lento = _ejecutar()["lento"]
    assert lento["error"] is False
    assert lento["texto"] == "Respuesta"
    urls = [llamada["url"] for llamada in lento["llamadas"]]
    # La sesión se crea primero y el mensaje sale con el id ya creado.
    assert urls == [
        "/api/asistente/conversaciones",
        "/api/asistente/conversaciones/s1/mensajes",
    ]


def test_si_la_creacion_falla_el_mensaje_da_error_y_no_se_manda() -> None:
    fallo = _ejecutar()["fallo"]
    assert fallo["error"] is True
    assert [llamada["url"] for llamada in fallo["llamadas"]] == ["/api/asistente/conversaciones"]
