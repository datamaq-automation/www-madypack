# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/frontend/test_medicion_gtm.py
"""Medición y dataLayer (GTM) por caso del formulario, sin navegador.

- medicion.js corre con Node sobre un DOM simulado (en una carpeta temporal, sin dependencias).
- Envío exitoso: entra generate_lead con transaction_id.
  Error del servidor o formulario vacío: no llega nada. El bloque inline de index.html corta antes
  de mpTrack; esa compuerta se verifica en el texto.
- Ningún dato personal llega al dataLayer: lo garantiza la lista blanca, y la prueba lo confirma.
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

RAIZ_REPO = Path(__file__).resolve().parents[2]
JS = RAIZ_REPO / "static" / "js" / "medicion"
INDEX = RAIZ_REPO / "public" / "index.html"
NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="node no está instalado")

CONFIG_FICTICIA = {
    "ga4": "G-TEST12345",
    "metaPixel": "123456789012345",
    "googleAds": "AW-123456789",
    "googleAdsConversion": "etiqueta-whatsapp",
    "googleAdsConversionFormulario": "etiqueta-formulario",
    "gtm": "GTM-TEST01",
    "dominios": ["madypack.com.ar", "www.madypack.com.ar"],
}

RUNNER = r"""
const caso = JSON.parse(process.argv[2]);
const llamadas = { gtag: [], fbq: [] };
const infos = [];
console.info = (...a) => infos.push(a.join(' '));
function el() {
  const e = { hidden: false, offsetHeight: 0, dataset: {}, style: { setProperty() {} } };
  Object.assign(e, { classList: { toggle() {} }, addEventListener() {}, focus() {},
    appendChild() {}, setAttribute() {}, closest: () => null, querySelector: () => el() });
  return e;
}
globalThis.location = { hostname: caso.host, search: caso.search || '' };
const guardado = (k) => (k === 'madypack-cookies' ? caso.consentimiento : null);
globalThis.localStorage = { getItem: guardado, setItem() {} };
globalThis.document = { head: el(), body: el(), documentElement: el(), getElementById: () => el(),
  querySelector: () => el(), addEventListener() {}, createElement: () => el(),
  getElementsByTagName: () => [{ parentNode: { insertBefore() {} } }] };
