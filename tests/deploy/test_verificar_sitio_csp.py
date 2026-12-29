# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/deploy/test_verificar_sitio_csp.py
"""CSP y scripts en línea en scripts/verificar-sitio.sh, con un curl simulado (sin red).

El sitio simulado está sano en todo lo demás: el código de salida depende solo de la CSP.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest
from src.infrastructure.cli.csp_importmap import hashes_del_html

RAIZ = Path(__file__).resolve().parents[2]
SCRIPT = RAIZ / "scripts" / "verificar-sitio.sh"
BASE = "https://sitio.test"
PORTADA = """<html><head><script>document.documentElement.dataset.tema = 'claro';</script>
<script type="importmap">{"imports":{"/a.js":"/a.js?v=abc"}}</script></head>
<body><form action="/api/cotizaciones"></form></body></html>
"""
TEMA, IMPORT_MAP = hashes_del_html(PORTADA)
PLANTILLA = (RAIZ / "deploy/csp-report-only.tmpl").read_text(encoding="utf-8").split('"')[1]
COMPLETA = PLANTILLA.replace("__HASHES_IMPORTMAP__", f"'{TEMA}' '{IMPORT_MAP}'")
VIEJA = PLANTILLA.replace("__HASHES_IMPORTMAP__", f"'{TEMA}' 'sha256-deOtroRelease='")
INFORME = "Content-Security-Policy-Report-Only"
OBLIGATORIA = "Content-Security-Policy"

CURL = r"""#!/bin/bash
url="${!#}"; ruta="${url#https://sitio.test}"
case " $* " in
  *" -I "*) cat "$SITIO/cabeceras"; exit 0 ;;
  *" -w "*) ;;
  *)
    case "$ruta" in
      /) cat "$SITIO/portada" ;;
      /robots.txt) printf 'Allow: /\nSitemap: https://sitio.test/sitemap.xml\n' ;;
      /assets/js/formulario-config.js) echo "ctaFiltro: 'false'" ;;
    esac
    exit 0 ;;
