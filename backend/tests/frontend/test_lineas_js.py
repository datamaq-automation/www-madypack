# SPDX-License-Identifier: AGPL-3.0-or-later
"""Líneas del pedido (assets/js/cotizacion/lineas.js) con un DOM simulado mínimo, ejecutadas con Node.

El módulo y dominio.js se copian a una carpeta temporal, con un package.json de tipo module, y se
importan desde Node. El DOM es un simulador chico: solo cubre los selectores que usa el adaptador.
Sin Node, la prueba se omite (en CI falla): no se agrega ninguna dependencia al repo.
"""
# El JS del DOM simulado va embebido como texto: sus líneas pueden superar 100 caracteres.
# ruff: noqa: E501

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

RAIZ_REPO = Path(__file__).resolve().parents[3]
COTIZACION = RAIZ_REPO / "frontend" / "assets" / "js" / "cotizacion"

NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="node no está instalado")

DOM_SIMULADO = """
const foco = [];
function coincide(n, sel) {
  const m = sel.match(/^(\\w*)((?:\\.[\\w-]+)*)(?:\\[(\\w+)(\\$?)="([^"]*)"\\])?$/);
  if (!m) throw new Error('selector no soportado: ' + sel);
  const [, tag, clases, attr, op, valor] = m;
  if (tag && n.tag !== tag) return false;
  for (const c of clases.split('.').filter(Boolean)) if (!n.classes.has(c)) return false;
  if (attr) {
    const v = String(n[attr] ?? '');
    if (op === '$' ? !v.endsWith(valor) : v !== valor) return false;
  }
  return true;
}
function descendientes(n) {
  return n.children.flatMap((h) => [h, ...descendientes(h)]);
}
function nodo(tag, o = {}) {
  const n = {
    tag, classes: new Set(o.cls ? o.cls.split(' ') : []), name: o.name ?? '', type: o.type ?? '',
    id: '', htmlFor: '', value: '', hidden: false, textContent: o.texto ?? '',
    children: [], parent: null, attrs: {},
    appendChild(c) { c.parent = this; this.children.push(c); return c; },
    remove() {
      if (this.parent) this.parent.children = this.parent.children.filter((x) => x !== this);
      this.parent = null;
    },
    setAttribute(k, v) { this.attrs[k] = String(v); },
    focus() { foco.push(this); },
    querySelector(sel) { return descendientes(this).find((x) => coincide(x, sel)) ?? null; },
    querySelectorAll(sel) { return descendientes(this).filter((x) => coincide(x, sel)); },
    get previousElementSibling() {
      const h = this.parent ? this.parent.children : [];
      const i = h.indexOf(this);
      return i > 0 ? h[i - 1] : null;
    },
    cloneNode() {
      const c = nodo(this.tag, { cls: [...this.classes].join(' '), name: this.name, type: this.type, texto: this.textContent });
      c.hidden = this.hidden;
      this.children.forEach((h) => c.appendChild(h.cloneNode()));
      return c;
    },
  };
  (o.hijos ?? []).forEach((h) => n.appendChild(h));
  return n;
}
const campo = (f) => nodo('div', { cls: 'mp-field', hijos: [nodo('label'), nodo('select', { name: `bolsas[0][${f}]` })] });
function linea() {
  const cant = nodo('div', { cls: 'mp-field', hijos: [nodo('label'), nodo('input', { type: 'number', name: 'bolsas[0][cantidad]' })] });
  const rm = nodo('button', { cls: 'mp-line__remove', hijos: [nodo('span', { cls: 'mp-sr-only' })] });
  rm.hidden = true;
  return nodo('fieldset', { cls: 'mp-line', hijos: [
    nodo('legend', { cls: 'mp-line__title', texto: 'Bolsa 1' }),
    campo('papel'), campo('manija'), campo('medida'), campo('logo'), cant,
    nodo('span', { cls: 'mp-field__error' }), rm,
  ] });
}
const lista = nodo('div', { cls: 'mp-order-list' });
lista.appendChild(linea());
const botonAgregar = nodo('button');
let alRenumerar = 0;
const L = crearLineas({ lista, botonAgregar, molde: lista.querySelector('.mp-line'), alRenumerar: () => { alRenumerar++; } });
const todas = () => L.todas();
const indiceDe = (x) => (x ? todas().indexOf(x) : -2);
"""

SCRIPT_BASE = (
    """
import { crearLineas } from './lineas.js';
import { MAX_LINEAS } from './dominio.js';
"""
    + DOM_SIMULADO
)


def _correr_node(tmp_path: Path, cuerpo: str) -> dict[str, Any]:
    for nombre in ("dominio.js", "lineas.js"):
        shutil.copy(COTIZACION / nombre, tmp_path / nombre)
    (tmp_path / "package.json").write_text('{"type": "module"}', encoding="utf-8")
    prueba = tmp_path / "prueba.js"
    prueba.write_text(
        SCRIPT_BASE + cuerpo + "\nconsole.log(JSON.stringify(resultado));\n",
        encoding="utf-8",
    )
    assert NODE is not None
    salida = subprocess.run(
        [NODE, str(prueba)], capture_output=True, text=True, timeout=30, check=False
    )
    assert salida.returncode == 0, salida.stderr
    resultado: dict[str, Any] = json.loads(salida.stdout)
    return resultado


