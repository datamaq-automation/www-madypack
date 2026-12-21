# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/deploy/test_paquete_assets.py
"""El paquete del release trae los assets del sitio (public/assets/), y los caminos de empaquetado
usan scripts/empaquetar.sh. Sin esto, staging y producción salen con 404 en estilos y MadyBot.

Repo temporal armado acá, con valores ficticios. Sin red.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tarfile
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
EMPAQUETAR = RAIZ / "scripts" / "empaquetar.sh"
REQUERIDOS = (
    "public/assets/css/inicio.css",
    "public/assets/css/componentes.css",
    "public/assets/js/asistente/asistente.js",
)
FECHA = "1767225600 +0000"

pytestmark = pytest.mark.skipif(
    shutil.which("git") is None or shutil.which("tar") is None,
    reason="falta git o tar",
)


def _entorno(tmp: Path) -> dict[str, str]:
    return {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "HOME": str(tmp),
        "LANG": "C.UTF-8",
        "GIT_AUTHOR_NAME": "Equipo",
        "GIT_AUTHOR_EMAIL": "equipo@ejemplo.test",
        "GIT_COMMITTER_NAME": "Equipo",
        "GIT_COMMITTER_EMAIL": "equipo@ejemplo.test",
        "GIT_AUTHOR_DATE": FECHA,
        "GIT_COMMITTER_DATE": FECHA,
        "GIT_CONFIG_NOSYSTEM": "1",
    }


def _repo(tmp: Path, con_assets: bool = True) -> Path:
    repo = tmp / "repo"
    (repo / "scripts").mkdir(parents=True)
    shutil.copy(EMPAQUETAR, repo / "scripts" / "empaquetar.sh")
    (repo / "deploy").mkdir()
    (repo / "deploy" / "instalar.sh").write_text("#!/usr/bin/env bash\necho instalar\n")
    (repo / "public").mkdir()
    (repo / "public" / "index.html").write_text("<!doctype html>\n")
    (repo / "public" / "politica-de-privacidad.html").write_text("<!doctype html>\n")
    if con_assets:
        (repo / "static" / "css").mkdir(parents=True)
        (repo / "static" / "css" / "inicio.css").write_text("body{}\n")
        (repo / "static" / "css" / "componentes.css").write_text("body{}\n")
        (repo / "static" / "js" / "asistente").mkdir(parents=True)
        (repo / "static" / "js" / "asistente" / "asistente.js").write_text("export {};\n")
    env = _entorno(tmp)
    subprocess.run(["git", "init", "-q", "-b", "main", str(repo)], env=env, check=True)
    subprocess.run(["git", "-C", str(repo), "add", "-A"], env=env, check=True)
    subprocess.run(["git", "-C", str(repo), "commit", "-q", "-m", "base"], env=env, check=True)
    return repo


def _empaquetar(repo: Path, tmp: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", str(repo / "scripts" / "empaquetar.sh"), "HEAD", "--salida", str(tmp / "salida")],
        cwd=repo,
        env=_entorno(tmp),
        capture_output=True,
        text=True,
        check=False,
    )


def _miembros(tar_gz: Path) -> set[str]:
    with tarfile.open(tar_gz, "r:gz") as tar:
        return {m.name.removeprefix("./") for m in tar.getmembers() if m.isfile()}


def test_el_paquete_trae_los_assets_bajo_public(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    salida = _empaquetar(repo, tmp_path)
    assert salida.returncode == 0, salida.stderr
    tar_gz = next((tmp_path / "salida").glob("madypack-backend-*.tar.gz"))
    miembros = _miembros(tar_gz)
    for requerido in REQUERIDOS:
        assert requerido in miembros, requerido


def test_empaquetar_falla_si_faltan_los_assets(tmp_path: Path) -> None:
    repo = _repo(tmp_path, con_assets=False)
    salida = _empaquetar(repo, tmp_path)
    assert salida.returncode != 0
    assert "falta public/assets/css/inicio.css" in salida.stderr


@pytest.mark.parametrize(
    "workflow",
    [
        ".github/workflows/ci.yml",
        ".github/workflows/desplegar-staging.yml",
        ".github/workflows/desplegar-produccion.yml",
    ],
)
def test_el_workflow_arma_el_paquete_con_el_script_y_no_con_git_archive(workflow: str) -> None:
    texto = (RAIZ / workflow).read_text(encoding="utf-8")
    assert "scripts/empaquetar.sh" in texto
    assert "git archive" not in texto


def test_el_paquete_real_del_repo_trae_los_assets(tmp_path: Path) -> None:
    salida = subprocess.run(
        ["bash", str(EMPAQUETAR), "HEAD", "--permitir-sucio", "--salida", str(tmp_path / "salida")],
        cwd=RAIZ,
        env=_entorno(tmp_path),
        capture_output=True,
        text=True,
        check=False,
    )
    assert salida.returncode == 0, salida.stderr
    tar_gz = next((tmp_path / "salida").glob("madypack-backend-*.tar.gz"))
    miembros = _miembros(tar_gz)
    for requerido in REQUERIDOS:
        assert requerido in miembros, requerido


@pytest.mark.parametrize(
    "workflow",
    [".github/workflows/desplegar-staging.yml", ".github/workflows/desplegar-produccion.yml"],
)
def test_la_puerta_busca_el_paquete_en_todas_las_corridas_verdes(workflow: str) -> None:
    """El paquete sale de la corrida de push; una corrida de pull_request verde puede venir primero
    sin artefacto. La puerta no debe quedarse con la primera corrida (.[0])."""
    texto = (RAIZ / workflow).read_text(encoding="utf-8")
    assert "for run_id in $runs_verdes" in texto
    assert ".[0]" not in texto
