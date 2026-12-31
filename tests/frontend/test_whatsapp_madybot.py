# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/frontend/test_whatsapp_madybot.py
"""Evento whatsapp_madybot (T7): clic en el enlace de WhatsApp de ventas que manda MadyBot.

- Solo cuenta el enlace que genera MadyBot (utm_source=madybot). Otros enlaces del chat no cuentan.
- El motivo viaja en el enlace (utm_content) y va al dataLayer; si falta o no es válido, «desconocido».
Corre con Node, igual que test_medicion_gtm.py.
"""
# ruff: noqa: E501
# El JS de prueba va embebido como texto, y el docstring explica en prosa: ruff: noqa: E501

from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

import pytest

RAIZ_REPO = Path(__file__).resolve().parents[2]
JS = RAIZ_REPO / "static" / "js" / "medicion"
NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="node no está instalado")

ENLACE_MADYBOT = (
    "https://api.whatsapp.com/send/?phone=541125794649&text=Hola"
    "&type=phone_number&app_absent=0&utm_source=madybot&utm_content=precio_con_datos"
)
ENLACE_AJENO = "https://api.whatsapp.com/send/?phone=541125794649&text=Hola"
ENLACE_WEB = "https://madypack.com.ar/catalogo"

RUNNER_LOGICA = r"""
import * as m from './whatsapp-madybot.js';
const caso = JSON.parse(process.argv[2]);
const salida = {
  es: caso.enlaces.map((h) => m.esEnlaceDeMadybot(h)),
  motivo: caso.enlaces.map((h) => m.motivoDelEnlace(h)),
  partes: m.partesDelTexto(caso.texto),
};
console.log(JSON.stringify(salida));
"""

RUNNER_EVENTO = r"""
const caso = JSON.parse(process.argv[2]);
const infos = [];
console.info = (...a) => infos.push(a.join(' '));
function el() {
  const e = { hidden: false, offsetHeight: 0, dataset: {}, style: { setProperty() {} } };
  Object.assign(e, { classList: { toggle() {} }, addEventListener() {}, focus() {},
    appendChild() {}, setAttribute() {}, closest: () => null, querySelector: () => el() });
  return e;
}
globalThis.location = { hostname: 'madypack.com.ar', search: '' };
globalThis.localStorage = { getItem: (k) => (k === 'madypack-cookies' ? caso.consentimiento : null), setItem() {} };
globalThis.document = { head: el(), body: el(), documentElement: el(), getElementById: () => el(),
  querySelector: () => el(), addEventListener() {}, createElement: () => el(),
  getElementsByTagName: () => [{ parentNode: { insertBefore() {} } }] };
globalThis.window = globalThis;
globalThis.MP_MEDICION = caso.config;
globalThis.dataLayer = [];
globalThis.gtag = () => {};
globalThis.addEventListener = () => {};
await import('./medicion.js');
window.mpTrack('whatsapp_madybot', caso.datos);
console.log(JSON.stringify({ dataLayer: window.dataLayer.filter((e) => e.event === 'whatsapp_madybot'), infos }));
"""

CONFIG = {
    "gtm": "GTM-TEST01",
    "dominios": ["madypack.com.ar"],
}


def _node(carpeta: Path, runner: str, caso: dict[str, Any]) -> dict[str, Any]:
    (carpeta / "package.json").write_text('{"type": "module"}', encoding="utf-8")
    (carpeta / "runner.mjs").write_text(runner, encoding="utf-8")
    assert NODE is not None
    salida = subprocess.run(
        [NODE, "runner.mjs", json.dumps(caso)],
        cwd=carpeta,
        capture_output=True,
        text=True,
        timeout=60,
        check=True,
    )
    resultado: dict[str, Any] = json.loads(salida.stdout.strip().splitlines()[-1])
    return resultado


def _carpeta(tmp_path: Path) -> Path:
    carpeta = Path(tempfile.mkdtemp(dir=tmp_path, prefix="madybot-"))
    for archivo in JS.glob("*.js"):
        shutil.copy(archivo, carpeta / archivo.name)
    return carpeta


