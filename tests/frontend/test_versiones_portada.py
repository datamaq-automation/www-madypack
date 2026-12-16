# SPDX-License-Identifier: AGPL-3.0-or-later
"""La portada versiona todo asset local de JS y CSS con ?v=__VERSION__, y los módulos que importa
medicion.js también. Sin esto, el borde (Cloudflare) puede servir una copia vieja de la medición
durante horas: lo vio el DevOps en producción el 09/11 (medicion-config.js con max-age=14400).
Los módulos ES no heredan el ?v del script que los importa: el import map lo resuelve."""

from __future__ import annotations

import json
import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
FRONTEND = RAIZ / "public"
INDEX = (FRONTEND / "index.html").read_text(encoding="utf-8")
MEDICION = (RAIZ / "static" / "js" / "medicion" / "medicion.js").read_text(encoding="utf-8")
RECURSO_LOCAL = re.compile(r'(?:href|src)="(assets/[^"]+\.(?:css|js))(\?[^"]*)?"')


def test_todo_js_y_css_local_de_la_portada_lleva_la_version() -> None:
    sin_version = [
        ruta for ruta, query in RECURSO_LOCAL.findall(INDEX) if query != "?v=__VERSION__"
    ]
    assert sin_version == [], f"recursos sin ?v=__VERSION__: {sin_version}"


def test_import_map_lleva_consentimiento_a_la_version_del_commit() -> None:
    bloque = re.search(r'<script type="importmap">(.*?)</script>', INDEX, flags=re.DOTALL)
    assert bloque, "falta el import map de consentimiento.js"
    mapa = json.loads(bloque.group(1))["imports"]
    esperados = [
        "/assets/js/medicion/consentimiento.js",
        "/assets/js/medicion/valor.js",
        "/assets/js/medicion/depuracion.js",
        "/assets/js/cotizacion/dominio.js",
        "/assets/js/cotizacion/lineas.js",
        "/assets/js/cotizacion/formulario.js",
        "/assets/js/cotizacion/validacion.js",
        "/assets/js/cotizacion/vista.js",
        "/assets/js/cotizacion/verificacion.js",
        "/assets/js/cotizacion/envio.js",
        "/assets/js/cotizacion/arranque.js",
        "/assets/js/sitio/tema.js",
        "/assets/js/sitio/menu.js",
        "/assets/js/opiniones/dominio.js",
        "/assets/js/opiniones/opiniones.js",
    ]
    assert mapa == {ruta: ruta + "?v=__VERSION__" for ruta in esperados}


def test_import_map_va_antes_de_los_modulos() -> None:
    posicion_mapa = INDEX.index('<script type="importmap">')
    posicion_modulo = INDEX.index('<script type="module"')
    assert posicion_mapa < posicion_modulo


def test_medicion_importa_consentimiento_con_la_ruta_que_mapea_el_import_map() -> None:
    # El import map usa la ruta absoluta: medicion.js debe seguir importando ./consentimiento.js.
    assert "from './consentimiento.js';" in MEDICION
