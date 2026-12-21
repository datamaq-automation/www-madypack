# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/deploy/test_lastmod_paginas.py
"""LASTMOD del paquete cubre las páginas internas publicadas: su lastmod llega al sitemap."""

from __future__ import annotations

import shutil
import subprocess
import tarfile
from pathlib import Path

from src.domain.cotizaciones.value_objects import HEADER_NOINDEX, META_NOINDEX
from src.infrastructure.cli.indexacion import generar

RAIZ = Path(__file__).resolve().parents[2]
ENV_GIT = {
    "GIT_AUTHOR_NAME": "prueba",
    "GIT_AUTHOR_EMAIL": "prueba@example.test",
    "GIT_COMMITTER_NAME": "prueba",
    "GIT_COMMITTER_EMAIL": "prueba@example.test",
}


def _git(repo: Path, fecha: str, *args: str) -> None:
    subprocess.run(
        ["git", *args],
        cwd=repo,
        check=True,
        capture_output=True,
        env={
            **ENV_GIT,
            "GIT_AUTHOR_DATE": fecha,
            "GIT_COMMITTER_DATE": fecha,
            "PATH": "/usr/bin:/bin",
        },
    )


def _repo_minimo(repo: Path) -> None:
    """Lo mínimo que exige empaquetar.sh: estáticos, instalador y páginas de public/."""
    (repo / "scripts").mkdir(parents=True)
    shutil.copy(RAIZ / "scripts" / "empaquetar.sh", repo / "scripts" / "empaquetar.sh")
    (repo / "static" / "css").mkdir(parents=True)
    (repo / "static" / "css" / "inicio.css").write_text("/* css */\n", encoding="utf-8")
    (repo / "static" / "css" / "componentes.css").write_text("/* css */\n", encoding="utf-8")
    (repo / "static" / "js" / "asistente").mkdir(parents=True)
    (repo / "static" / "js" / "asistente" / "asistente.js").write_text("// js\n", encoding="utf-8")
    (repo / "deploy").mkdir()
    (repo / "deploy" / "instalar.sh").write_text("#!/bin/sh\n", encoding="utf-8")
    (repo / "public").mkdir()
    (repo / "public" / ".htaccess").write_text(HEADER_NOINDEX + "\n", encoding="utf-8")
    for nombre in ("index.html", "politica-de-privacidad.html"):
        (repo / "public" / nombre).write_text(f"<head>{META_NOINDEX}</head>\n", encoding="utf-8")


def test_la_pagina_interna_publicada_tiene_su_lastmod_en_el_sitemap(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "2026-01-10T10:00:00", "init", "-q")
    _repo_minimo(repo)
    pagina = repo / "public" / "bolsas-de-prueba.html"
    pagina.write_text(f"<head>{META_NOINDEX}</head>\n", encoding="utf-8")
    _git(repo, "2026-01-10T10:00:00", "add", "-A")
    _git(repo, "2026-01-10T10:00:00", "commit", "-q", "-m", "base")
    # Se publica la página en un commit posterior: ese es su lastmod real.
    pagina.write_text(
        f'<head>{META_NOINDEX}<meta name="tipo-pagina" content="interna"></head>\n',
        encoding="utf-8",
    )
    _git(repo, "2026-03-05T09:00:00", "add", "-A")
    _git(repo, "2026-03-05T09:00:00", "commit", "-q", "-m", "publica la página de prueba")

    salida = tmp_path / "salida"
    salida.mkdir()
    subprocess.run(
        ["bash", str(repo / "scripts" / "empaquetar.sh"), "HEAD", "--salida", str(salida)],
        cwd=repo,
        check=True,
        capture_output=True,
        text=True,
        timeout=120,
    )
    paquete = next(salida.glob("madypack-backend-*.tar.gz"))
    release = tmp_path / "release"
    release.mkdir()
    with tarfile.open(paquete) as tar:
        tar.extractall(release, filter="data")

    lastmod = (release / "LASTMOD").read_text(encoding="utf-8")
    assert "bolsas-de-prueba.html 2026-03-05" in lastmod
    assert "index.html 2026-01-10" in lastmod

    frontend = release / "public"
    generar(frontend, indexable=True)
    sitemap = (frontend / "sitemap.xml").read_text(encoding="utf-8")
    assert (
        "<loc>https://madypack.com.ar/bolsas-de-prueba.html</loc>\n"
        "    <lastmod>2026-03-05</lastmod>" in sitemap
    )
