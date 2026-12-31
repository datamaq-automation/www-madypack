# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/frontend/test_asistente_js.py
"""Widget del asistente (frontend/assets/js/asistente/asistente.js), ejecutado con Node.

Lógica pura con un `pedir` falso y el adaptador con un DOM falso mínimo. Sin Node, la prueba se
omite (en CI falla): no se agrega ninguna dependencia al repo.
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
MODULO = RAIZ_REPO / "static" / "js" / "asistente" / "asistente.js"
NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="node no está instalado")

PRUEBA = """
import { crearConversacion, montar } from './asistente.js';
const pedidos = [];
const medidas = [];
globalThis.mpTrack = (nombre, datos) => medidas.push([nombre, datos]);
const respuestas = [
  { ok: true, id: 'a/b', estado: 'saludo', respuesta: { clave: 'bienvenida', opciones: [], dato: null, texto: '' } },
  { ok: true, id: 'a/b', estado: 'pedido', respuesta: { clave: 'preguntar_papel', opciones: ['Kraft marrón', 'Kraft blanco'], dato: null, texto: '¿Qué papel?' } },
  { ok: false },
];
const pedir = async (url, cuerpo) => { pedidos.push([url, cuerpo]); return respuestas.shift(); };
const c = crearConversacion(pedir);
const sinIniciar = await c.decir('hola');
const inicio = await c.iniciar('tok');
const papel = await c.decir('  2000 bolsas  ' + 'x'.repeat(600));
const error = await c.decir('otra');
const vacio = await c.decir('   ');

function nodo(tag) {
  return { tag, hijos: [], hidden: false, dataset: {}, atributos: {}, oyentes: {}, textContent: '', className: '', value: '',
    appendChild(h) { this.hijos.push(h); }, replaceChildren() { this.hijos = []; },
    setAttribute(k, v) { this.atributos[k] = v; }, addEventListener(e, f) { this.oyentes[e] = f; }, focus() {} };
}
function documento(habilitado) {
  const partes = { raiz: nodo('section'), abrir: nodo('button'), panel: nodo('div'), mensajes: nodo('div'),
    opciones: nodo('div'), form: nodo('form'), input: nodo('input'), verificacion: nodo('div') };
  partes.raiz.dataset.habilitado = habilitado;
  partes.abrir.hidden = true;
  partes.panel.hidden = true;
  partes.raiz.querySelector = (s) => ({ '.mp-asistente__panel': partes.panel, '.mp-asistente__mensajes': partes.mensajes,
    '.mp-asistente__opciones': partes.opciones, form: partes.form, '.mp-asistente__verificacion': partes.verificacion })[s];
  partes.form.querySelector = () => partes.input;
  const enlaces = [nodo('a')];
  const wa = nodo('a');
  wa.classList = { contains: (c) => c === 'mp-wa-float' };
  wa.closest = () => null;
  partes.wa = wa;
  const doc = { getElementById: (id) => ({ 'mp-asistente': partes.raiz, 'mp-asistente-abrir': partes.abrir })[id], createElement: nodo,
    querySelectorAll: (s) => (s === '[data-abre-asistente]' ? enlaces : s === '.js-whatsapp' ? [wa] : []) };
  partes.enlace = enlaces[0];
  partes.abrir.click = () => partes.abrir.oyentes.click();
  return { doc, partes };
}
const apagado = documento('false');
const montadoApagado = montar(apagado.doc, crearConversacion(pedir));

