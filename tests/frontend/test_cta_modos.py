# SPDX-License-Identifier: AGPL-3.0-or-later
"""Portada según el modo del CTA (#124): réplica unificada, solo cambia el botón flotante."""

from __future__ import annotations

import hashlib
import re
import shutil
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
INDEX = RAIZ / "public" / "index.html"
# SHA-256 de la portada «original» tras unificar la portada y retirar #escribinos (#124).
# Se actualizó al extraer tokens.css y al tomar los límites del pedido de data/catalogo.yaml.
HUELLA_ORIGINAL = "ed4bf0664d4a6633452e542e5ccee78aeee7c3a410b04b68f6e0defba00de8a3"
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


def test_original_conserva_huella_esperada(tmp_path: Path) -> None:
    html = _resolver("original", tmp_path).encode("utf-8")
    assert hashlib.sha256(html).hexdigest() == HUELLA_ORIGINAL


@pytest.mark.parametrize("modo", ["original", "filtro"])
def test_no_quedan_marcas_ni_bloques_del_otro_modo(modo: str, tmp_path: Path) -> None:
    assert "mp-cta" not in _resolver(modo, tmp_path)


@pytest.mark.parametrize("modo", ["original", "filtro"])
def test_ambos_modos_eliminaron_escribinos_y_sdk_externo(modo: str, tmp_path: Path) -> None:
    html = _resolver(modo, tmp_path)
    for marca in ('id="escribinos"', "/api/consultas", "escribinos.css", "widget/arranque.js"):
        assert marca not in html
    assert not (RAIZ / "static" / "css" / "escribinos.css").exists()
    assert not (RAIZ / "static" / "js" / "widget" / "arranque.js").exists()


@pytest.mark.parametrize("modo", ["original", "filtro"])
def test_ambos_modos_comparten_hero_catalogo_y_formulario(modo: str, tmp_path: Path) -> None:
    html = _resolver(modo, tmp_path)
    assert "Cotizá tu pedido" in html and "Ver productos" in html
    assert 'id="cotizar" aria-labelledby="mp-cotizar-title">' in html
    assert html.count('class="mp-card" href="#cotizar"') == 5
    assert "WhatsApp: +54" in html


def test_original_tiene_whatsapp_flotante_y_filtro_tiene_asistente(tmp_path: Path) -> None:
    original = _resolver("original", tmp_path)
    assert "mp-wa-float" in original
    assert "mp-asistente" not in original
    # El import map lista todos los módulos de static/js, pero solo se carga lo que la página usa.
    assert 'src="assets/js/asistente/' not in original
    assert "assets/css/asistente.css" not in original

    filtro = _resolver("filtro", tmp_path)
    assert "mp-wa-float" not in filtro
    assert 'id="mp-asistente"' in filtro and 'data-habilitado="true"' in filtro
    assert "assets/js/asistente/asistente.js" in filtro and "assets/css/asistente.css" in filtro
    assert "mp-asistente" not in (RAIZ / "static" / "css" / "estilos.css").read_text()


@pytest.mark.parametrize("modo", ["original", "filtro"])
def test_ningun_id_se_repite_en_la_portada_resuelta(modo: str, tmp_path: Path) -> None:
    ids = re.findall(r'\sid="([^"]+)"', _resolver(modo, tmp_path))
    repetidos = sorted({i for i in ids if ids.count(i) > 1})
    assert repetidos == [], f"ids repetidos en el modo {modo}: {repetidos}"


def test_ningun_archivo_del_frontend_menciona_mp_cta_salvo_el_html_con_bloques() -> None:
    """El criterio estricto del instalador (sin `mp-cta` en lo publicado) vale para todo tipo de
    archivo: los comentarios de CSS y JS no usan la marca, solo los bloques de index.html."""
    frontend = RAIZ / "public"
    con_marca = [
        str(p.relative_to(frontend))
        for p in frontend.rglob("*")
        if p.is_file()
        and p.suffix in {".html", ".js", ".css", ".svg"}
        and "mp-cta" in p.read_text(encoding="utf-8")
    ]
    assert con_marca == ["index.html"]
