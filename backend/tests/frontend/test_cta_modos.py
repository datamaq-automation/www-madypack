# SPDX-License-Identifier: AGPL-3.0-or-later
"""Portada según el filtro del CTA (#474): con false es la de antes; con true trae lo nuevo.

El HTML se resuelve con el mismo programa awk que usa deploy/instalar.sh (se extrae del script),
así que lo que se prueba es lo que se instala.
"""

from __future__ import annotations

import hashlib
import re
import shutil
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[3]
INDEX = RAIZ / "frontend" / "index.html"
# SHA-256 de la portada «original». Cambió por el fix de #631 (generate_lead solo con cotización
# guardada); ver test_conversion_cotizacion.py.
HUELLA_ORIGINAL = "f2c6d5d322f88b51153a630ea94f0d6b142991dd7a2f557286942897313936d3"
INSTALAR = RAIZ / "deploy" / "instalar.sh"

pytestmark = pytest.mark.skipif(shutil.which("awk") is None, reason="awk no está instalado")


def _resolver(modo: str, tmp_path: Path, archivo: Path = INDEX) -> str:
    programa = re.search(
        r"awk -v modo=\"\$cta_modo\" '(.*?)' \"\$archivo\"", INSTALAR.read_text(), re.S
    )
    assert programa, "no se encontró el programa awk en instalar.sh"
    awk = tmp_path / "bloques.awk"
    awk.write_text(programa.group(1), encoding="utf-8")
    salida = subprocess.run(
        ["awk", "-v", f"modo={modo}", "-f", str(awk), str(archivo)],
        capture_output=True,
        check=True,
        timeout=30,
    )
    return salida.stdout.decode("utf-8")


def test_original_es_identico_a_la_portada_de_antes(tmp_path: Path) -> None:
    """Regla del dueño (06/12/2026): con MADY_CTA_FILTRO=false la portada no cambia ni un byte."""
    html = _resolver("original", tmp_path).encode("utf-8")
    assert hashlib.sha256(html).hexdigest() == HUELLA_ORIGINAL


@pytest.mark.parametrize("modo", ["original", "filtro"])
def test_no_quedan_marcas_ni_bloques_del_otro_modo(modo: str, tmp_path: Path) -> None:
    assert "mp-cta" not in _resolver(modo, tmp_path)


def test_original_no_trae_nada_del_modo_filtro(tmp_path: Path) -> None:
    html = _resolver("original", tmp_path)
    for marca in ('id="escribinos"', "Cotizá online", "/api/consultas", "escribinos.css"):
        assert marca not in html


def test_filtro_cambia_botones_y_no_muestra_el_whatsapp(tmp_path: Path) -> None:
    html = _resolver("filtro", tmp_path)
    assert "data-abre-asistente>Cotizá online<" in html and 'href="#escribinos">Escribinos<' in html
    assert "Ver productos" not in html and "Cotizá tu pedido" not in html
    assert (
        "js-whatsapp" not in html and "mp-wa-float" not in html and "api.whatsapp.com" not in html
    )
    assert "WhatsApp: +54" not in html
    assert "querySelector('.js-whatsapp')" not in html
    assert "assets/css/escribinos.css" in html


def test_filtro_trae_el_formulario_con_los_campos_del_backend(tmp_path: Path) -> None:
    html = _resolver("filtro", tmp_path)
    seccion = re.search(r'<section class="mp-escribinos".*?</section>', html, re.S)
    assert seccion
    assert (
        '<form class="mp-escribinos__form" action="/api/consultas" method="post">'
        in seccion.group(0)
    )
    assert set(re.findall(r'name="([^"]+)"', seccion.group(0))) == {
        "nombre",
        "empresa",
        "email",
        "celular",
        "tipo_bolsa",
        "cantidad_aprox",
        "mensaje",
        "web",
    }


def test_el_css_del_filtro_va_aparte_y_estilos_no_cambia() -> None:
    assert (RAIZ / "frontend" / "assets" / "css" / "escribinos.css").is_file()
    assert "mp-escribinos" not in (RAIZ / "frontend" / "assets" / "css" / "estilos.css").read_text()


def test_el_asistente_solo_esta_en_filtro_y_apagado_y_su_css_va_aparte(tmp_path: Path) -> None:
    original = _resolver("original", tmp_path)
    assert "mp-asistente" not in original and "asistente.js" not in original
    assert "asistente.css" not in original
    filtro = _resolver("filtro", tmp_path)
    assert 'id="mp-asistente"' in filtro and 'data-habilitado="false"' in filtro
    assert "assets/js/asistente/asistente.js" in filtro and "assets/css/asistente.css" in filtro
    assert "mp-asistente" not in (RAIZ / "frontend" / "assets" / "css" / "estilos.css").read_text()


def test_filtro_oculta_el_formulario_de_cotizacion_y_ningun_enlace_va_a_el(tmp_path: Path) -> None:
    """Dueño, 06/12/2026, opción A: con el filtro «Escribinos» es el único formulario."""
    html = _resolver("filtro", tmp_path)
    assert 'id="cotizar" aria-labelledby="mp-cotizar-title" hidden>' in html
    assert 'href="#cotizar"' not in html
    assert html.count('class="mp-card" href="#escribinos"') == 5
    assert "var seccion = " not in html
    css = (RAIZ / "frontend" / "assets" / "css" / "escribinos.css").read_text(encoding="utf-8")
    assert ".mp-quote-form[hidden] { display: none; }" in css


def test_original_conserva_el_formulario_y_sus_enlaces(tmp_path: Path) -> None:
    html = _resolver("original", tmp_path)
    assert 'id="cotizar" aria-labelledby="mp-cotizar-title">' in html
    assert html.count('class="mp-card" href="#cotizar"') == 5
    assert "data-abre-asistente" not in html


def test_escribinos_aparece_una_sola_vez_en_modo_filtro_y_ninguna_en_original(
    tmp_path: Path,
) -> None:
    filtro = _resolver("filtro", tmp_path)
    assert filtro.count('id="mp-escribinos-title"') == 1
    assert filtro.count('id="escribinos"') == 1
    original = _resolver("original", tmp_path)
    assert 'id="mp-escribinos-title"' not in original and 'id="escribinos"' not in original


@pytest.mark.parametrize("modo", ["original", "filtro"])
def test_ningun_id_se_repite_en_la_portada_resuelta(modo: str, tmp_path: Path) -> None:
    """Ids duplicados rompen la accesibilidad y los enlaces internos (#escribinos)."""
    ids = re.findall(r'\sid="([^"]+)"', _resolver(modo, tmp_path))
    repetidos = sorted({i for i in ids if ids.count(i) > 1})
    assert repetidos == [], f"ids repetidos en el modo {modo}: {repetidos}"


def test_ningun_archivo_del_frontend_menciona_mp_cta_salvo_el_html_con_bloques() -> None:
    """El criterio estricto del instalador (sin `mp-cta` en lo publicado) vale para todo tipo de
    archivo: los comentarios de CSS y JS no usan la marca, solo los bloques de index.html."""
    frontend = RAIZ / "frontend"
    con_marca = [
        str(p.relative_to(frontend))
        for p in frontend.rglob("*")
        if p.is_file()
        and p.suffix in {".css", ".js", ".html", ".xml", ".txt", ".json", ".webmanifest"}
        and "mp-cta" in p.read_text(encoding="utf-8", errors="ignore")
    ]
    assert con_marca == ["index.html"]
