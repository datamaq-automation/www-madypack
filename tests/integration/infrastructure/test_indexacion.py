# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/infrastructure/test_indexacion.py
from __future__ import annotations

import re
import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from src.domain.cotizaciones.value_objects import RUTAS_PUBLICAS
from src.infrastructure.cli.indexacion import generar, leer_indexable, main
from src.infrastructure.fastapi.app import crear_app
from src.infrastructure.settings.config import RAIZ_REPO, Ajustes

from tests.unit.application.fakes import RelojFijo


@pytest.fixture
def frontend(tmp_path: Path) -> Path:
    copia = tmp_path / "public"
    shutil.copytree(RAIZ_REPO / "public", copia)
    return copia


def _leer(ruta: Path) -> str:
    return ruta.read_text(encoding="utf-8")


def _sin_meta_robots(texto: str) -> str:
    return re.sub(r'<meta name="robots"[^>]*>', "", texto)


def test_con_false_queda_noindex_como_hoy(frontend: Path) -> None:
    generar(frontend, indexable=False)
    robots = _leer(frontend / "robots.txt")
    assert robots == "User-agent: *\nDisallow: /\n"
    assert "Sitemap:" not in robots
    assert not (frontend / "sitemap.xml").exists()
    assert 'name="robots" content="noindex, nofollow"' in _leer(frontend / "index.html")
    assert 'name="robots" content="noindex, nofollow"' in _leer(
        frontend / "politica-de-privacidad.html"
    )
    assert 'Header always set X-Robots-Tag "noindex, nofollow"' in _leer(frontend / ".htaccess")


def test_con_true_queda_indexable(frontend: Path) -> None:
    generar(frontend, indexable=True)
    robots = _leer(frontend / "robots.txt")
    assert robots.startswith("User-agent: *\nAllow: /\n")
    assert "Sitemap: https://madypack.com.ar/sitemap.xml" in robots
    assert (frontend / "sitemap.xml").is_file()
    assert "User-agent: GPTBot\nDisallow: /" in robots
    assert "User-agent: CCBot\nDisallow: /" in robots
    assert "noindex" not in _leer(frontend / "index.html")
    assert "noindex" not in _leer(frontend / "politica-de-privacidad.html")
    assert "X-Robots-Tag" not in _leer(frontend / ".htaccess")


def test_con_true_conserva_la_etiqueta_indexable_de_la_portada(frontend: Path) -> None:
    original = 'content="index, follow, max-image-preview:large"'
    assert original in _leer(frontend / "index.html")
    generar(frontend, indexable=True)
    assert original in _leer(frontend / "index.html")
    assert 'content="index, follow"' in _leer(frontend / "politica-de-privacidad.html")


def test_con_true_sitemap_lista_las_rutas_con_base_publica(frontend: Path) -> None:
    generar(frontend, indexable=True)
    sitemap = _leer(frontend / "sitemap.xml")
    assert sitemap.count("<loc>") == len(RUTAS_PUBLICAS) == 2
    for ruta in RUTAS_PUBLICAS:
        assert f"<loc>https://madypack.com.ar{ruta}</loc>" in sitemap


def test_con_false_no_hay_sitemap_en_la_salida(frontend: Path) -> None:
    generar(frontend, indexable=False)
    assert not (frontend / "sitemap.xml").exists()
    assert "Sitemap:" not in _leer(frontend / "robots.txt")


def test_sin_cabecera_noindex_falla_en_vez_de_adivinar(frontend: Path) -> None:
    generar(frontend, indexable=True)
    with pytest.raises(ValueError, match="falta la cabecera noindex"):
        generar(frontend, indexable=True)


def test_sin_etiqueta_robots_falla_en_vez_de_adivinar(frontend: Path) -> None:
    pagina = frontend / "index.html"
    pagina.write_text(_sin_meta_robots(_leer(pagina)), encoding="utf-8")
    with pytest.raises(ValueError, match="meta robots"):
        generar(frontend, indexable=False)


def test_cada_ruta_del_sitemap_responde_200_en_el_frontend_generado(frontend: Path) -> None:
    generar(frontend, indexable=True)
    ajustes = Ajustes(  # type: ignore[call-arg]
        _env_file=None,
        entorno="dev",
        ruta_base_datos=frontend.parent / "datos" / "test.db",
        ruta_frontend=frontend,
        secreto_ip=SecretStr("secreto-de-prueba-de-sesenta-caracteres-aaaaaaaaaaaaaaaaaaaaaa"),
        servir_frontend=True,
    )
    cliente = TestClient(crear_app(ajustes, reloj=RelojFijo()))
    for ruta in RUTAS_PUBLICAS:
        assert cliente.get(ruta).status_code == 200, ruta


def test_cli_lee_indexable_del_entorno(frontend: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("INDEXABLE", "true")
    assert main([str(frontend)]) == 0
    assert "Allow: /" in _leer(frontend / "robots.txt")


def test_cli_sin_variable_usa_false(frontend: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("INDEXABLE", raising=False)
    assert main([str(frontend)]) == 0
    assert _leer(frontend / "robots.txt") == "User-agent: *\nDisallow: /\n"


def test_cli_sin_argumento_devuelve_error() -> None:
    assert main([]) == 2


def test_variable_invalida_falla(frontend: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("INDEXABLE", "si")
    assert main([str(frontend)]) == 1
    assert "noindex" not in _leer(frontend / "index.html")


def test_leer_indexable_acepta_solo_true_false_o_vacio() -> None:
    assert leer_indexable({"INDEXABLE": "TRUE"}) is True
    assert leer_indexable({"INDEXABLE": " false "}) is False
    assert leer_indexable({"INDEXABLE": ""}) is False
    assert leer_indexable({}) is False
    with pytest.raises(ValueError):
        leer_indexable({"INDEXABLE": "1"})


def test_con_lastmod_en_el_release_el_sitemap_lleva_las_fechas_reales(tmp_path: Path) -> None:
    raiz = tmp_path / "release"
    destino = raiz / "public"
    shutil.copytree(RAIZ_REPO / "public", destino)
    (raiz / "LASTMOD").write_text(
        "index.html 2026-11-26\npolitica-de-privacidad.html 2026-11-14\n", encoding="utf-8"
    )
    generar(destino, indexable=True)
    sitemap = _leer(destino / "sitemap.xml")
    assert "<lastmod>2026-11-26</lastmod>" in sitemap
    assert "<lastmod>2026-11-14</lastmod>" in sitemap


def test_sin_lastmod_en_el_release_el_sitemap_no_lleva_fechas(frontend: Path) -> None:
    generar(frontend, indexable=True)
    assert "lastmod" not in _leer(frontend / "sitemap.xml")
