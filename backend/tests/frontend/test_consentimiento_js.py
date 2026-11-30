"""Consentimiento y medición del frontend, ejecutados con Node (si está instalado).

- Funciones puras de assets/js/medicion/consentimiento.js: se copian a una carpeta temporal con
  package.json {"type": "module"} y se importan desde Node. Sin dependencias en el repo.
- Comportamiento de medicion.js sin consentimiento: se ejecuta con un DOM mínimo que simula solo
  lo que el módulo toca. Así la prueba verifica qué scripts se crean y qué globales aparecen,
  sin depender de un navegador. El smoke con Chrome real queda como script manual.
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
NODE = shutil.which("node") or "node"
pytestmark = pytest.mark.usefixtures("node_disponible")

CONFIG_PRUEBA = {
    "ga4": "G-ZTLJP9L1W3",
    "metaPixel": "323105700566871",
    "googleAds": "AW-18011221976",
    "googleAdsConversion": "etiqueta-whatsapp",
    "googleAdsConversionFormulario": "etiqueta-formulario",
    "gtm": "GTM-WGDHKRW8",
    "dominios": ["madypack.com.ar", "www.madypack.com.ar"],
}

# Runner que carga medicion.js con un DOM mínimo. Recibe por argv: {valor, host, busqueda, config}.
# valor = elección guardada en localStorage ('si', 'no' o null). Imprime un JSON con lo que se creó.
RUNNER_DOM = r"""
import { writeFileSync } from 'node:fs';
const entrada = JSON.parse(process.argv[2]);
const creados = [];
const nodo = () => ({
  hidden: false, dataset: {}, style: { setProperty() {} }, offsetHeight: 0,
  classList: { toggle() {}, contains() { return false; } },
  addEventListener() {}, setAttribute() {}, focus() {}, removeAttribute() {},
  closest() { return null; }, querySelector() { return nodo(); }, appendChild() {},
  tagName: 'DIV',
});
const banner = nodo();
let consentAlCargar = null;
const cabeza = { appendChild(n) {
  if (n.src) {
    creados.push(n.src);
    if (consentAlCargar === null) {
      const dl = globalThis.dataLayer || [];
      consentAlCargar = dl.map((a) => ('length' in a ? Array.from(a) : a));
    }
  }
  return n;
} };
globalThis.window = globalThis;
globalThis.location = { hostname: entrada.host, search: entrada.busqueda || '', reload() {} };
globalThis.localStorage = { getItem: () => entrada.valor, setItem() {} };
globalThis.document = {
  head: cabeza,
  body: nodo(),
  documentElement: nodo(),
  getElementById: (id) => (id === 'mp-consent' ? banner : null),
  querySelector: () => nodo(),
  addEventListener() {},
  createElement: () => ({ src: '', async: false }),
  getElementsByTagName: () => [{ parentNode: { insertBefore() {} } }],
};
globalThis.addEventListener = () => {};
globalThis.MP_MEDICION = entrada.config;
await import('./medicion.js');
const resultado = {
  scripts: creados,
  gtag: typeof globalThis.gtag,
  fbq: typeof globalThis.fbq,
  dataLayer: typeof globalThis.dataLayer,
  mpTrack: typeof globalThis.mpTrack,
  consentAlCargar: consentAlCargar,
};
writeFileSync(process.argv[3], JSON.stringify(resultado));
"""


def _preparar(tmp_path: Path) -> Path:
    carpeta = Path(tempfile.mkdtemp(dir=tmp_path, prefix="js-"))
    (carpeta / "package.json").write_text('{"type": "module"}', encoding="utf-8")
    for archivo in ("consentimiento.js", "medicion.js", "valor.js", "depuracion.js"):
        shutil.copy(JS / archivo, carpeta / archivo)
    return carpeta


def _node(carpeta: Path, script: str, *argumentos: str) -> subprocess.CompletedProcess[str]:
    (carpeta / "runner.mjs").write_text(script, encoding="utf-8")
    return subprocess.run(
        [NODE, "runner.mjs", *argumentos],
        cwd=carpeta,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )


def _ejecutar_medicion(tmp_path: Path, **entrada: Any) -> dict[str, Any]:
    carpeta = _preparar(tmp_path)
    salida = tmp_path / "resultado.json"
    datos = {"config": CONFIG_PRUEBA, "host": "madypack.com.ar", "busqueda": "", **entrada}
    proceso = _node(carpeta, RUNNER_DOM, json.dumps(datos), str(salida))
    assert proceso.returncode == 0, proceso.stderr
    resultado: dict[str, Any] = json.loads(salida.read_text(encoding="utf-8"))
    return resultado


# --- Funciones puras ---------------------------------------------------------------------------

PURAS = r"""
import * as c from './consentimiento.js';
const casos = JSON.parse(process.argv[2]);
const out = {
  config: c.configValida(casos.config),
  decisiones: casos.guardados.map((v) => c.decisionGuardada(v)),
  boton: casos.botones.map((v) => c.valorDelBoton(v)),
  debe: casos.debe.map(([cfg, host, busq]) => c.debeMedir(cfg, host, busq)),
  forzada: c.pruebaForzada(casos.busqueda),
};
console.log(JSON.stringify(out));
"""


def _puras(tmp_path: Path, casos: dict[str, Any]) -> dict[str, Any]:
    carpeta = _preparar(tmp_path)
    proceso = _node(carpeta, PURAS, json.dumps(casos))
    assert proceso.returncode == 0, proceso.stderr
    resultado: dict[str, Any] = json.loads(proceso.stdout)
    return resultado


def test_config_valida_descarta_ids_con_formato_incorrecto(tmp_path: Path) -> None:
    salida = _puras(
        tmp_path,
        {
            "config": {
                "ga4": "UA-123",
                "metaPixel": "12ab",
                "googleAds": "105-433-9343",
                "googleAdsConversion": "con espacios",
                "gtm": "gtm-minusculas",
                "dominios": ["madypack.com.ar"],
            },
            "guardados": [],
            "botones": [],
            "debe": [],
            "busqueda": "",
        },
    )
    cfg = salida["config"]
    assert cfg["ga4"] == ""
    assert cfg["pixel"] == ""
    assert cfg["ads"] == ""
    assert cfg["adsConversion"] is None
    assert cfg["gtm"] == ""


def test_config_valida_conserva_ids_correctos_y_etiquetas(tmp_path: Path) -> None:
    salida = _puras(
        tmp_path,
        {"config": CONFIG_PRUEBA, "guardados": [], "botones": [], "debe": [], "busqueda": ""},
    )
    cfg = salida["config"]
    assert cfg["ga4"] == "G-ZTLJP9L1W3"
    assert cfg["pixel"] == "323105700566871"
    assert cfg["ads"] == "AW-18011221976"
    assert cfg["adsConversion"] == {
        "whatsapp": "etiqueta-whatsapp",
        "formulario": "etiqueta-formulario",
    }
    assert cfg["gtm"] == "GTM-WGDHKRW8"


def test_sin_google_ads_no_hay_conversiones(tmp_path: Path) -> None:
    cfg = {**CONFIG_PRUEBA, "googleAds": ""}
    salida = _puras(
        tmp_path, {"config": cfg, "guardados": [], "botones": [], "debe": [], "busqueda": ""}
    )
    assert salida["config"]["ads"] == ""
    assert salida["config"]["adsConversion"] is None


def test_decision_guardada(tmp_path: Path) -> None:
    salida = _puras(
        tmp_path,
        {
            "config": {},
            "guardados": ["si", "no", None, "otra-cosa"],
            "botones": [],
            "debe": [],
            "busqueda": "",
        },
    )
    assert salida["decisiones"] == ["cargar", "sin_medicion", "mostrar_aviso", "mostrar_aviso"]


def test_valor_del_boton_solo_si_acepta(tmp_path: Path) -> None:
    salida = _puras(
        tmp_path,
        {
            "config": {},
            "guardados": [],
            "botones": ["si", "no", None, "SI"],
            "debe": [],
            "busqueda": "",
        },
    )
    assert salida["boton"] == ["si", "no", "no", "no"]


def test_debe_medir_solo_con_etiquetas_y_dominio_permitido(tmp_path: Path) -> None:
    sin_etiquetas = {"ga4": "", "pixel": "", "ads": "", "gtm": "", "dominios": ["madypack.com.ar"]}
    casos = [
        (CONFIG_PRUEBA, "madypack.com.ar", ""),
        (CONFIG_PRUEBA, "www.madypack.com.ar", ""),
        (CONFIG_PRUEBA, "otro.com", ""),
        (CONFIG_PRUEBA, "otro.com", "?probar-medicion=1"),
        (sin_etiquetas, "madypack.com.ar", ""),
    ]
    salida = _puras(
        tmp_path, {"config": {}, "guardados": [], "botones": [], "debe": casos, "busqueda": ""}
    )
    assert salida["debe"] == [True, True, False, True, False]


def test_prueba_forzada_exige_el_parametro_exacto(tmp_path: Path) -> None:
    salida = _puras(
        tmp_path,
        {
            "config": {},
            "guardados": [],
            "botones": [],
            "debe": [],
            "busqueda": "?probar-medicion=1",
        },
    )
    assert salida["forzada"] is True
    no = _puras(
        tmp_path,
        {
            "config": {},
            "guardados": [],
            "botones": [],
            "debe": [],
            "busqueda": "?probar-medicion=10",
        },
    )
    assert no["forzada"] is False


# --- Comportamiento de medicion.js con un DOM mínimo ---------------------------------------------


def test_sin_decision_no_se_crea_ningun_script_de_medicion(tmp_path: Path) -> None:
    resultado = _ejecutar_medicion(tmp_path, valor=None)
    assert resultado["scripts"] == []
    assert resultado["gtag"] == "undefined"
    assert resultado["fbq"] == "undefined"
    assert resultado["dataLayer"] == "undefined"


def test_rechazo_guardado_no_carga_nada(tmp_path: Path) -> None:
    resultado = _ejecutar_medicion(tmp_path, valor="no")
    assert resultado["scripts"] == []
    assert resultado["gtag"] == "undefined"
    assert resultado["fbq"] == "undefined"
    assert resultado["dataLayer"] == "undefined"


def test_sin_consentimiento_ningun_valor_invalido_carga_nada(tmp_path: Path) -> None:
    resultado = _ejecutar_medicion(tmp_path, valor="tal-vez")
    assert resultado["scripts"] == []
    assert resultado["gtag"] == "undefined"


def test_consent_mode_denegado_por_defecto_y_concedido_antes_de_los_scripts(
    tmp_path: Path,
) -> None:
    resultado = _ejecutar_medicion(tmp_path, valor="si")
    primero, segundo = resultado["consentAlCargar"][:2]
    assert primero[:2] == ["consent", "default"]
    assert primero[2] == {
        "ad_storage": "denied",
        "ad_user_data": "denied",
        "ad_personalization": "denied",
        "analytics_storage": "denied",
        "wait_for_update": 500,
    }
    assert segundo[:2] == ["consent", "update"]
    assert all(valor == "granted" for valor in segundo[2].values())


def test_con_consentimiento_se_cargan_las_etiquetas(tmp_path: Path) -> None:
    # Control positivo: sin esto, el caso "sin consentimiento" podría pasar por un error.
    resultado = _ejecutar_medicion(tmp_path, valor="si")
    fuentes = " ".join(resultado["scripts"])
    assert "googletagmanager.com/gtm.js?id=GTM-WGDHKRW8" in fuentes
    assert "googletagmanager.com/gtag/js?id=G-ZTLJP9L1W3" in fuentes
    assert resultado["gtag"] == "function"
    assert resultado["dataLayer"] == "object"


def test_consentimiento_fuera_del_dominio_no_carga_nada(tmp_path: Path) -> None:
    resultado = _ejecutar_medicion(tmp_path, valor="si", host="otro.com")
    assert resultado["scripts"] == []
    assert resultado["gtag"] == "undefined"


def test_sin_consentimiento_mpTrack_es_un_no_op(tmp_path: Path) -> None:
    resultado = _ejecutar_medicion(tmp_path, valor=None)
    assert resultado["mpTrack"] == "function"
