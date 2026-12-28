# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/deploy/test_commits_directos.py
"""scripts/commits-directos.sh: commits de la primera línea que no son el merge de un PR.

Todo en repos git temporales armados acá (fixtures en tmp_path). Sin red.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
SCRIPT = RAIZ / "scripts" / "commits-directos.sh"
CUERPO = RAIZ / "scripts" / "cuerpo-release.sh"

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="git no está instalado")


class Repo:
    def __init__(self, ruta: Path) -> None:
        self.ruta = ruta
        (ruta.parent / "home").mkdir(exist_ok=True)
        ruta.mkdir()
        self.git("init", "-q", "-b", "main")

    def entorno(self) -> dict[str, str]:
        return {
            "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
            "HOME": str(self.ruta.parent / "home"),
            "LANG": "C.UTF-8",
            "GIT_AUTHOR_NAME": "Autora Prueba",
            "GIT_AUTHOR_EMAIL": "autora@ejemplo.test",
            "GIT_COMMITTER_NAME": "Autora Prueba",
            "GIT_COMMITTER_EMAIL": "autora@ejemplo.test",
            "GIT_CONFIG_NOSYSTEM": "1",
        }

    def git(self, *args: str) -> str:
        return subprocess.run(
            ["git", *args],
            cwd=self.ruta,
            env=self.entorno(),
            capture_output=True,
            text=True,
            check=True,
        ).stdout

    def commit(self, ruta: str, texto: str, mensaje: str) -> None:
        archivo = self.ruta / ruta
        archivo.parent.mkdir(parents=True, exist_ok=True)
        archivo.write_text(texto, encoding="utf-8")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", mensaje)

    def pr(self, numero: int, ruta: str, texto: str) -> None:
        """Simula el merge de un PR: rama, commit y merge --no-ff con el asunto de GitHub."""
        rama = f"feat/pr-{numero}"
        self.git("checkout", "-q", "-b", rama)
        self.commit(ruta, texto, f"feat: cambio del PR {numero}")
        self.git("checkout", "-q", "develop")
        self.git(
            "merge", "-q", "--no-ff", rama, "-m",
            f"Merge pull request #{numero} from org/{rama}",
        )  # fmt: skip

    def correr(self, *args: str, script: Path = SCRIPT) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [str(script), *args],
            cwd=self.ruta,
            env=self.entorno(),
            capture_output=True,
            text=True,
            check=False,
        )


@pytest.fixture
def repo(tmp_path: Path) -> Repo:
    r = Repo(tmp_path / "repo")
    r.commit("backend/app.py", "x = 1\n", "base")
    r.git("checkout", "-q", "-b", "develop")
    return r


def test_todo_por_pr_sale_con_0(repo: Repo) -> None:
    repo.pr(1, "backend/app.py", "x = 2\n")
    repo.pr(2, "public/index.html", "<p>1</p>\n")
    resultado = repo.correr("main", "develop")
    assert resultado.returncode == 0, resultado.stderr
    assert "ninguno (todo entró por PR)" in resultado.stdout


def test_un_commit_directo_sin_frontend_sale_con_1_y_dice_autor_y_fecha(repo: Repo) -> None:
    repo.pr(1, "backend/app.py", "x = 2\n")
    repo.commit("backend/app.py", "x = 3\n", "arreglo directo")
    resultado = repo.correr("main", "develop")
    assert resultado.returncode == 1
    assert "Commits directos en main..develop: 1" in resultado.stdout
    linea = next(x for x in resultado.stdout.splitlines() if "arreglo directo" in x)
    corto = repo.git("rev-parse", "--short", "HEAD").strip()
    assert linea.startswith(f"- {corto} ") and "Autora Prueba" in linea
    assert "toca public/: no" in linea
    assert "@" not in resultado.stdout  # nombre del autor, nunca su correo


def test_un_commit_directo_que_toca_frontend_sale_con_4(repo: Repo) -> None:
    repo.commit("backend/app.py", "x = 3\n", "directo backend")
    repo.commit("public/index.html", "<p>sin pedir</p>\n", "directo frontend")
    resultado = repo.correr("main", "develop")
    assert resultado.returncode == 4
    assert "Commits directos en main..develop: 2" in resultado.stdout
    assert "directo frontend (toca public/: sí)" in resultado.stdout
    assert "directo backend (toca public/: no)" in resultado.stdout


def test_los_commits_de_dentro_de_un_pr_no_cuentan(repo: Repo) -> None:
    repo.pr(7, "public/index.html", "<p>1</p>\n")
    assert repo.correr("main", "develop").returncode == 0
    salida = repo.correr("main", "develop").stdout
    assert "cambio del PR 7" not in salida


def test_un_merge_que_no_es_de_un_pr_es_directo(repo: Repo) -> None:
    repo.git("checkout", "-q", "-b", "otra")
    repo.commit("public/inicio.css", "a{}\n", "cambio en otra rama")
    repo.git("checkout", "-q", "develop")
    repo.git("merge", "-q", "--no-ff", "otra", "-m", "Merge branch 'otra' into develop")
    resultado = repo.correr("main", "develop")
    assert resultado.returncode == 4
    assert "Merge branch 'otra' into develop (toca public/: sí)" in resultado.stdout


def test_un_squash_con_numero_de_pr_escrito_a_mano_es_directo(repo: Repo) -> None:
    repo.commit("backend/app.py", "x = 9\n", "feat: algo (#12)")
    assert repo.correr("main", "develop").returncode == 1


def test_por_defecto_compara_origin_main_con_origin_develop(repo: Repo) -> None:
    repo.commit("backend/app.py", "x = 3\n", "directo")
    repo.git("update-ref", "refs/remotes/origin/main", "main")
    repo.git("update-ref", "refs/remotes/origin/develop", "develop")
    resultado = repo.correr()
    assert resultado.returncode == 1
    assert "origin/main..origin/develop: 1" in resultado.stdout


@pytest.mark.parametrize("argumentos", [["no-existe"], ["main", "no-existe"], ["a", "b", "c"]])
def test_argumentos_invalidos_salen_con_2(repo: Repo, argumentos: list[str]) -> None:
    assert repo.correr(*argumentos).returncode == 2


def test_cuerpo_release_incluye_el_bloque_de_commits_directos(repo: Repo) -> None:
    scripts = repo.ruta / "scripts"
    scripts.mkdir()
    for script in (CUERPO, SCRIPT):
        shutil.copy(script, scripts / script.name)
        (scripts / script.name).chmod(0o755)
    # cuerpo-release.sh lee el programa awk de scripts/preparar-release.sh de la cabeza.
    repo.commit(
        "scripts/preparar-release.sh",
        (RAIZ / "scripts" / "preparar-release.sh").read_text(encoding="utf-8"),
        "pr: preparar-release",
    )
    repo.commit("public/index.html", "<p>directo</p>\n", "directo frontend")
    resultado = repo.correr("main", "develop", script=scripts / CUERPO.name)
    assert resultado.returncode == 0, resultado.stderr
    assert "Commits que no entraron por un PR" in resultado.stdout
    assert "directo frontend (toca public/: sí)" in resultado.stdout