def test_arranca_con_una_linea_renumerada_y_sin_quitar(
    tmp_path: Path, node_disponible: None
) -> None:
    r = _correr_node(
        tmp_path,
        """
        const l = todas()[0];
        var resultado = {
          cantidad: todas().length,
          titulo: l.querySelector('.mp-line__title').textContent,
          name_papel: L.campo(l, 'papel').name,
          quitar_oculto: l.querySelector('.mp-line__remove').hidden,
          boton_visible: botonAgregar.hidden,
        };
        """,
    )
    assert r["cantidad"] == 1
    assert r["titulo"] == "Bolsa 1"
    assert r["name_papel"] == "bolsas[0][papel]"
    assert r["quitar_oculto"] is True, "con una sola línea no se muestra 'Quitar'"
    assert r["boton_visible"] is False


def test_agregar_clona_el_molde_renumera_y_avisa(tmp_path: Path, node_disponible: None) -> None:
    r = _correr_node(
        tmp_path,
        """
        const nueva = L.agregar();
        var resultado = {
          devuelve_linea: nueva !== null,
          cantidad: todas().length,
          titulos: todas().map((x) => x.querySelector('.mp-line__title').textContent),
          names: todas().map((x) => L.campo(x, 'medida').name),
          ids: todas().map((x) => L.cantidad(x).id),
          quitar_visible: todas().map((x) => !x.querySelector('.mp-line__remove').hidden),
          alRenumerar,
          nueva_vacia: L.vacia(nueva),
          valor_limpio: L.cantidad(nueva).value,
        };
        """,
    )
    assert r["devuelve_linea"] is True
    assert r["cantidad"] == 2
    assert r["titulos"] == ["Bolsa 1", "Bolsa 2"]
    assert r["names"] == ["bolsas[0][medida]", "bolsas[1][medida]"]
    assert r["ids"] == ["mp-l0-cantidad", "mp-l1-cantidad"]
    assert r["quitar_visible"] == [True, True]
    assert r["alRenumerar"] >= 1
    assert r["nueva_vacia"] is True
    assert r["valor_limpio"] == ""


def test_el_maximo_de_lineas_viene_de_dominio_y_oculta_el_boton(
    tmp_path: Path, node_disponible: None
) -> None:
    r = _correr_node(
        tmp_path,
        """
        let agregadas = 0;
        while (L.agregar() !== null) agregadas++;
        var resultado = {
          maximo: MAX_LINEAS,
          total: todas().length,
          agregadas,
          boton_oculto: botonAgregar.hidden,
          fuera_de_maximo: L.agregar(),
        };
        """,
    )
    assert r["maximo"] == 10
    assert r["total"] == 10
    assert r["agregadas"] == 9
    assert r["boton_oculto"] is True
    assert r["fuera_de_maximo"] is None


def test_quitar_devuelve_la_linea_que_queda_en_su_lugar(
    tmp_path: Path, node_disponible: None
) -> None:
    r = _correr_node(
        tmp_path,
        """
        L.agregar(); L.agregar();              // tres líneas
        const segunda = todas()[1];
        const foco1 = indiceDe(L.quitar(segunda));   // se quita la del medio: foco en la que pasa a ser la 2
        const ultima = todas()[todas().length - 1];
        const foco2 = indiceDe(L.quitar(ultima));    // se quita la última: foco en la nueva última
        var resultado = {
          foco1, foco2,
          cantidad: todas().length,
          titulos: todas().map((x) => x.querySelector('.mp-line__title').textContent),
          quitar_oculto_solo_si_una: todas().map((x) => x.querySelector('.mp-line__remove').hidden),
          alRenumerar,
        };
        """,
    )
    assert r["foco1"] == 1
    assert r["foco2"] == 0
    assert r["cantidad"] == 1
    assert r["titulos"] == ["Bolsa 1"]
    assert r["quitar_oculto_solo_si_una"] == [True]


def test_descartar_vacias_deja_las_llenas_y_al_menos_una(
    tmp_path: Path, node_disponible: None
) -> None:
    r = _correr_node(
        tmp_path,
        """
        L.agregar(); L.agregar();
        L.campo(todas()[1], 'papel').value = 'Kraft blanco';   // la del medio tiene datos
        L.descartarVacias();
        const quedo_llena = todas().length === 1 && L.campo(todas()[0], 'papel').value === 'Kraft blanco';
        const uno = { cantidad: todas().length };
        L.descartarVacias();                                    // una sola línea: no se descarta
        var resultado = { quedo_llena, tras_una: uno.cantidad, tras_otra: todas().length,
          titulo: todas()[0].querySelector('.mp-line__title').textContent };
        """,
    )
    assert r["quedo_llena"] is True
    assert r["tras_una"] == 1
    assert r["tras_otra"] == 1
    assert r["titulo"] == "Bolsa 1"


def test_dejar_una_quita_todas_menos_la_primera(tmp_path: Path, node_disponible: None) -> None:
    r = _correr_node(
        tmp_path,
        """
        L.agregar(); L.agregar();
        L.campo(todas()[0], 'papel').value = 'Kraft marrón';
        L.dejarUna();
        var resultado = {
          cantidad: todas().length,
          papel: L.campo(todas()[0], 'papel').value,
          name: L.campo(todas()[0], 'papel').name,
        };
        """,
    )
    assert r == {"cantidad": 1, "papel": "Kraft marrón", "name": "bolsas[0][papel]"}
