# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/frontend/test_asistente_aviso_js.py
# ruff: noqa: E501 (el JS embebido tiene líneas largas)
"""Aviso de privacidad del panel del chat, probado con Node y un DOM simulado."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

RAIZ_REPO = Path(__file__).resolve().parents[2]
CONTACTO_JS = RAIZ_REPO / "static" / "js" / "asistente" / "contacto.js"
NODE = shutil.which("node")

pytestmark = pytest.mark.skipif(NODE is None, reason="Node no está instalado")

RUNNER = r"""
const { mostrarAviso } = await import(process.argv[1]);
const cfg = JSON.parse(process.argv[2]);
globalThis.fetch = async () => ({ json: async () => cfg });
const nodo = () => ({ children: [], atributos: {}, appendChild(c) { this.children.push(c); },
  setAttribute(k, v) { this.atributos[k] = v; } });
const puestos = [];
const panel = { insertBefore: (nuevo, antes) => puestos.push([nuevo, antes.nombre]) };
const campo = nodo();
await mostrarAviso({ createElement: nodo }, panel, { nombre: 'mensajes' }, campo);
console.log(JSON.stringify(puestos.map(([a, antes]) => ({ texto: a.textContent, antes,
  enlace: [a.children[0].textContent, a.children[0].href], describe: campo.atributos['aria-describedby'] === a.id }))));
"""


def _avisos(cfg: dict[str, Any]) -> list[dict[str, Any]]:
    salida = subprocess.run(
        [str(NODE), "--input-type=module", "-e", RUNNER, str(CONTACTO_JS), json.dumps(cfg)],
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
    )
    return list(json.loads(salida.stdout))


def test_con_texto_del_servidor_va_antes_de_los_mensajes_y_describe_el_campo() -> None:
    assert _avisos({"aviso_chat": "Aviso."}) == [
        {
            "texto": "Aviso. ",
            "antes": "mensajes",
            "enlace": ["Política de privacidad", "politica-de-privacidad.html"],
            "describe": True,
        }
    ]


def test_sin_texto_no_se_muestra_nada() -> None:
    assert _avisos({"chatwoot_activo": True}) == []
