# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/frontend/test_publicar_dev.py
"""./run.sh dev sirve una copia de public/ con los bloques mp-cta resueltos (tools/publicar_dev)."""

from __future__ import annotations

from pathlib import Path

import pytest
from tools import mp_cta
from tools import publicar_dev as herramienta

RAIZ = mp_cta.RAIZ
PUBLIC = RAIZ / "public"


@pytest.mark.parametrize(
    ("valor", "modo"),
    [(None, "directo"), ("", "directo"), ("true", "directo"), ("false", "asistido")],
)
def test_el_modo_sale_de_es_whatsapp(valor: str | None, modo: str) -> None:
    assert herramienta.modo_desde_es_whatsapp(valor) == modo


@pytest.mark.parametrize("valor", ["TRUE", "si", "1", " true"])
def test_un_es_whatsapp_invalido_aborta(valor: str) -> None:
    with pytest.raises(herramienta.ErrorPublicacion):
        herramienta.modo_desde_es_whatsapp(valor)


def test_lee_es_whatsapp_del_env_y_el_entorno_gana(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env = tmp_path / ".env"
    env.write_text("ENTORNO=dev\nES_WHATSAPP=false\n", encoding="utf-8")
    monkeypatch.delenv("ES_WHATSAPP", raising=False)
    assert herramienta.leer_es_whatsapp(env) == "false"
    monkeypatch.setenv("ES_WHATSAPP", "true")
    assert herramienta.leer_es_whatsapp(env) == "true"


def test_sin_env_ni_variable_el_modo_es_directo(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("ES_WHATSAPP", raising=False)
    valor = herramienta.leer_es_whatsapp(tmp_path / "no.env")
    assert herramienta.modo_desde_es_whatsapp(valor) == "directo"


@pytest.mark.parametrize("modo", ["directo", "asistido"])
def test_la_copia_de_dev_no_tiene_marcas_mp_cta(modo: str, tmp_path: Path) -> None:
    destino = tmp_path / "public-dev"
    paginas = herramienta.publicar(PUBLIC, destino, modo)
    assert paginas >= 1
    for html in destino.rglob("*.html"):
        assert "mp-cta" not in html.read_text(encoding="utf-8"), html.name


def test_los_dos_modos_se_distinguen_en_la_portada(tmp_path: Path) -> None:
    directo = tmp_path / "directo"
    asistido = tmp_path / "asistido"
    herramienta.publicar(PUBLIC, directo, "directo")
    herramienta.publicar(PUBLIC, asistido, "asistido")
    texto_directo = (directo / "index.html").read_text(encoding="utf-8")
    texto_asistido = (asistido / "index.html").read_text(encoding="utf-8")
    assert "mp-wa-float" in texto_directo
    assert "mp-wa-float" not in texto_asistido
    assert 'id="mp-asistente"' in texto_asistido
    assert texto_directo != texto_asistido


def test_publicar_no_modifica_public(tmp_path: Path) -> None:
    antes = (PUBLIC / "index.html").read_text(encoding="utf-8")
    herramienta.publicar(PUBLIC, tmp_path / "public-dev", "directo")
    assert (PUBLIC / "index.html").read_text(encoding="utf-8") == antes
    assert "mp-cta" in antes


def test_un_origen_inexistente_aborta(tmp_path: Path) -> None:
    with pytest.raises(herramienta.ErrorPublicacion):
        herramienta.publicar(tmp_path / "no-existe", tmp_path / "destino", "directo")


def test_reemplaza_version_por_commit_corto_sin_tocar_public(tmp_path: Path) -> None:
    destino = tmp_path / "public-dev"
    herramienta.publicar(PUBLIC, destino, "directo")
    esperada = herramienta.version_commit(RAIZ)
    assert len(esperada) == 7
    assert esperada != "__VERSION__"
    index_dev = (destino / "index.html").read_text(encoding="utf-8")
    assert "__VERSION__" not in index_dev
    assert f"?v={esperada}" in index_dev
    assert "__VERSION__" in (PUBLIC / "index.html").read_text(encoding="utf-8")


def test_version_commit_hace_fallback_a_dev_si_falla_git(tmp_path: Path) -> None:
    assert herramienta.version_commit(tmp_path) == "dev"
