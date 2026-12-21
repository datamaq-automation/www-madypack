# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/infrastructure/test_csp_importmap.py
"""Hash CSP del importmap: texto exacto del bloque, después de los reemplazos. Datos ficticios."""

import base64
import hashlib
from pathlib import Path

from src.infrastructure.cli.csp_importmap import (
    hash_del_importmap,
    hashes_del_frontend,
    hashes_del_html,
    main,
)

RAIZ = Path(__file__).resolve().parents[3]

IMPORTMAP = '{"imports":{"/a.js":"/a.js?v=ejemplo123"}}'
HTML = f'<html><head><script type="importmap">{IMPORTMAP}</script></head><body></body></html>'


def _sha256_b64(texto: str) -> str:
    return "sha256-" + base64.b64encode(hashlib.sha256(texto.encode()).digest()).decode()


def test_el_hash_es_el_del_texto_exacto_del_bloque() -> None:
    assert hash_del_importmap(HTML) == _sha256_b64(IMPORTMAP)


def test_el_espacio_sobrante_cambia_el_hash_porque_el_navegador_hashea_el_texto_tal_cual() -> None:
    con_espacio = HTML.replace(IMPORTMAP, f"\n  {IMPORTMAP}\n")
    assert hash_del_importmap(con_espacio) == _sha256_b64(f"\n  {IMPORTMAP}\n")
    assert hash_del_importmap(con_espacio) != hash_del_importmap(HTML)


def test_otra_version_del_importmap_da_otro_hash() -> None:
    otro = HTML.replace("ejemplo123", "ejemplo456")
    assert hash_del_importmap(otro) != hash_del_importmap(HTML)


def test_un_html_sin_importmap_no_tiene_hash() -> None:
    assert hash_del_importmap("<html><script>1</script></html>") is None


def test_recorre_el_frontend_y_solo_lista_los_html_con_importmap(tmp_path: Path) -> None:
    (tmp_path / "index.html").write_text(HTML, encoding="utf-8")
    (tmp_path / "404.html").write_text("<html></html>", encoding="utf-8")
    sub = tmp_path / "sub"
    sub.mkdir()
    (sub / "otra.html").write_text(HTML, encoding="utf-8")
    assert hashes_del_frontend(tmp_path) == [
        ("index.html", _sha256_b64(IMPORTMAP)),
        ("sub/otra.html", _sha256_b64(IMPORTMAP)),
    ]


def test_el_cli_escribe_el_archivo_y_sin_importmap_no_escribe_nada(tmp_path: Path) -> None:
    carpeta = tmp_path / "public"
    carpeta.mkdir()
    (carpeta / "index.html").write_text(HTML, encoding="utf-8")
    salida = tmp_path / "csp.txt"
    assert main([str(carpeta), str(salida)]) == 0
    assert salida.read_text(encoding="utf-8") == f"index.html\t{_sha256_b64(IMPORTMAP)}\n"

    vacio = tmp_path / "vacio"
    vacio.mkdir()
    (vacio / "x.html").write_text("<html></html>", encoding="utf-8")
    salida_vacia = tmp_path / "csp_vacio.txt"
    assert main([str(vacio), str(salida_vacia)]) == 0
    assert not salida_vacia.exists()


def test_el_cli_rechaza_argumentos_y_carpetas_inexistentes(tmp_path: Path) -> None:
    assert main([]) == 2
    assert main([str(tmp_path / "no-existe"), str(tmp_path / "s.txt")]) == 1


def test_hashes_del_html_incluye_inline_y_excluye_jsonld_y_externos() -> None:
    tema = "document.documentElement.setAttribute('data-theme', 'dark');"
    html = (
        "<html><head>"
        '<script type="application/ld+json">{"@type":"Organization"}</script>'
        f"<script>{tema}</script>"
        f'<script type="importmap">{IMPORTMAP}</script>'
        '<script src="assets/js/app.js"></script>'
        "</head></html>"
    )
    assert hashes_del_html(html) == [_sha256_b64(tema), _sha256_b64(IMPORTMAP)]


def test_public_solo_tiene_el_script_del_tema_y_el_importmap_en_linea() -> None:
    filas = hashes_del_frontend(RAIZ / "public")
    por_ruta: dict[str, list[str]] = {}
    for ruta, h in filas:
        por_ruta.setdefault(ruta, []).append(h)

    assert len(por_ruta["index.html"]) == 2
    assert len(por_ruta["404.html"]) == 1
    assert len(por_ruta["politica-de-privacidad.html"]) == 1
    assert por_ruta["404.html"] == por_ruta["politica-de-privacidad.html"]
    assert por_ruta["404.html"][0] in por_ruta["index.html"]
    index_html = (RAIZ / "public" / "index.html").read_text(encoding="utf-8")
    assert hash_del_importmap(index_html) in por_ruta["index.html"]