esac
consulta=""; case "$ruta" in *\?*) consulta="?${ruta#*\?}" ;; esac
a() { printf '301|https://sitio.test%s' "$1"; exit 0; }
case "$ruta" in
  /api/health) printf '403|' ;;
  /gracias/|/agradecimiento/|/terminos-y-condiciones/|/checkout/|/mi-cuenta/) printf '410|' ;;
  /prize123|/wp-json/x|/feed/|/site/otra/|*.php) printf '410|' ;;
  /quienes-somos/|/site/quienes-somos/|/nosotros/) a / ;;
  /contacto/*) a "/$consulta#contacto" ;;
  /cotizacion/*) a "/$consulta#cotizar" ;;
  /politica-de-privacidad/) a /politica-de-privacidad.html ;;
  /productos/*|/product-category/*|/tienda/) a "/$consulta#catalogo" ;;
  https://www.sitio.test/*) a "${ruta#https://www.sitio.test}" ;;
  *) printf '200|' ;;
esac
"""


def _verificar(
    tmp_path: Path, *cabeceras: str, portada: str = PORTADA, opciones: tuple[str, ...] = ()
) -> tuple[int, list[str], str]:
    """Código de salida, líneas de la sección de CSP y resumen final."""
    binarios = tmp_path / "bin"
    binarios.mkdir()
    curl = binarios / "curl"
    curl.write_text(CURL, encoding="utf-8")
    curl.chmod(0o755)
    (tmp_path / "portada").write_text(portada, encoding="utf-8")
    (tmp_path / "cabeceras").write_bytes(
        "".join(f"{linea}\r\n" for linea in ("HTTP/2 200", *cabeceras, "")).encode()
    )
    corrida = subprocess.run(
        ["bash", str(SCRIPT), BASE, "--produccion", *opciones],
        capture_output=True,
        text=True,
        check=False,
        env={**os.environ, "PATH": f"{binarios}:{os.environ['PATH']}", "SITIO": str(tmp_path)},
    )
    assert "-- CSP y scripts en línea\n" in corrida.stdout, corrida.stdout + corrida.stderr
    seccion, _, resumen = corrida.stdout.split("-- CSP y scripts en línea\n")[1].partition("\n\n")
    return corrida.returncode, seccion.splitlines(), resumen


@pytest.mark.parametrize("nombre", [INFORME, OBLIGATORIA, OBLIGATORIA.lower()])
def test_si_la_cabecera_tiene_los_hashes_esta_bien(tmp_path: Path, nombre: str) -> None:
    codigo, lineas, resumen = _verificar(tmp_path, f"{nombre}: {COMPLETA}")
    assert codigo == 0 and "0 con falla" in resumen
    assert len(lineas) == 1 and lineas[0].startswith("  ok ")


def test_en_solo_informe_avisa_sin_cambiar_el_resultado(tmp_path: Path) -> None:
    codigo, lineas, resumen = _verificar(tmp_path, f"{INFORME}: {VIEJA}")
    assert codigo == 0 and "0 con falla" in resumen
    assert len(lineas) == 1 and lineas[0].startswith("  info ")
    assert IMPORT_MAP in lineas[0] and TEMA not in lineas[0]


def test_en_obligatoria_es_una_falla(tmp_path: Path) -> None:
    codigo, lineas, resumen = _verificar(tmp_path, f"{OBLIGATORIA}: {VIEJA}")
    assert codigo == 1 and "1 con falla" in resumen
    assert len(lineas) == 1 and lineas[0].startswith("  FALLA ") and IMPORT_MAP in lineas[0]


def test_en_la_linea_base_una_obligatoria_vieja_no_frena_el_despliegue(tmp_path: Path) -> None:
    codigo, lineas, resumen = _verificar(
        tmp_path, f"{OBLIGATORIA}: {VIEJA}", opciones=("--linea-base",)
    )
    assert codigo == 0 and "0 con falla" in resumen
    assert len(lineas) == 1 and lineas[0].startswith("  info ") and IMPORT_MAP in lineas[0]


def test_la_linea_base_no_perdona_una_portada_sin_scripts(tmp_path: Path) -> None:
    codigo, lineas, _ = _verificar(
        tmp_path,
        f"{OBLIGATORIA}: {COMPLETA}",
        portada='<html><body><form action="/api/cotizaciones"></form></body></html>',
        opciones=("--linea-base",),
    )
    assert codigo == 1 and lineas[0].startswith("  FALLA ")


def test_el_workflow_usa_la_linea_base_solo_antes_de_enviar() -> None:
    workflow = (RAIZ / ".github/workflows/desplegar-produccion.yml").read_text(encoding="utf-8")
    antes, _, despues = workflow.partition("- name: Enviar el paquete por stdin")
    assert antes.count("--produccion --linea-base\n") == 1
    assert "verificar-sitio.sh" in despues and "--linea-base" not in despues


def test_sin_cabecera_informa_y_no_falla(tmp_path: Path) -> None:
    codigo, lineas, resumen = _verificar(tmp_path)
    assert codigo == 0 and "0 con falla" in resumen
    assert len(lineas) == 1 and lineas[0].startswith("  info ") and "no manda CSP" in lineas[0]


def test_con_las_dos_cabeceras_cada_una_cuenta_por_separado(tmp_path: Path) -> None:
    codigo, lineas, _ = _verificar(tmp_path, f"{OBLIGATORIA}: {COMPLETA}", f"{INFORME}: {VIEJA}")
    assert codigo == 0
    assert [linea.split()[0] for linea in lineas] == ["ok", "info"]


@pytest.mark.parametrize(
    ("politica", "codigo_esperado"),
    [
        ("frame-ancestors 'none'", 0),  # no limita scripts
        ("script-src 'self' 'unsafe-inline'", 0),
        (f"script-src 'self' 'unsafe-inline' '{TEMA}'", 1),  # con un hash, 'unsafe-inline' no vale
        ("default-src 'self'", 1),
        (f"script-src 'self'; style-src '{TEMA}' '{IMPORT_MAP}'", 1),  # hash en otra directiva
    ],
)
def test_mira_la_directiva_que_decide_sobre_los_scripts(
    tmp_path: Path, politica: str, codigo_esperado: int
) -> None:
    codigo, _, _ = _verificar(tmp_path, f"{OBLIGATORIA}: {politica}")
    assert codigo == codigo_esperado


@pytest.mark.parametrize(("nombre", "marca"), [(INFORME, "info"), (OBLIGATORIA, "FALLA")])
def test_una_portada_sin_scripts_en_linea_no_se_da_por_buena(
    tmp_path: Path, nombre: str, marca: str
) -> None:
    sin_scripts = '<html><body><form action="/api/cotizaciones"></form></body></html>'
    codigo, lineas, _ = _verificar(tmp_path, f"{nombre}: {COMPLETA}", portada=sin_scripts)
    assert codigo == (1 if marca == "FALLA" else 0)
    assert len(lineas) == 1 and lineas[0].split()[0] == marca
    assert "no se pudieron calcular" in lineas[0]


@pytest.mark.parametrize(
    ("nombre", "marca", "codigo_esperado"), [(INFORME, "info", 0), (OBLIGATORIA, "FALLA", 1)]
)
def test_varias_politicas_en_una_cabecera_se_miran_todas(
    tmp_path: Path, nombre: str, marca: str, codigo_esperado: int
) -> None:
    codigo, lineas, _ = _verificar(tmp_path, f"{nombre}: {COMPLETA}, {VIEJA}")
    assert codigo == codigo_esperado
    assert [linea.split()[0] for linea in lineas] == ["ok", marca]


def test_avisa_si_la_politica_no_es_la_del_repo(tmp_path: Path) -> None:
    otra = f"script-src 'self' '{TEMA}' '{IMPORT_MAP}'"
    codigo, lineas, _ = _verificar(tmp_path, f"{INFORME}: {otra}")
    assert codigo == 0
    assert [linea.split()[0] for linea in lineas] == ["info", "ok"]
    assert "no es la de deploy/csp-report-only.tmpl" in lineas[0]


@pytest.mark.parametrize(
    ("cabeceras", "codigo_esperado"),
    [
        ((f"{OBLIGATORIA}: {COMPLETA}",), 0),
        ((f"{INFORME}: {COMPLETA}",), 1),
        ((f"{OBLIGATORIA}: ",), 1),
        ((), 1),
    ],
)
def test_cuando_es_obligatoria_se_exige_que_llegue_y_no_este_vacia(
    tmp_path: Path, cabeceras: tuple[str, ...], codigo_esperado: int
) -> None:
    codigo, _, _ = _verificar(tmp_path, *cabeceras, opciones=("--csp-obligatoria",))
    assert codigo == codigo_esperado