globalThis.window = globalThis;
globalThis.MP_MEDICION = caso.config;
globalThis.dataLayer = [];
globalThis.gtag = (...a) => llamadas.gtag.push(a);
const bloqueado = () => { throw new Error('bloqueado por el navegador'); };
if (caso.gtagAlCargar) globalThis.gtag = bloqueado;
let errorCarga = null;
globalThis.fbq = (...a) => llamadas.fbq.push(a);
globalThis.addEventListener = () => {};
try {
  await import('./medicion.js');
} catch (e) {
  errorCarga = String(e.message);
}
if (caso.gtagDespues) globalThis.gtag = bloqueado;
if (caso.pedido) window.mpTrack('pedido', caso.pedido);
for (const [n, d] of caso.eventos || []) window.mpTrack(n, d);
const salida = { dataLayer: window.dataLayer, gtag: llamadas.gtag, fbq: llamadas.fbq, errorCarga };
salida.infos = infos;
console.log(JSON.stringify(salida));
"""

PEDIDO_OK = {
    "tipos_de_bolsa": 2,
    "unidades": 3000,
    "content_name": "Cotización web",
    "id_transaccion": 4521,
    "valor_estimado": 4500,
}


def _correr(tmp_path: Path, **caso: Any) -> dict[str, Any]:
    carpeta = Path(tempfile.mkdtemp(dir=tmp_path, prefix="medicion-"))
    (carpeta / "package.json").write_text('{"type": "module"}', encoding="utf-8")
    for archivo in JS.glob("*.js"):
        shutil.copy(archivo, carpeta / archivo.name)
    (carpeta / "runner.mjs").write_text(RUNNER, encoding="utf-8")
    datos = {"host": "madypack.com.ar", "consentimiento": "si", "config": CONFIG_FICTICIA, **caso}
    assert NODE is not None
    salida = subprocess.run(
        [NODE, "runner.mjs", json.dumps(datos)],
        cwd=carpeta,
        capture_output=True,
        text=True,
        timeout=60,
        check=True,
    )
    resultado: dict[str, Any] = json.loads(salida.stdout.strip().splitlines()[-1])
    return resultado


def _eventos_de_sitio(dl: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [e for e in dl if "event" in e and e["event"] not in ("gtm.js", "gtm.start")]


def test_envio_exitoso_entra_generate_lead_con_transaction_id_y_value(tmp_path: Path) -> None:
    res = _correr(tmp_path, pedido=PEDIDO_OK)
    eventos = _eventos_de_sitio(res["dataLayer"])
    assert len(eventos) == 1
    assert eventos[0] == {
        "event": "generate_lead",
        "transaction_id": "4521",
        "value": 4500,
        "currency": "ARS",
        "content_name": "Cotización web",
    }


def test_error_del_servidor_o_formulario_vacio_no_llega_nada(tmp_path: Path) -> None:
    # El bloque inline no llama a mpTrack si data.ok es falso o la validación corta antes del fetch.
    res = _correr(tmp_path)
    assert _eventos_de_sitio(res["dataLayer"]) == []
    assert not [a for a in res["gtag"] if a[0] == "event" and a[1] == "generate_lead"]


def test_sin_precio_el_evento_sale_sin_value_ni_currency(tmp_path: Path) -> None:
    res = _correr(tmp_path, pedido={**PEDIDO_OK, "valor_estimado": None})
    evento = _eventos_de_sitio(res["dataLayer"])[0]
    assert evento["transaction_id"] == "4521"
    assert "value" not in evento and "currency" not in evento


def test_sin_id_de_transaccion_no_se_inventa_uno(tmp_path: Path) -> None:
    res = _correr(tmp_path, pedido={**PEDIDO_OK, "id_transaccion": None})
    assert "transaction_id" not in _eventos_de_sitio(res["dataLayer"])[0]


def test_datos_personales_no_llegan_al_dataLayer(tmp_path: Path) -> None:
    sucio = {
        **PEDIDO_OK,
        "nombre": "Persona Ficticia",
        "email": "ficticio@example.com",
        "celular": "1100000000",
        "ip": "203.0.113.9",
        "cuit": "20000000000",
    }
    res = _correr(tmp_path, pedido=sucio)
    texto = json.dumps(res["dataLayer"])
    for dato in (
        "Persona Ficticia",
        "ficticio@example.com",
        "1100000000",
        "203.0.113.9",
        "20000000000",
    ):
        assert dato not in texto
    claves_permitidas = {
        "event",
        "transaction_id",
        "value",
        "currency",
        "content_name",
        "file_name",
        "ubicacion",
        "gtm.start",
    }
    for entrada in res["dataLayer"]:
        assert set(entrada) <= claves_permitidas, set(entrada) - claves_permitidas


def test_sin_consentimiento_no_hay_dataLayer_ni_etiquetas(tmp_path: Path) -> None:
    res = _correr(tmp_path, consentimiento="no", pedido=PEDIDO_OK)
    assert res["dataLayer"] == [] and res["gtag"] == [] and res["fbq"] == []


def test_fuera_de_los_dominios_no_se_mide(tmp_path: Path) -> None:
    res = _correr(tmp_path, host="otro.example.com", pedido=PEDIDO_OK)
    assert res["dataLayer"] == [] and res["gtag"] == []


def test_el_bloque_inline_corta_antes_de_registrar_un_fallo() -> None:
    cotizacion = RAIZ_REPO / "static" / "js" / "cotizacion"
    envio = (cotizacion / "envio.js").read_text(encoding="utf-8")
    arranque = (cotizacion / "arranque.js").read_text(encoding="utf-8")
    assert "if (!(data && data.ok))" in envio
    assert envio.index("if (!(data && data.ok))") < envio.index("track('pedido', {")
    assert "primero.focus();" in arranque
    assert "estadoVerificacion === 'cargando'" in arranque


def test_por_defecto_el_sitio_no_envia_directo_y_GTM_recibe_el_evento(tmp_path: Path) -> None:
    # GTM es la única vía: el sitio no llama a gtag('event') ni a fbq('track') por su cuenta.
    res = _correr(tmp_path, pedido=PEDIDO_OK)
    assert not [a for a in res["gtag"] if a[0] == "event"]
    assert not [a for a in res["fbq"] if a[0] == "track" and a[1] != "PageView"]
    assert _eventos_de_sitio(res["dataLayer"])[0]["event"] == "generate_lead"


def test_con_envio_directo_apagado_GTM_recibe_el_evento_y_el_sitio_no_envia(tmp_path: Path) -> None:
    res = _correr(tmp_path, pedido=PEDIDO_OK, config={**CONFIG_FICTICIA, "envioDirecto": False})
    # PageView de Meta y la config de GA4 siguen (no son conversiones); el evento no sale directo.
    assert not [a for a in res["gtag"] if a[0] == "event"]
    assert not [a for a in res["fbq"] if a[0] == "track" and a[1] != "PageView"]
    assert _eventos_de_sitio(res["dataLayer"])[0]["event"] == "generate_lead"


INTENTO = {"form_name": "cotizacion", "cantidad_items": 2}
ERROR = {"form_name": "cotizacion", "motivo": "rechazo_servidor"}


def test_intento_y_error_solo_van_al_dataLayer(tmp_path: Path) -> None:
    res = _correr(
        tmp_path, eventos=[["form_submit_attempt", INTENTO], ["generate_lead_error", ERROR]]
    )
    nombres = [e["event"] for e in _eventos_de_sitio(res["dataLayer"])]
    assert nombres == ["form_submit_attempt", "generate_lead_error"]
    assert not [a for a in res["gtag"] if a[0] == "event"]
    assert not [a for a in res["fbq"] if a[0] == "track" and a[1] != "PageView"]


def test_pedido_trae_los_parametros_descriptivos_y_sin_datos_personales(tmp_path: Path) -> None:
    datos = {
        **PEDIDO_OK,
        "form_name": "cotizacion",
        "cantidad_items": 2,
        "tiene_precio": True,
        "email": "ficticio@example.com",
    }
    evento = _eventos_de_sitio(_correr(tmp_path, pedido=datos)["dataLayer"])[0]
    assert evento["form_name"] == "cotizacion"
    assert evento["cantidad_items"] == 2
    assert evento["tiene_precio"] is True
    assert "email" not in evento and "ficticio@example.com" not in json.dumps(evento)


def test_los_payloads_de_la_pagina_solo_llevan_campos_permitidos() -> None:
    cotizacion = RAIZ_REPO / "static" / "js" / "cotizacion"
    texto = (
        (cotizacion / "envio.js").read_text(encoding="utf-8")
        + "\n"
        + (cotizacion / "arranque.js").read_text(encoding="utf-8")
    )
    permitidos = {
        "tipos_de_bolsa",
        "unidades",
        "content_name",
        "id_transaccion",
        "valor_estimado",
        "form_name",
        "cantidad_items",
        "tiene_precio",
        "motivo",
        "page_location",
    }
    for nombre in ("form_submit_attempt", "generate_lead_error", "pedido"):
        cuerpos = re.findall(r"track\('" + nombre + r"', \{([^}]*)\}", texto)
        assert cuerpos, nombre
        for cuerpo in cuerpos:
            claves = set(re.findall(r"(\w+)\s*:", cuerpo))
            assert claves <= permitidos, (nombre, claves - permitidos)


PRUEBA = "?probar-medicion=1"
SIN_ETIQUETAS = {**CONFIG_FICTICIA, "ga4": "", "metaPixel": "", "googleAds": "", "gtm": ""}


def test_en_uso_normal_no_se_escribe_nada_en_consola(tmp_path: Path) -> None:
    res = _correr(tmp_path, pedido=PEDIDO_OK, consentimiento="no")
    assert res["infos"] == []


def test_con_probar_sin_consentimiento_la_consola_dice_por_que(tmp_path: Path) -> None:
    res = _correr(tmp_path, search=PRUEBA, consentimiento="no", pedido=PEDIDO_OK)
    assert any("[madypack] no_envia" in i and "sin consentimiento" in i for i in res["infos"])
    assert res["dataLayer"] == [] and res["gtag"] == []  # el comportamiento no cambia


def test_con_probar_un_evento_desconocido_se_dice(tmp_path: Path) -> None:
    res = _correr(tmp_path, search=PRUEBA, eventos=[["evento_raro", {}]])
    assert any("evento desconocido: evento_raro" in i for i in res["infos"])


def test_con_probar_sin_etiquetas_se_dice_que_no_mide(tmp_path: Path) -> None:
    res = _correr(tmp_path, search=PRUEBA, config=SIN_ETIQUETAS)
    assert any("[madypack] sin_medicion" in i and "no hay etiquetas" in i for i in res["infos"])


def test_sin_GTM_se_avisa_y_no_sale_nada_directo(tmp_path: Path) -> None:
    # Sin GTM no hay vía de medición: se avisa por depuración y el sitio no envía por su cuenta.
    res = _correr(tmp_path, search=PRUEBA, config={**CONFIG_FICTICIA, "gtm": ""}, pedido=PEDIDO_OK)
    assert any("[madypack] sin_datalayer" in i for i in res["infos"])
    assert not [a for a in res["gtag"] if a[0] == "event"]


def test_el_mensaje_de_consola_no_lleva_datos_personales(tmp_path: Path) -> None:
    res = _correr(
        tmp_path,
        search=PRUEBA,
        consentimiento="no",
        pedido={**PEDIDO_OK, "email": "ficticio@example.com"},
    )
    assert "ficticio@example.com" not in json.dumps(res["infos"])


def test_si_un_destino_falla_dentro_de_mpTrack_el_dataLayer_igual_recibe_el_evento(
    tmp_path: Path,
) -> None:
    # Regresión: antes, un gtag que lanzaba cortaba el try antes del empuje al dataLayer.
    res = _correr(tmp_path, pedido=PEDIDO_OK, gtagDespues=True)
    assert "generate_lead" in [e.get("event") for e in res["dataLayer"]]


def test_si_una_etiqueta_falla_al_cargar_mpTrack_queda_definido_y_registra(tmp_path: Path) -> None:
    # Regresión: antes, un error en cargar() abortaba iniciar() antes de definir mpTrack.
    res = _correr(tmp_path, pedido=PEDIDO_OK, gtagAlCargar=True)
    assert res["errorCarga"] == "bloqueado por el navegador"
    assert "generate_lead" in [e.get("event") for e in res["dataLayer"]]


def test_el_respaldo_del_formulario_no_pisa_el_mpTrack_real() -> None:
    arranque = (RAIZ_REPO / "static" / "js" / "cotizacion" / "arranque.js").read_text(
        encoding="utf-8"
    )
    assert "win.mpTrack || (() => {})" in arranque
    assert "win.mpTrack = () => {}" not in arranque