respuestas.push(
  { ok: true, id: 'x', estado: 'saludo', respuesta: { clave: 'bienvenida', opciones: [], dato: null, texto: '' } },
  { ok: true, id: 'x', estado: 'pedido', respuesta: { clave: 'preguntar_logo', opciones: ['Sin logo'], dato: null, texto: '<b>¿Logo?</b>' } },
);
const prendido = documento('true');
montar(prendido.doc, crearConversacion(pedir));
const abrirVisible = !prendido.partes.abrir.hidden;
await prendido.partes.abrir.oyentes.click();
await new Promise((r) => setTimeout(r, 0));
const burbujasTrasBienvenida = prendido.partes.mensajes.hijos.length;
prendido.partes.input.value = 'mil bolsas';
prendido.partes.form.oyentes.submit({ preventDefault() {} });
await new Promise((r) => setTimeout(r, 0));
respuestas.push({ ok: true, id: 'y', estado: 'saludo', respuesta: { clave: 'bienvenida', opciones: [], dato: null, texto: '' } });
const conEnlace = documento('true');
montar(conEnlace.doc, crearConversacion(pedir));
let enlacePrevino = false;
conEnlace.partes.enlace.oyentes.click({ preventDefault() { enlacePrevino = true; } });
await new Promise((r) => setTimeout(r, 0));
const sinAsistente = documento('false');
montar(sinAsistente.doc, crearConversacion(pedir));
const enlaceSinAsistente = Object.keys(sinAsistente.partes.enlace.oyentes).length;
// Cierre de la cotización: el backend llega a «cierre» y sigue devolviéndolo en cada mensaje.
medidas.length = 0;
const cierre = documento('true');
montar(cierre.doc, crearConversacion(pedir));
respuestas.push(
  { ok: true, id: 'c1', estado: 'saludo', respuesta: { clave: 'bienvenida', opciones: [], dato: null, texto: '' } },
  { ok: true, id: 'c1', estado: 'cierre', respuesta: { clave: 'cierre', opciones: [], dato: null, texto: 'Listo' } },
  { ok: true, id: 'c1', estado: 'cierre', respuesta: { clave: 'estado_cierre', opciones: [], dato: null, texto: '' } },
);
await cierre.partes.abrir.oyentes.click();
await new Promise((r) => setTimeout(r, 0));
cierre.partes.input.value = 'confirmo';
cierre.partes.form.oyentes.submit({ preventDefault() {} });
await new Promise((r) => setTimeout(r, 0));
cierre.partes.input.value = 'otra cosa';
cierre.partes.form.oyentes.submit({ preventDefault() {} });
await new Promise((r) => setTimeout(r, 0));
const medidasCierre = medidas.slice();

// Carga nueva: el primer clic en un .js-whatsapp abre el panel y registra su ubicación una vez.
medidas.length = 0;
const aperturaWa = documento('true');
montar(aperturaWa.doc, crearConversacion(pedir));
respuestas.push({ ok: true, id: 'w1', estado: 'saludo', respuesta: { clave: 'bienvenida', opciones: [], dato: null, texto: '' } });
aperturaWa.partes.wa.oyentes.click({ preventDefault() {} });
await new Promise((r) => setTimeout(r, 0));
aperturaWa.partes.wa.oyentes.click({ preventDefault() {} });
await new Promise((r) => setTimeout(r, 0));
const medidasApertura = medidas.slice();

// Sin medición (mpTrack no publicado): el flujo corre igual y no empuja nada.
delete globalThis.mpTrack;
const sinMedicion = documento('true');
montar(sinMedicion.doc, crearConversacion(pedir));
respuestas.push({ ok: true, id: 'n1', estado: 'cierre', respuesta: { clave: 'cierre', opciones: [], dato: null, texto: '' } });
await sinMedicion.partes.abrir.oyentes.click();
await new Promise((r) => setTimeout(r, 0));

