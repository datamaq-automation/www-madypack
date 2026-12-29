# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/frontend/test_verificacion_js.py
"""Turnstile no debe impedir el envío cuando falla (#fallo-turnstile).

Se ejecuta el módulo real static/js/cotizacion/verificacion.js con Node, con un `document` y un
`window` falsos: se simulan el script bloqueado, el error del widget, el widget sin resolver,
el token presente y el caso «todavía está cargando».
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

import pytest

RAIZ_REPO = Path(__file__).resolve().parents[2]
VERIFICACION = RAIZ_REPO / "static" / "js" / "cotizacion" / "verificacion.js"
ARRANQUE = RAIZ_REPO / "static" / "js" / "cotizacion" / "arranque.js"

RUNNER = r"""
const ruta = process.argv[1];
const escenario = process.argv[2];
const { iniciarVerificacion } = await import(ruta);
const caja = { hidden: true };
const script = {};
const doc = {
  documentElement: { getAttribute: () => null },
  head: { appendChild: (s) => { script.insertado = true; } },
  createElement: () => script,
  getElementById: () => caja,
};
const timers = [];
let token = '';
let opcionesRender = null;
let renderizado = false;
const win = {
  MP_FORMULARIO: { turnstileSitekey: '1x00000000000000000000AA' },
  setTimeout: (fn) => { timers.push(fn); return timers.length; },
  clearTimeout: () => {},
  turnstile: {
    render: (c, opciones) => {
      if (escenario === 'render_falla') throw new Error('x');
      opcionesRender = opciones;
      renderizado = true;
      return 'w1';
    },
    getResponse: () => token,
    reset: () => {},
  },
};
const v = iniciarVerificacion({ doc, win });
if (escenario === 'script_bloqueado') script.onerror();
const conWidget = ['widget_sin_resolver', 'token', 'error_widget', 'render_falla'];
if (conWidget.includes(escenario)) win.mpTurnstileListo();
if (escenario === 'token') token = 'tok-123';
if (escenario === 'error_widget' && opcionesRender) opcionesRender['error-callback']();
if (escenario === 'timeout') timers.forEach((f) => f());
process.stdout.write(JSON.stringify({ estado: v.estado(), resuelto: v.lista(), renderizado }));
"""

NODE = "node"


def _estado(escenario: str) -> dict[str, Any]:
    salida = subprocess.run(
        [NODE, "--input-type=module", "-e", RUNNER, VERIFICACION.as_uri(), escenario],
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
    )
    resultado: dict[str, Any] = json.loads(salida.stdout)
    return resultado


@pytest.fixture(autouse=True)
def _node(node_disponible: None) -> None:
    """Sin Node, la prueba se saltea fuera de CI (ver conftest)."""


@pytest.mark.parametrize(
    ("escenario", "estado", "resuelto"),
    [
        ("cargando", "cargando", False),
        ("script_bloqueado", "fallo", False),
        ("render_falla", "fallo", False),
        ("error_widget", "fallo", False),
        ("timeout", "fallo", False),
        ("widget_sin_resolver", "pendiente", False),
        ("token", "resuelto", True),
    ],
)
def test_estado_de_la_verificacion_por_escenario(
    escenario: str, estado: str, resuelto: bool
) -> None:
    resultado = _estado(escenario)
    assert resultado["estado"] == estado
    assert resultado["resuelto"] is resuelto


def test_el_envio_solo_se_frena_si_la_verificacion_esta_cargando_o_pendiente() -> None:
    codigo = ARRANQUE.read_text(encoding="utf-8")
    bloque = codigo[codigo.index("const estadoVerificacion") : codigo.index("enviarCotizacion({")]
    assert "estadoVerificacion === 'cargando'" in bloque
    assert "estadoVerificacion === 'pendiente'" in bloque
    rama_fallo = bloque[bloque.index("estadoVerificacion === 'fallo'") :]
    assert "return" not in rama_fallo, "si falla, no debe frenarse: decide el servidor"


RUNNER_CARGA = r"""
const { iniciarVerificacion } = await import(process.argv[1]);
const conObservador = process.argv[2] === 'si';
const pasos = process.argv.slice(3);
const scripts = [];
const timers = [];
const oyentes = {};
let observador = null;
const doc = {
  documentElement: { getAttribute: () => null },
  head: { appendChild: (s) => { scripts.push(s); } },
  createElement: () => ({}),
  getElementById: () => ({ hidden: true }),
};
const win = {
  MP_FORMULARIO: { turnstileSitekey: '1x00000000000000000000AA' },
  setTimeout: (fn, ms) => { timers.push([fn, ms]); },
};
if (conObservador) {
  win.IntersectionObserver = class {
    constructor(avisar) { observador = this; this.avisar = avisar; }
    observe(elemento) { this.elemento = elemento; }
    disconnect() { this.cerrado = true; }
  };
}
const form = { addEventListener: (tipo, fn) => { oyentes[tipo] = fn; } };
const v = iniciarVerificacion({ doc, win, form });
const acciones = {
  lejos: () => observador.avisar([{ isIntersecting: false }]),
  cerca: () => observador.avisar([{ isIntersecting: true }]),
  foco: () => oyentes.focusin(),
  enviar: () => v.estado(),
  chat: () => win.mpPedirTurnstile(),
};
const alAbrir = [scripts.length, timers.length];
pasos.forEach((p) => acciones[p]());
process.stdout.write(JSON.stringify({
  alAbrir, scripts: scripts.length, plazos: timers.map((t) => t[1]), estado: v.estado(),
  mira: observador !== null && observador.elemento === form,
}));
"""


def _carga(observador: str, *pasos: str) -> dict[str, Any]:
    salida = subprocess.run(
        [
            NODE,
            "--input-type=module",
            "-e",
            RUNNER_CARGA,
            VERIFICACION.as_uri(),
            observador,
            *pasos,
        ],
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
    )
    resultado: dict[str, Any] = json.loads(salida.stdout)
    return resultado


@pytest.mark.parametrize(
    "pasos",
    [("cerca",), ("foco",), ("enviar",), ("chat",), ("lejos", "cerca", "foco", "chat", "enviar")],
)
def test_turnstile_se_pide_una_sola_vez_y_recien_al_acercarse(pasos: tuple[str, ...]) -> None:
    """Pesa 1,5 MB: al abrir la portada no se baja, y el plazo corre desde el pedido (#138)."""
    resultado = _carga("si", *pasos)
    assert resultado["alAbrir"] == [0, 0]
    assert resultado["mira"] is True
    assert resultado["scripts"] == 1
    assert resultado["plazos"] == [8000]
    assert resultado["estado"] == "cargando"


def test_sin_observador_turnstile_se_pide_al_abrir_como_antes() -> None:
    assert _carga("no")["alAbrir"] == [1, 1]
