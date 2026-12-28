# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/frontend/test_cta_visibilidad_dom.py
"""Verifica en JS/DOM el frontend para ES_WHATSAPP=true y ES_WHATSAPP=false (#120)."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

from tests.frontend.test_cta_modos import _resolver

RAIZ_REPO = Path(__file__).resolve().parents[2]
ASISTENTE_JS = RAIZ_REPO / "static" / "js" / "asistente" / "asistente.js"
CONFIG_JS = RAIZ_REPO / "static" / "js" / "formulario-config.js"
NODE = shutil.which("node")

pytestmark = pytest.mark.skipif(NODE is None, reason="Node no está instalado")

RUNNER_JS = r"""
import fs from 'node:fs';
import vm from 'node:vm';
import { montar } from './asistente.js';

const [, , configPath, ctaFiltroLiteral, tieneAsistenteArg, habilitadoArg] = process.argv;
const fuenteConfig = fs
  .readFileSync(configPath, 'utf8')
  .replace("'__CTA_FILTRO__'", ctaFiltroLiteral);

const attrsHtml = {};
const ctxConfig = {
  document: { documentElement: { setAttribute: (k, v) => { attrsHtml[k] = v; } } },
};
ctxConfig.window = ctxConfig;
vm.createContext(ctxConfig);
vm.runInContext(fuenteConfig, ctxConfig);

const tieneAsistente = tieneAsistenteArg === 'true';
let salidaWidget = { montado: false };

if (!tieneAsistente) {
  const docVacio = { getElementById: () => null, querySelectorAll: () => [] };
  montar(docVacio, async () => ({ ok: true, json: async () => ({}) }));
  salidaWidget = { montado: false };
} else {
  const nodo = () => {
    const evs = {};
    return {
      hidden: true,
      className: '',
      textContent: '',
      innerHTML: '',
      value: '',
      children: [],
      dataset: {},
      setAttribute() {},
      focus() {},
      addEventListener(ev, fn) { (evs[ev] ||= []).push(fn); },
      click() { (evs.click || []).forEach((fn) => fn({ preventDefault() {} })); },
      appendChild(c) { this.children.push(c); },
      replaceChildren() { this.children = []; },
      querySelector() { return null; },
    };
  };
  const raiz = {
    dataset: { habilitado: habilitadoArg },
    querySelector: (sel) => ({
      '.mp-asistente__panel': panel,
      '.mp-asistente__mensajes': mensajes,
      '.mp-asistente__opciones': opciones,
      form,
      '.mp-asistente__verificacion': verificacion,
    })[sel] || null,
  };
  const abrir = nodo();
  const panel = nodo();
  const mensajes = nodo();
  const opciones = nodo();
  const form = nodo();
  form.querySelector = () => nodo();
  const verificacion = nodo();
  const enlaceHero = {
    prevented: false,
    addEventListener(ev, fn) { this._click = fn; },
    click() { this._click({ preventDefault: () => { this.prevented = true; } }); },
  };
  const enlaceContacto = {
    prevented: false,
    addEventListener(ev, fn) { this._click = fn; },
    click() { this._click({ preventDefault: () => { this.prevented = true; } }); },
  };
  const doc = {
    getElementById: (id) => ({ 'mp-asistente': raiz, 'mp-asistente-abrir': abrir })[id] || null,
    createElement: () => nodo(),
    querySelectorAll: (sel) => {
      if (sel === '[data-abre-asistente]') return [enlaceHero];
      if (sel === '.js-whatsapp') return [enlaceContacto];
      return [];
    },
  };
  const conversacionStub = {
    iniciar: async () => ({ texto: 'Hola', opciones: [] }),
  };
  montar(doc, conversacionStub);
  const botonVisibleInicial = !abrir.hidden;
  if (enlaceHero._click) {
    enlaceHero.click();
  }
  if (enlaceContacto._click) {
    enlaceContacto.click();
  }
  salidaWidget = {
    montado: true,
    botonVisibleInicial,
    panelAbiertoAlClickHero: !panel.hidden,
    heroPreventDefault: enlaceHero.prevented,
    contactoPreventDefault: enlaceContacto.prevented,
  };
}

process.stdout.write(JSON.stringify({
  mpCtaFiltro: ctxConfig.MP_CTA_FILTRO,
  dataCtaFiltro: attrsHtml['data-cta-filtro'],
  widget: salidaWidget,
}));
"""


def _ejecutar_dom(
    tmp_path: Path, cta_filtro: str, *, tiene_asistente: bool, habilitado: str
) -> dict[str, Any]:
    shutil.copytree(RAIZ_REPO / "static" / "js", tmp_path / "js", dirs_exist_ok=True)
    runner = tmp_path / "js" / "asistente" / "runner.mjs"
    runner.write_text(RUNNER_JS, encoding="utf-8")
    proc = subprocess.run(
        [
            NODE or "node",
            str(runner),
            str(CONFIG_JS),
            cta_filtro,
            "true" if tiene_asistente else "false",
            habilitado,
        ],
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
    )
    resultado: dict[str, Any] = json.loads(proc.stdout)
    return resultado


def test_es_whatsapp_true_oculta_escribinos_y_widget_en_html_y_dom(tmp_path: Path) -> None:
    html = _resolver("original", tmp_path)
    assert 'id="escribinos"' not in html
    assert 'id="mp-asistente"' not in html
    dom = _ejecutar_dom(tmp_path, "'false'", tiene_asistente=False, habilitado="false")
    assert dom["mpCtaFiltro"] is False
    assert dom["dataCtaFiltro"] == "false"
    assert dom["widget"] == {"montado": False}


def test_es_whatsapp_false_oculta_wa_float_y_muestra_widget_en_html_y_dom(tmp_path: Path) -> None:
    html = _resolver("filtro", tmp_path)
    assert "mp-wa-float" not in html
    assert 'id="mp-asistente"' in html
    dom_apagado = _ejecutar_dom(tmp_path, "'true'", tiene_asistente=True, habilitado="false")
    assert dom_apagado["mpCtaFiltro"] is True
    assert dom_apagado["dataCtaFiltro"] == "true"
    assert dom_apagado["widget"]["botonVisibleInicial"] is False

    dom_activo = _ejecutar_dom(tmp_path, "'true'", tiene_asistente=True, habilitado="true")
    assert dom_activo["mpCtaFiltro"] is True
    assert dom_activo["widget"] == {
        "montado": True,
        "botonVisibleInicial": True,
        "panelAbiertoAlClickHero": True,
        "heroPreventDefault": True,
        "contactoPreventDefault": True,
    }
