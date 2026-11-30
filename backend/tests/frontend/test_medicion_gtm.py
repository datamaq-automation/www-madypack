"""Medición y dataLayer (GTM) por caso del formulario, sin navegador.

- medicion.js corre con Node sobre un DOM simulado (en una carpeta temporal, sin dependencias).
- Envío exitoso: entra generate_lead con transaction_id.
  Error del servidor o formulario vacío: no llega nada. El bloque inline de index.html corta antes
  de mpTrack; esa compuerta se verifica en el texto.
- Ningún dato personal llega al dataLayer: lo garantiza la lista blanca, y la prueba lo confirma.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

import pytest

RAIZ_REPO = Path(__file__).resolve().parents[3]
JS = RAIZ_REPO / "frontend" / "assets" / "js" / "medicion"
INDEX = RAIZ_REPO / "frontend" / "index.html"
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
function el() {
  const e = { hidden: false, offsetHeight: 0, dataset: {}, style: { setProperty() {} } };
  Object.assign(e, { classList: { toggle() {} }, addEventListener() {}, focus() {},
    appendChild() {}, setAttribute() {}, closest: () => null, querySelector: () => el() });
  return e;
}
globalThis.location = { hostname: caso.host, search: caso.search || '' };
globalThis.localStorage = { getItem: () => caso.consentimiento, setItem() {} };
globalThis.document = { head: el(), body: el(), documentElement: el(), getElementById: () => el(),
  querySelector: () => el(), addEventListener() {}, createElement: () => el(),
  getElementsByTagName: () => [{ parentNode: { insertBefore() {} } }] };
globalThis.window = globalThis;
globalThis.MP_MEDICION = caso.config;
globalThis.dataLayer = [];
globalThis.gtag = (...a) => llamadas.gtag.push(a);
globalThis.fbq = (...a) => llamadas.fbq.push(a);
globalThis.addEventListener = () => {};
await import('./medicion.js');
if (caso.pedido) window.mpTrack('pedido', caso.pedido);
const salida = { dataLayer: window.dataLayer, gtag: llamadas.gtag, fbq: llamadas.fbq };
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
    texto = INDEX.read_text(encoding="utf-8")
    assert "if (!(data && data.ok)) return showFailure();" in texto
    assert texto.index("if (!(data && data.ok)) return showFailure();") < texto.index(
        "mpTrack('pedido', { tipos_de_bolsa"
    )
    assert "if (first) { first.focus(); return; }" in texto
    assert "if (verificacion && !verificacion.lista())" in texto


def test_por_defecto_el_sitio_envia_directo_y_tambien_al_dataLayer(tmp_path: Path) -> None:
    res = _correr(tmp_path, pedido=PEDIDO_OK)
    assert [a for a in res["gtag"] if a[0] == "event" and a[1] == "generate_lead"]
    assert [a for a in res["fbq"] if a[0] == "track" and a[1] == "Lead"]
    assert _eventos_de_sitio(res["dataLayer"])


def test_con_envio_directo_apagado_GTM_recibe_el_evento_y_el_sitio_no_envia(tmp_path: Path) -> None:
    res = _correr(tmp_path, pedido=PEDIDO_OK, config={**CONFIG_FICTICIA, "envioDirecto": False})
    # PageView de Meta y la config de GA4 siguen (no son conversiones); el evento no sale directo.
    assert not [a for a in res["gtag"] if a[0] == "event"]
    assert not [a for a in res["fbq"] if a[0] == "track" and a[1] != "PageView"]
    assert _eventos_de_sitio(res["dataLayer"])[0]["event"] == "generate_lead"