def _logica(tmp_path: Path, enlaces: list[str], texto: str = "") -> dict[str, Any]:
    return _node(_carpeta(tmp_path), RUNNER_LOGICA, {"enlaces": enlaces, "texto": texto})


def _evento(tmp_path: Path, consentimiento: str, datos: dict[str, Any]) -> dict[str, Any]:
    return _node(
        _carpeta(tmp_path),
        RUNNER_EVENTO,
        {"consentimiento": consentimiento, "config": CONFIG, "datos": datos},
    )


def test_solo_cuenta_el_enlace_que_genera_madybot(tmp_path: Path) -> None:
    salida = _logica(tmp_path, [ENLACE_MADYBOT, ENLACE_AJENO, ENLACE_WEB])
    assert salida["es"] == [True, False, False]


def test_el_motivo_sale_del_enlace_y_si_falta_es_desconocido(tmp_path: Path) -> None:
    raro = ENLACE_MADYBOT.replace("utm_content=precio_con_datos", "utm_content=inventado")
    sin_motivo = ENLACE_MADYBOT.replace("&utm_content=precio_con_datos", "")
    salida = _logica(tmp_path, [ENLACE_MADYBOT, raro, sin_motivo])
    assert salida["motivo"] == ["precio_con_datos", "desconocido", "desconocido"]


def test_el_texto_del_bot_se_parte_en_enlaces_y_texto(tmp_path: Path) -> None:
    texto = f"Te derivo a ventas.\n{ENLACE_MADYBOT}"
    partes = _logica(tmp_path, [], texto)["partes"]
    assert partes == [
        {"tipo": "texto", "valor": "Te derivo a ventas.\n"},
        {"tipo": "enlace", "valor": ENLACE_MADYBOT},
    ]


def test_con_consentimiento_sale_un_push_con_el_motivo(tmp_path: Path) -> None:
    salida = _evento(tmp_path, "si", {"motivo": "fuera_de_catalogo"})
    eventos = salida["dataLayer"]
    assert len(eventos) == 1
    assert eventos[0] == {"event": "whatsapp_madybot", "motivo": "fuera_de_catalogo"}


def test_sin_consentimiento_no_sale_nada(tmp_path: Path) -> None:
    salida = _evento(tmp_path, "no", {"motivo": "fuera_de_catalogo"})
    assert salida["dataLayer"] == []


def test_no_pasan_datos_del_chat_ni_personales(tmp_path: Path) -> None:
    datos = {"motivo": "sin_precio", "texto": "mi nombre es X", "correo": "x@y.z", "celular": "11"}
    eventos = _evento(tmp_path, "si", datos)["dataLayer"]
    assert set(eventos[0]) == {"event", "motivo"}


def test_el_widget_solo_registra_el_clic_en_enlaces_de_madybot() -> None:
    asistente = (RAIZ_REPO / "static" / "js" / "asistente" / "asistente.js").read_text(
        encoding="utf-8"
    )
    assert "if (esEnlaceDeMadybot(href))" in asistente
    assert "registrar(EVENTO_WHATSAPP_MADYBOT" in asistente
    burbujas = (RAIZ_REPO / "static" / "js" / "asistente" / "burbujas.js").read_text(
        encoding="utf-8"
    )
    assert "tipo === 'enlace' ? enlaceWhatsapp(valor)" in burbujas


def test_el_enlace_de_wa_me_tambien_se_muestra_como_enlace(tmp_path: Path) -> None:
    texto = "Escribinos: https://wa.me/541125794649?text=Hola"
    partes = _logica(tmp_path, [], texto)["partes"]
    assert partes == [
        {"tipo": "texto", "valor": "Escribinos: "},
        {"tipo": "enlace", "valor": "https://wa.me/541125794649?text=Hola"},
    ]


def test_el_widget_muestra_texto_corto_y_conserva_el_href() -> None:
    asistente = (RAIZ_REPO / "static" / "js" / "asistente" / "asistente.js").read_text(
        encoding="utf-8"
    )
    assert "a.textContent = TEXTO_ENLACE_WHATSAPP;" in asistente
    assert "a.href = href;" in asistente
