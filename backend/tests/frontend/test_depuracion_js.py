# SPDX-License-Identifier: AGPL-3.0-or-later
"""Depuración controlada (medicion/depuracion.js): sin datos personales y nada en uso normal.

- depuracion.js se ejecuta con Node (copiado a una carpeta temporal) con datos sintéticos.
- Verificación estática: las llamadas de depuración de index.html y medicion.js usan solo claves
  permitidas.
- ESLint: console suelto prohibido; se corre si node_modules está instalado (como en scripts/ci.sh).
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

import pytest

RAIZ_REPO = Path(__file__).resolve().parents[3]
JS = RAIZ_REPO / "frontend" / "assets" / "js" / "medicion"
INDEX = RAIZ_REPO / "frontend" / "index.html"
ESLINT = RAIZ_REPO / "scripts" / "node" / "node_modules" / ".bin" / "eslint"
ESLINT_CONFIG = RAIZ_REPO / "scripts" / "node" / "eslint.config.mjs"
NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="node no está instalado")

RUNNER = r"""
import { crearDepuracion } from './depuracion.js';
const casos = JSON.parse(process.argv[2]);
const lineas = [];
for (const c of casos) {
  let almacen = null;
  if (c.almacen === 'si') almacen = { getItem: () => '1' };
  if (c.almacen === 'error') almacen = { getItem() { throw new Error('bloqueado'); } };
  const consola = { info: (s) => lineas.push(s) };
  const mp = crearDepuracion({ busqueda: c.busqueda, almacen, consola });
  mp(c.etapa, c.detalle);
}
console.log(JSON.stringify(lineas));
"""


def _lineas(tmp_path: Path, casos: list[dict[str, Any]]) -> list[str]:
    carpeta = Path(tempfile.mkdtemp(dir=tmp_path, prefix="dep-"))
    (carpeta / "package.json").write_text('{"type": "module"}', encoding="utf-8")
    shutil.copy(JS / "depuracion.js", carpeta / "depuracion.js")
    (carpeta / "runner.mjs").write_text(RUNNER, encoding="utf-8")
    assert NODE is not None
    salida = subprocess.run(
        [NODE, "runner.mjs", json.dumps(casos)],
        cwd=carpeta,
        capture_output=True,
        text=True,
        timeout=60,
        check=True,
    )
    resultado: list[str] = json.loads(salida.stdout.strip().splitlines()[-1])
    return resultado


DETALLE_SUCIO = {
    "evento": "pedido",
    "motivo": "sin consentimiento",
    "nombre": "Persona Ficticia",
    "email": "ficticio@example.com",
    "celular": "1100000000",
    "empresa": "Empresa Ficticia SA",
    "campo": "mp-email",
    "unidades": 3000,
    "tiene_precio": True,
}


def test_con_probar_escribe_con_prefijo_y_solo_campos_permitidos(tmp_path: Path) -> None:
    (linea,) = _lineas(
        tmp_path,
        [{"busqueda": "?probar-medicion=1", "etapa": "no_envia", "detalle": DETALLE_SUCIO}],
    )
    assert linea.startswith("[madypack] no_envia ")
    datos = json.loads(linea.split(" ", 2)[2])
    assert datos == {
        "evento": "pedido",
        "motivo": "sin consentimiento",
        "campo": "mp-email",
        "unidades": 3000,
        "tiene_precio": True,
    }
    for dato in ("Persona Ficticia", "ficticio@example.com", "1100000000", "Empresa Ficticia SA"):
        assert dato not in linea


def test_sin_bandera_no_escribe_nada(tmp_path: Path) -> None:
    assert (
        _lineas(
            tmp_path, [{"busqueda": "", "almacen": None, "etapa": "x", "detalle": {"motivo": "y"}}]
        )
        == []
    )
    assert (
        _lineas(tmp_path, [{"busqueda": "?probar-medicion=10", "etapa": "x", "detalle": {}}]) == []
    )


def test_con_mp_debug_en_el_almacenamiento_escribe(tmp_path: Path) -> None:
    assert (
        len(
            _lineas(
                tmp_path,
                [{"busqueda": "", "almacen": "si", "etapa": "x", "detalle": {"motivo": "y"}}],
            )
        )
        == 1
    )


def test_un_almacenamiento_bloqueado_no_rompe_la_pagina(tmp_path: Path) -> None:
    assert (
        _lineas(
            tmp_path,
            [{"busqueda": "", "almacen": "error", "etapa": "x", "detalle": {"motivo": "y"}}],
        )
        == []
    )


def test_un_correo_en_cualquier_texto_se_descarta(tmp_path: Path) -> None:
    (linea,) = _lineas(
        tmp_path,
        [
            {
                "busqueda": "?probar-medicion=1",
                "etapa": "x",
                "detalle": {"motivo": "contacto ficticio@example.com"},
            }
        ],
    )
    assert linea == "[madypack] x {}"


def test_las_listas_y_los_textos_largos_se_acotan(tmp_path: Path) -> None:
    (linea,) = _lineas(
        tmp_path,
        [
            {
                "busqueda": "?probar-medicion=1",
                "etapa": "x",
                "detalle": {"errores": ["campos", "x@y"], "motivo": "a" * 200},
            }
        ],
    )
    datos = json.loads(linea.split(" ", 2)[2])
    assert datos["errores"] == ["campos"]
    assert len(datos["motivo"]) == 80


def test_la_etapa_se_limpia_y_va_en_minusculas(tmp_path: Path) -> None:
    (linea,) = _lineas(
        tmp_path, [{"busqueda": "?probar-medicion=1", "etapa": "No Envía!", "detalle": {}}]
    )
    assert linea == "[madypack] noenva {}"  # "No Envía!" pasa a minúsculas y se limpia


def _claves_de_llamadas(texto: str, nombre_funcion: str) -> list[set[str]]:
    cuerpos = re.findall(nombre_funcion + r"\('\w+',\s*\{([^}]*)\}", texto)
    return [set(re.findall(r"(\w+)\s*:", cuerpo)) for cuerpo in cuerpos]


def _permitidas() -> set[str]:
    texto = (JS / "depuracion.js").read_text(encoding="utf-8")
    bloque = re.search(r"DETALLES_PERMITIDOS = new Set\(\[(.*?)\]\)", texto, re.S)
    assert bloque
    return set(re.findall(r"'(\w+)'", bloque.group(1)))


def test_las_llamadas_de_depuracion_solo_usan_claves_permitidas() -> None:
    permitidas = _permitidas()
    prohibidas_por_nombre = {"nombre", "email", "celular", "empresa", "comentarios", "cuit", "ip"}
    fuentes = {
        "index.html": (INDEX.read_text(encoding="utf-8"), "mpDebug"),
        "medicion.js": ((JS / "medicion.js").read_text(encoding="utf-8"), "depurar"),
    }
    total = 0
    for origen, (texto, funcion) in fuentes.items():
        for claves in _claves_de_llamadas(texto, funcion):
            total += 1
            assert claves <= permitidas, (origen, claves - permitidas)
            assert not (claves & prohibidas_por_nombre), (origen, claves)
    assert total >= 10  # hay llamadas reales en el formulario y en la medición


def test_ningun_console_fuera_del_ayudante() -> None:
    for archivo in [*JS.glob("*.js"), INDEX]:
        if archivo.name == "depuracion.js":
            continue
        assert "console." not in archivo.read_text(encoding="utf-8"), archivo.name


def test_eslint_prohibe_console_fuera_del_ayudante() -> None:
    config = ESLINT_CONFIG.read_text(encoding="utf-8")
    assert '"no-console": "error"' in config
    assert "depuracion.js" in config and '"no-console": "off"' in config


@pytest.mark.skipif(not ESLINT.exists(), reason="eslint no está instalado (npm ci)")
def test_eslint_pasa_sobre_el_js_del_sitio() -> None:
    resultado = subprocess.run(
        [str(ESLINT), "-c", str(ESLINT_CONFIG), "frontend/assets/js"],
        cwd=RAIZ_REPO,
        capture_output=True,
        text=True,
        timeout=300,
    )
    assert resultado.returncode == 0, resultado.stdout[-400:]
