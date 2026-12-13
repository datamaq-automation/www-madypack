# SPDX-License-Identifier: AGPL-3.0-or-later
"""scripts/cambios-frontend.sh y su bloqueo en pre-merge.sh (guarda del frontend, dueño 07/12/2026).

Todo corre en repos git temporales armados acá: nada escribe en el frontend del repo. Sin red.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[3]
CAMBIOS = RAIZ / "scripts" / "cambios-frontend.sh"
PRE_MERGE = RAIZ / "scripts" / "pre-merge.sh"

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="git no está instalado")


def _entorno(home: Path, extra_path: Path | None = None) -> dict[str, str]:
    ruta = os.environ.get("PATH", "/usr/bin:/bin")
    return {
        "PATH": f"{extra_path}:{ruta}" if extra_path else ruta,
        "HOME": str(home),
        "LANG": "C.UTF-8",
        "GIT_AUTHOR_NAME": "prueba",
        "GIT_AUTHOR_EMAIL": "prueba@localhost",
        "GIT_COMMITTER_NAME": "prueba",
        "GIT_COMMITTER_EMAIL": "prueba@localhost",
        "GIT_CONFIG_NOSYSTEM": "1",
    }


class Repo:
    def __init__(self, ruta: Path, home: Path) -> None:
        self.ruta = ruta
        self.home = home
        ruta.mkdir(parents=True)
        self.git("init", "-q", "-b", "develop")

    def git(self, *args: str) -> str:
        return subprocess.run(
            ["git", *args],
            cwd=self.ruta,
            env=_entorno(self.home),
            capture_output=True,
            text=True,
            check=True,
        ).stdout

    def escribir(self, relativa: str, texto: str, modo: int | None = None) -> None:
        archivo = self.ruta / relativa
        archivo.parent.mkdir(parents=True, exist_ok=True)
        archivo.write_text(texto, encoding="utf-8")
        if modo is not None:
            archivo.chmod(modo)

    def commit(self, mensaje: str) -> None:
        self.git("add", "-A")
        self.git("commit", "-q", "-m", mensaje)

    def cambios(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [str(CAMBIOS), *args],
            cwd=self.ruta,
            env=_entorno(self.home),
            capture_output=True,
            text=True,
            check=False,
        )


@pytest.fixture
def repo(tmp_path: Path) -> Repo:
    (tmp_path / "home").mkdir()
    r = Repo(tmp_path / "repo", tmp_path / "home")
    r.escribir("frontend/index.html", "<p>hola</p>\n")
    r.escribir("frontend/assets/css/estilos.css", "a{}\n")
    r.escribir("backend/app.py", "x = 1\n")
    r.escribir("scripts/pre-merge.sh", "#!/bin/bash\n# control del frontend\necho uno\n")
    r.commit("base")
    r.git("checkout", "-q", "-b", "feat/pr")
    return r


def test_sin_cambios_de_frontend_sale_con_0(repo: Repo) -> None:
    repo.escribir("backend/app.py", "x = 2\n")
    repo.commit("solo backend")
    resultado = repo.cambios("develop")
    assert resultado.returncode == 0, resultado.stderr
    assert resultado.stdout.startswith("Frontend: sin cambios (contra develop")


def test_lista_cada_archivo_con_sus_lineas_y_su_modo(repo: Repo) -> None:
    repo.escribir("frontend/index.html", "<p>chau</p>\n<p>otra</p>\n")
    repo.escribir("frontend/assets/css/estilos.css", "a{}\nb{}\n")
    repo.escribir("frontend/assets/js/asistente/asistente.js", "1;\n")
    repo.escribir("frontend/assets/css/escribinos.css", "c{}\n")
    repo.commit("frontend")
    resultado = repo.cambios("develop")
    assert resultado.returncode == 1
    lineas = resultado.stdout.splitlines()
    assert lineas[0].startswith("Frontend: 4 archivos (contra develop")
    assert "- frontend/index.html (+2 -1; portada, con bloques de los dos modos)" in lineas
    assert "- frontend/assets/css/estilos.css (+1 -0; común a los dos modos)" in lineas
    assert "- frontend/assets/js/asistente/asistente.js (+1 -0; solo modo filtro)" in lineas
    assert "- frontend/assets/css/escribinos.css (+1 -0; solo modo filtro)" in lineas


@pytest.mark.parametrize(
    "ruta",
    [
        "backend/tests/frontend_baseline.json",
        "backend/tools/huella_frontend.py",
        "backend/tests/frontend/test_guarda_frontend.py",
        "scripts/cambios-frontend.sh",
        "scripts/verificar-frontend-igual.sh",
    ],
)
def test_la_linea_base_y_la_guarda_tambien_cuentan(repo: Repo, ruta: str) -> None:
    repo.escribir(ruta, "cambio\n")
    repo.commit("guarda")
    resultado = repo.cambios("develop")
    assert resultado.returncode == 1
    assert resultado.stdout.startswith("Frontend: 1 archivo ")
    assert f"- {ruta} (+1 -0;" in resultado.stdout


def test_regenerar_la_linea_base_se_nombra_aparte(repo: Repo) -> None:
    repo.escribir("backend/tests/frontend_baseline.json", "{}\n")
    repo.commit("linea base")
    assert "línea base de la guarda, regenerada en este PR" in repo.cambios("develop").stdout


def test_pre_merge_cuenta_solo_si_el_cambio_toca_el_bloque_del_frontend(repo: Repo) -> None:
    repo.escribir("scripts/pre-merge.sh", "#!/bin/bash\n# control del frontend\necho dos\n")
    repo.commit("otro paso")
    assert repo.cambios("develop").returncode == 0
    repo.escribir("scripts/pre-merge.sh", "#!/bin/bash\n# sin control\necho dos\n")
    repo.commit("saca la guarda")
    resultado = repo.cambios("develop")
    assert resultado.returncode == 1
    assert "- scripts/pre-merge.sh (+2 -2; guarda del frontend)" in resultado.stdout


def test_cuenta_desde_el_ancestro_comun_no_lo_que_avanzo_la_base(repo: Repo) -> None:
    repo.git("checkout", "-q", "develop")
    repo.escribir("frontend/index.html", "<p>avanzó develop</p>\n")
    repo.commit("develop avanza")
    repo.git("checkout", "-q", "feat/pr")
    repo.escribir("backend/app.py", "x = 3\n")
    repo.commit("pr")
    assert repo.cambios("develop").returncode == 0


def test_borrar_un_archivo_del_frontend_cuenta(repo: Repo) -> None:
    repo.git("rm", "-q", "frontend/assets/css/estilos.css")
    repo.commit("borra")
    resultado = repo.cambios("develop")
    assert resultado.returncode == 1
    assert "- frontend/assets/css/estilos.css (+0 -1; común a los dos modos)" in resultado.stdout


def test_referencia_inexistente_o_argumentos_de_mas_salen_con_2(repo: Repo) -> None:
    assert repo.cambios("no-existe").returncode == 2
    assert repo.cambios("develop", "otra").returncode == 2


# --- pre-merge.sh de punta a punta: origen local, gh simulado y ci.sh de prueba. ---


CHECKS_LISTOS = "pass\\\\truff, mypy y pytest\\npass\\\\tgitleaks\\n"


def _gh_simulado(
    carpeta: Path, numero: int, etiquetas: list[str], checks: str = CHECKS_LISTOS
) -> None:
    tsv = f"OPEN\\tdevelop\\t$(cat {carpeta}/cabeza)\\t10\\tPR de prueba"
    nombres = "\\n".join(etiquetas)
    guion = (
        "#!/bin/bash\n"
        'case "$*" in\n'
        f'  *"pr view {numero} --json labels"*) printf "{nombres}" ;;\n'
        f'  *"pr view {numero} --json state"*) printf "{tsv}\\n" ;;\n'
        f'  *"pr checks {numero} "*) printf "{checks}" ;;\n'
        '  *) echo "gh simulado: $*" >&2; exit 9 ;;\n'
        "esac\n"
    )
    ruta = carpeta / "gh"
    ruta.write_text(guion)
    ruta.chmod(0o755)


def _pre_merge(
    tmp_path: Path, cambio: str, etiquetas: list[str], checks: str = CHECKS_LISTOS
) -> subprocess.CompletedProcess[str]:
    home = tmp_path / "home"
    home.mkdir()
    origen = tmp_path / "origen.git"
    subprocess.run(["git", "init", "-q", "--bare", str(origen)], check=True)
    r = Repo(tmp_path / "trabajo", home)
    # El clon de pre-merge trae estos archivos: el ci.sh de prueba y node_modules (evita npm ci).
    r.escribir("scripts/ci.sh", "#!/bin/bash\necho '3 passed'\n", modo=0o755)
    r.escribir("node_modules/.keep", "")
    r.escribir("frontend/index.html", "<p>hola</p>\n")
    r.escribir("backend/app.py", "x = 1\n")
    r.commit("base")
    r.git("remote", "add", "origin", str(origen))
    r.git("push", "-q", "origin", "develop")
    r.git("checkout", "-q", "-b", "feat/pr")
    r.escribir(cambio, "cambio\n")
    r.commit("pr")
    r.git("push", "-q", "origin", "HEAD:refs/pull/7/head")
    # pre-merge.sh y cambios-frontend.sh reales, junto al repo de trabajo (su RAIZ).
    for script in (PRE_MERGE, CAMBIOS):
        destino = r.ruta / "scripts" / script.name
        shutil.copy(script, destino)
        destino.chmod(0o755)
    simulados = tmp_path / "bin"
    simulados.mkdir()
    (simulados / "cabeza").write_text(r.git("rev-parse", "HEAD").strip())
    _gh_simulado(simulados, 7, etiquetas, checks)
    return subprocess.run(
        [str(r.ruta / "scripts" / "pre-merge.sh"), "7"],
        cwd=r.ruta,
        env=_entorno(home, simulados),
        capture_output=True,
        text=True,
        check=False,
    )


def test_pre_merge_sin_cambios_de_frontend_queda_listo(tmp_path: Path) -> None:
    resultado = _pre_merge(tmp_path, "backend/app.py", [])
    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    assert "Veredicto: LISTO PARA MERGEAR" in resultado.stdout
    assert "#### Frontend: sin cambios" in resultado.stdout


@pytest.mark.parametrize(
    "cambio", ["frontend/assets/css/estilos.css", "backend/tests/frontend_baseline.json"]
)
def test_pre_merge_bloquea_el_frontend_sin_la_etiqueta(tmp_path: Path, cambio: str) -> None:
    resultado = _pre_merge(tmp_path, cambio, ["otra"])
    assert resultado.returncode == 1
    assert "Veredicto: NO MERGEAR" in resultado.stdout
    assert "sin la etiqueta «frontend-autorizado»" in resultado.stdout
    assert "#### Frontend: 1 archivo " in resultado.stdout
    assert f"- {cambio} (+1 -0;" in resultado.stdout


def test_pre_merge_con_la_etiqueta_del_dueno_queda_listo(tmp_path: Path) -> None:
    resultado = _pre_merge(tmp_path, "frontend/assets/css/estilos.css", ["frontend-autorizado"])
    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    assert "Veredicto: LISTO PARA MERGEAR" in resultado.stdout
    assert "Etiqueta «frontend-autorizado» presente" in resultado.stdout


def test_pre_merge_bloquea_con_un_check_pendiente(tmp_path: Path) -> None:
    pendiente = "pending\\\\truff, mypy y pytest\\npass\\\\tgitleaks\\n"
    resultado = _pre_merge(tmp_path, "backend/app.py", [], checks=pendiente)
    assert resultado.returncode == 1
    assert "Veredicto: NO MERGEAR" in resultado.stdout
    assert "check 'ruff, mypy y pytest' en 'pending'" in resultado.stdout


def test_ningun_script_pone_ni_saca_la_etiqueta() -> None:
    for script in (PRE_MERGE, CAMBIOS):
        texto = script.read_text()
        assert "--add-label" not in texto and "--remove-label" not in texto
