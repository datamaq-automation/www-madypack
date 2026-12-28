# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/deploy/test_publicacion_reescritura.py
"""scripts/publicacion/reescribir.sh y verificar-reescritura.sh (#514, opción D).

Repos temporales armados acá, con valores ficticios (IP de documentación, dominios .test). Sin red.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
REESCRIBIR = RAIZ / "scripts" / "publicacion" / "reescribir.sh"
VERIFICAR = RAIZ / "scripts" / "publicacion" / "verificar-reescritura.sh"

pytestmark = pytest.mark.skipif(
    shutil.which("git") is None or shutil.which("git-filter-repo") is None,
    reason="falta git o git filter-repo",
)

IP = "198.51.100.77"
CORREO_VIEJO = "persona.real@webmail.test"


def _entorno(tmp: Path, correo: str = "otra@ejemplo.test") -> dict[str, str]:
    return {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "HOME": str(tmp),
        "LANG": "C.UTF-8",
        "GIT_AUTHOR_NAME": "Persona",
        "GIT_AUTHOR_EMAIL": correo,
        "GIT_COMMITTER_NAME": "Persona",
        "GIT_COMMITTER_EMAIL": correo,
        "GIT_CONFIG_NOSYSTEM": "1",
    }


def _git(repo: Path, tmp: Path, *args: str, correo: str = "otra@ejemplo.test") -> str:
    return subprocess.run(
        ["git", *args],
        cwd=repo,
        env=_entorno(tmp, correo),
        capture_output=True,
        text=True,
        check=True,
    ).stdout


@pytest.fixture
def escenario(tmp_path: Path) -> tuple[Path, Path, Path]:
    trabajo = tmp_path / "trabajo"
    trabajo.mkdir()
    _git(trabajo, tmp_path, "init", "-q", "-b", "main")
    (trabajo / "docs").mkdir()
    (trabajo / "README.md").write_text("hola\n")
    (trabajo / "scripts" / "node").mkdir(parents=True)
    paquete = '{"name": "prueba", "version": "1.0.0", "private": true}'
    (trabajo / "scripts" / "node" / "package.json").write_text(paquete + "\n")
    (trabajo / "scripts" / "node" / "package-lock.json").write_text(
        '{"name": "prueba", "version": "1.0.0", "lockfileVersion": 3, "requires": true, '
        '"packages": {"": {"name": "prueba", "version": "1.0.0"}}}\n'
    )
    (trabajo / "docs" / "servidor.md").write_text(f"host {IP}\n")
    (trabajo / "docs" / "privado.md").write_text("dato reservado\n")
    _git(trabajo, tmp_path, "add", "-A")
    _git(trabajo, tmp_path, "commit", "-q", "-m", "base (PR #12)", correo=CORREO_VIEJO)
    _git(trabajo, tmp_path, "branch", "develop")
    _git(trabajo, tmp_path, "update-ref", "refs/pull/1/head", "HEAD")
    espejo = tmp_path / "espejo.git"
    subprocess.run(["git", "clone", "-q", "--mirror", str(trabajo), str(espejo)], check=True)
    _git(espejo, tmp_path, "fetch", "-q", str(trabajo), "+refs/pull/*:refs/pull/*")
    reglas = tmp_path / "reglas"
    reglas.mkdir()
    (reglas / "reemplazos.txt").write_text(f"{IP}==>203.0.113.10\n")
    (reglas / "mailmap").write_text(
        f"Persona <persona@users.noreply.github.com> <{CORREO_VIEJO}>\n"
    )
    (reglas / "rutas-a-borrar.txt").write_text("docs/privado.md\n")
    return espejo, reglas, tmp_path


def _reescribir(espejo: Path, reglas: Path, nuevo: Path, *extra: str) -> str:
    resultado = subprocess.run(
        [str(REESCRIBIR), str(espejo), str(nuevo), str(reglas), *extra],
        capture_output=True,
        text=True,
        check=False,
    )
    assert resultado.returncode == 0, resultado.stderr
    return resultado.stdout


def _verificar(original: Path, nuevo: Path, reglas: Path, *extra: str) -> tuple[int, str]:
    r = subprocess.run(
        [str(VERIFICAR), str(original), str(nuevo), str(reglas), "--sin-gitleaks", *extra],
        capture_output=True,
        text=True,
        check=False,
    )
    return r.returncode, r.stdout


def test_reescribe_borra_redacta_y_deja_la_tabla(escenario: tuple[Path, Path, Path]) -> None:
    espejo, reglas, tmp = escenario
    nuevo = tmp / "nuevo.git"
    viejo = _git(espejo, tmp, "rev-parse", "--short", "main").strip()
    salida = _reescribir(espejo, reglas, nuevo, "--hashes", f"{viejo},abc1234")
    assert f"- {viejo} → " in salida and "- abc1234 → (no está" in salida
    log = _git(nuevo, tmp, "log", "--all", "-p", "--format=%ae %ce %B")
    assert IP not in log and "203.0.113.10" in log
    assert CORREO_VIEJO not in log and "persona@users.noreply.github.com" in log
    assert "docs/privado.md" not in _git(nuevo, tmp, "log", "--all", "--name-only", "--format=")
    assert "refs/pull" not in _git(nuevo, tmp, "for-each-ref")
    assert "(PR #12)" in log  # sin --neutralizar-referencias quedan como estaban
    assert "refs/pull/1/head" in _git(espejo, tmp, "for-each-ref")  # el espejo no se toca


def test_neutraliza_las_referencias_a_issues_viejos(escenario: tuple[Path, Path, Path]) -> None:
    espejo, reglas, tmp = escenario
    nuevo = tmp / "nuevo.git"
    _reescribir(espejo, reglas, nuevo, "--neutralizar-referencias")
    assert "(PR www-madypack-anterior#12)" in _git(nuevo, tmp, "log", "--all", "--format=%B")


def test_la_verificacion_pasa_sobre_el_reescrito(escenario: tuple[Path, Path, Path]) -> None:
    espejo, reglas, tmp = escenario
    nuevo = tmp / "nuevo.git"
    _reescribir(espejo, reglas, nuevo)
    codigo, salida = _verificar(espejo, nuevo, reglas, "--ci", "test -f README.md")
    assert codigo == 0, salida
    assert "AVISO: gitleaks no se corrió" in salida
    assert (
        "árbol de main igual al original" in salida and "CI en la punta nueva de develop" in salida
    )


def test_el_ci_corre_en_un_clon_con_origin_main_y_develop(
    escenario: tuple[Path, Path, Path],
) -> None:
    espejo, reglas, tmp = escenario
    nuevo = tmp / "nuevo.git"
    _reescribir(espejo, reglas, nuevo)
    ci = (
        "git rev-parse --verify -q origin/main >/dev/null"
        " && git rev-parse --verify -q origin/develop >/dev/null"
    )
    codigo, salida = _verificar(espejo, nuevo, reglas, "--ci", ci)
    assert codigo == 0, salida
    assert "CI en la punta nueva de develop" in salida


def test_gitleaks_usa_la_allowlist_del_repo(
    escenario: tuple[Path, Path, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    espejo, reglas, tmp = escenario
    nuevo = tmp / "nuevo.git"
    _reescribir(espejo, reglas, nuevo)
    registro = tmp / "gitleaks-args.txt"
    falso = tmp / "bin-gitleaks"
    falso.mkdir()
    gitleaks = falso / "gitleaks"
    gitleaks.write_text(f'#!/usr/bin/env bash\necho "$*" >> "{registro}"\n')
    gitleaks.chmod(0o755)
    monkeypatch.setenv("PATH", f"{falso}{os.pathsep}{os.environ.get('PATH', '')}")
    resultado = subprocess.run(
        [str(VERIFICAR), str(espejo), str(nuevo), str(reglas), "--ci", "true"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert resultado.returncode == 0, resultado.stdout
    args = registro.read_text().split()
    assert "-c" in args
    config = Path(args[args.index("-c") + 1]).resolve()
    assert config == (RAIZ / ".gitleaks.toml").resolve()
    assert config.exists()


def test_instala_las_dependencias_de_node_en_cada_clon(
    escenario: tuple[Path, Path, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    espejo, reglas, tmp = escenario
    nuevo = tmp / "nuevo.git"
    _reescribir(espejo, reglas, nuevo)
    registro = tmp / "npm-llamadas.txt"
    falso = tmp / "bin-falso"
    falso.mkdir()
    npm = falso / "npm"
    npm.write_text(f'#!/usr/bin/env bash\necho "$(basename "$PWD") $*" >> "{registro}"\n')
    npm.chmod(0o755)
    monkeypatch.setenv("PATH", f"{falso}{os.pathsep}{os.environ.get('PATH', '')}")
    codigo, salida = _verificar(espejo, nuevo, reglas, "--ci", "true")
    assert codigo == 0, salida
    assert sorted(registro.read_text().splitlines()) == [
        "clon-develop ci --prefix scripts/node --ignore-scripts --no-audit --no-fund",
        "clon-main ci --prefix scripts/node --ignore-scripts --no-audit --no-fund",
    ]


def test_la_verificacion_falla_sobre_un_historial_sin_reescribir(
    escenario: tuple[Path, Path, Path],
) -> None:
    espejo, reglas, _ = escenario
    codigo, salida = _verificar(espejo, espejo, reglas, "--ci", "true")
    assert codigo == 1
    assert "1 literales siguen en el historial" in salida
    assert "1 correos viejos siguen en los metadatos" in salida
    assert "1 rutas borradas siguen en el historial" in salida


def test_la_verificacion_detecta_un_cambio_inesperado_y_un_ci_rojo(
    escenario: tuple[Path, Path, Path],
) -> None:
    espejo, reglas, tmp = escenario
    nuevo = tmp / "nuevo.git"
    _reescribir(espejo, reglas, nuevo)
    clon = tmp / "clon"
    subprocess.run(["git", "clone", "-q", str(nuevo), str(clon)], check=True)
    (clon / "README.md").write_text("cambiado\n")
    _git(clon, tmp, "commit", "-q", "-am", "cambio")
    _git(clon, tmp, "push", "-q", "origin", "main")
    codigo, salida = _verificar(espejo, nuevo, reglas, "--ci", "false")
    assert codigo == 1
    assert "diferencias inesperadas en main" in salida and "FALLA: CI en la punta nueva" in salida


def test_sin_gitleaks_instalado_falla_salvo_que_se_pida_omitirlo(
    escenario: tuple[Path, Path, Path],
) -> None:
    espejo, reglas, tmp = escenario
    r = subprocess.run(
        [str(VERIFICAR), str(espejo), str(espejo), str(reglas), "--ci", "true"],
        capture_output=True,
        text=True,
        check=False,
        env={"PATH": "/usr/bin:/bin", "HOME": str(tmp)},
    )
    assert r.returncode == 1 and "falta gitleaks" in r.stdout


@pytest.mark.parametrize("extra", [["--otra"], ["--hashes"]])
def test_reescribir_rechaza_opciones_invalidas_y_no_pisa(
    escenario: tuple[Path, Path, Path], extra: list[str]
) -> None:
    espejo, reglas, tmp = escenario
    nuevo = tmp / "nuevo.git"
    r = subprocess.run(
        [str(REESCRIBIR), str(espejo), str(nuevo), str(reglas), *extra],
        capture_output=True,
        check=False,
    )
    assert r.returncode == 2
    nuevo.mkdir()
    r = subprocess.run(
        [str(REESCRIBIR), str(espejo), str(nuevo), str(reglas)], capture_output=True, check=False
    )
    assert r.returncode == 2