console.log(JSON.stringify({
  medidasCierre, medidasApertura, sinMedicionOk: true,
  sinIniciar, inicio, papel, error, vacio, pedidos,
  enlacePrevino, panelAbiertoPorEnlace: conEnlace.partes.abrir.atributos['aria-expanded'], enlaceSinAsistente,
  montadoApagado, abrirApagadoOculto: apagado.partes.abrir.hidden, abrirVisible, burbujasTrasBienvenida,
  burbujas: prendido.partes.mensajes.hijos.map((h) => [h.className, h.textContent]),
  botones: prendido.partes.opciones.hijos.map((h) => h.textContent),
}));
"""


@pytest.fixture(scope="module")
def resultado(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    raiz_js = tmp_path_factory.mktemp("js")
    shutil.copytree(RAIZ_REPO / "static" / "js", raiz_js, dirs_exist_ok=True)
    carpeta = raiz_js / "asistente"
    (raiz_js / "package.json").write_text('{"type": "module"}', encoding="utf-8")
    (carpeta / "prueba.js").write_text(PRUEBA, encoding="utf-8")
    salida = subprocess.run(
        [str(NODE), "prueba.js"], cwd=carpeta, capture_output=True, text=True, check=True
    )
    datos: dict[str, Any] = json.loads(salida.stdout)
    return datos


def test_no_manda_mensajes_sin_conversacion_ni_texto(resultado: dict[str, Any]) -> None:
    assert resultado["sinIniciar"]["error"] is True
    assert resultado["vacio"]["error"] is True


def test_inicia_con_el_token_y_manda_el_texto_recortado(resultado: dict[str, Any]) -> None:
    url, cuerpo = resultado["pedidos"][0]
    assert (url, cuerpo) == ("/api/asistente/conversaciones", {"token": "tok"})
    url, cuerpo = resultado["pedidos"][1]
    assert url == "/api/asistente/conversaciones/a%2Fb/mensajes"
    assert cuerpo["texto"].startswith("2000 bolsas") and len(cuerpo["texto"]) == 500


def test_entrega_texto_opciones_y_estado(resultado: dict[str, Any]) -> None:
    assert resultado["inicio"] == {"error": False, "texto": "", "opciones": [], "estado": "saludo"}
    assert resultado["papel"]["opciones"] == ["Kraft marrón", "Kraft blanco"]
    assert resultado["error"]["error"] is True


def test_apagado_no_se_monta_ni_muestra_el_boton(resultado: dict[str, Any]) -> None:
    assert resultado["montadoApagado"] is None
    assert resultado["abrirApagadoOculto"] is True


def test_texto_vacio_no_muestra_burbuja_y_todo_va_como_texto(resultado: dict[str, Any]) -> None:
    assert resultado["abrirVisible"] is True
    assert resultado["burbujasTrasBienvenida"] == 0
    assert resultado["burbujas"] == [
        ["mp-asistente__burbuja mp-asistente__burbuja--cliente", "mil bolsas"],
        ["mp-asistente__burbuja mp-asistente__burbuja--asistente", "<b>¿Logo?</b>"],
    ]
    assert resultado["botones"] == ["Sin logo"]


def test_el_modulo_nunca_usa_innerhtml() -> None:
    assert "innerHTML" not in MODULO.read_text(encoding="utf-8")


def test_el_enlace_cotiza_online_abre_el_asistente_y_sin_asistente_sigue_su_href(
    resultado: dict[str, Any],
) -> None:
    assert resultado["enlacePrevino"] is True
    assert resultado["panelAbiertoPorEnlace"] == "true"
    assert resultado["enlaceSinAsistente"] == 0


def test_lead_asistente_se_empuja_una_vez_por_conversacion_sin_datos_personales(
    resultado: dict[str, Any],
) -> None:
    leads = [datos for nombre, datos in resultado["medidasCierre"] if nombre == "lead_asistente"]
    assert [lead["form_name"] for lead in leads] == ["asistente"]
    assert leads[0]["transaction_id"]


def test_lead_asistente_no_usa_generate_lead_ni_datos_de_contacto(
    resultado: dict[str, Any],
) -> None:
    nombres = [nombre for nombre, _ in resultado["medidasCierre"]]
    assert "generate_lead" not in nombres
    for _, datos in resultado["medidasCierre"]:
        assert not {"email", "mail", "telefono", "nombre", "texto"} & set(datos)


def test_asistente_abierto_una_vez_por_carga_con_la_ubicacion_del_whatsapp(
    resultado: dict[str, Any],
) -> None:
    assert resultado["medidasApertura"] == [["asistente_abierto", {"ubicacion": "flotante"}]]


def test_asistente_abierto_se_registra_al_abrir_sin_origen(resultado: dict[str, Any]) -> None:
    abiertos = [
        datos for nombre, datos in resultado["medidasCierre"] if nombre == "asistente_abierto"
    ]
    assert abiertos == [{}]


def test_sin_medicion_el_asistente_funciona_y_no_empuja(resultado: dict[str, Any]) -> None:
    assert resultado["sinMedicionOk"] is True
