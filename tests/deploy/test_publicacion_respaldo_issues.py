# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/deploy/test_publicacion_respaldo_issues.py
"""scripts/publicacion/respaldo.sh y transferir-issues.sh (#514, opción D).

Con gh simulado y un origen local. Sin red.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
RESPALDO = RAIZ / "scripts" / "publicacion" / "respaldo.sh"
TRANSFERIR = RAIZ / "scripts" / "publicacion" / "transferir-issues.sh"

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="git no está instalado")

GH_RESPALDO = """#!/usr/bin/env python3
import json, sys
a = " ".join(sys.argv[1:])
paginas = {
    "pulls?": [[{"number": 1}, {"number": 2}], [{"number": 3}]],
    "issues?": [[{"number": 4}, {"number": 1, "pull_request": {}}], [{"number": 5}]],
    "issues/comments?": [[{"id": 1}]],
    "pulls/comments?": [[]],
}
for clave, datos in paginas.items():
    if "repos/org/repo/" + clave in a:
        print(json.dumps(datos))
        sys.exit(0)
sys.exit(9)
"""

GH_TRANSFERIR = """#!/usr/bin/env bash
echo "$*" >> "$LLAMADAS"
case "$*" in
  "issue list"*) printf '3\\n1\\n2\\n' ;;
  "label list"*) echo 4 ;;
  "label clone"*) ;;
  "issue transfer 2 "*) [ -z "${FALLA_2:-}" ] || exit 1
    echo "https://github.com/org/destino/issues/12" ;;
  "issue transfer "*) set -- $*; echo "https://github.com/org/destino/issues/1$3" ;;
  *) exit 9 ;;
esac
"""


def _entorno(tmp: Path, **extra: str) -> dict[str, str]:
    return {
        "PATH": f"{tmp / 'bin'}:{os.environ.get('PATH', '/usr/bin:/bin')}",
        "HOME": str(tmp),
        "LANG": "C.UTF-8",
        "GIT_AUTHOR_NAME": "p",
        "GIT_AUTHOR_EMAIL": "p@ejemplo.test",
        "GIT_COMMITTER_NAME": "p",
        "GIT_COMMITTER_EMAIL": "p@ejemplo.test",
        "GIT_CONFIG_NOSYSTEM": "1",
        **extra,
    }


def _gh(tmp: Path, guion: str) -> None:
    (tmp / "bin").mkdir(exist_ok=True)
    ruta = tmp / "bin" / "gh"
    ruta.write_text(guion)
    ruta.chmod(0o755)


def _origen(tmp: Path) -> Path:
    trabajo, origen = tmp / "trabajo", tmp / "origen.git"
    entorno = _entorno(tmp)
    subprocess.run(["git", "init", "-q", "--bare", str(origen)], check=True, env=entorno)
    subprocess.run(["git", "init", "-q", "-b", "main", str(trabajo)], check=True, env=entorno)
    (trabajo / "a.txt").write_text("a\n")
    for args in (
        ["add", "-A"],
        ["commit", "-q", "-m", "base"],
        ["push", "-q", str(origen), "main", "main:develop", "main:refs/pull/1/head"],
        ["tag", "v1"],
        ["push", "-q", str(origen), "v1"],
    ):
        subprocess.run(["git", *args], cwd=trabajo, check=True, env=entorno)
    return origen


def test_respaldo_trae_todas_las_refs_con_pull_y_cuenta_issues_y_pr(tmp_path: Path) -> None:
    origen = _origen(tmp_path)
    _gh(tmp_path, GH_RESPALDO)
    destino = tmp_path / "respaldo"
    resultado = subprocess.run(
        [str(RESPALDO), str(destino), "org/repo"],
        env=_entorno(tmp_path, MADY_RESPALDO_URL=str(origen)),
        capture_output=True,
        text=True,
        check=False,
    )
    assert resultado.returncode == 0, resultado.stderr
    conteos = (destino / "conteos.txt").read_text()
    assert "refs en el espejo: 4 (refs/pull: 1)" in conteos
    assert "refs en el bundle: 4" in conteos
    assert "PR exportados: 3" in conteos
    assert "issues exportados (sin PR): 2" in conteos
    bundles = list(destino.glob("www-madypack-*.bundle"))
    assert len(bundles) == 1
    subprocess.run(["git", "bundle", "verify", "-q", str(bundles[0])], check=True)
    assert (
        "refs/pull/1/head"
        in subprocess.run(
            ["git", "bundle", "list-heads", str(bundles[0])], capture_output=True, text=True
        ).stdout
    )
    assert (
        subprocess.run(
            ["sha256sum", "-c", bundles[0].name + ".sha256"], cwd=destino, capture_output=True
        ).returncode
        == 0
    )
    assert len(json.loads((destino / "prs.json").read_text())) == 2  # páginas


def test_respaldo_no_pisa_uno_existente(tmp_path: Path) -> None:
    (tmp_path / "respaldo" / "espejo.git").mkdir(parents=True)
    resultado = subprocess.run(
        [str(RESPALDO), str(tmp_path / "respaldo"), "org/repo"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert resultado.returncode == 2


def _transferir(tmp: Path, *args: str, **extra: str) -> subprocess.CompletedProcess[str]:
    _gh(tmp, GH_TRANSFERIR)
    return subprocess.run(
        [str(TRANSFERIR), "org/origen", "org/destino", str(tmp / "tabla.tsv"), *args],
        env=_entorno(tmp, LLAMADAS=str(tmp / "llamadas"), **extra),
        capture_output=True,
        text=True,
        check=False,
    )


def test_por_defecto_es_un_ensayo_que_no_transfiere_nada(tmp_path: Path) -> None:
    resultado = _transferir(tmp_path)
    assert resultado.returncode == 0
    assert "Issues en org/origen: 3" in resultado.stdout and "1 2 3" in resultado.stdout
    llamadas = (tmp_path / "llamadas").read_text()
    assert "transfer" not in llamadas and "clone" not in llamadas
    assert not (tmp_path / "tabla.tsv").exists()


def test_ejecutar_clona_etiquetas_primero_y_deja_la_tabla(tmp_path: Path) -> None:
    resultado = _transferir(tmp_path, "--ejecutar")
    assert resultado.returncode == 0, resultado.stderr
    llamadas = (tmp_path / "llamadas").read_text().splitlines()
    acciones = [x for x in llamadas if "clone" in x or "transfer" in x]
    assert acciones[0] == "label clone org/origen -R org/destino"
    assert acciones[1:] == [f"issue transfer {n} org/destino -R org/origen" for n in (1, 2, 3)]
    filas = (tmp_path / "tabla.tsv").read_text().splitlines()
    assert filas[1] == "2\t12\thttps://github.com/org/destino/issues/12"
    assert "Transferidos: 3 de 3. Fallas: 0." in resultado.stdout


def test_una_falla_sale_con_1_y_al_reanudar_saltea_los_ya_transferidos(tmp_path: Path) -> None:
    assert _transferir(tmp_path, "--ejecutar", FALLA_2="1").returncode == 1
    (tmp_path / "llamadas").unlink()
    assert _transferir(tmp_path, "--ejecutar").returncode == 0
    transferidos = [
        x for x in (tmp_path / "llamadas").read_text().splitlines() if "issue transfer" in x
    ]
    assert transferidos == ["issue transfer 2 org/destino -R org/origen"]


@pytest.mark.parametrize(
    "args",
    [["a/b", "a/b", "t"], ["sin-barra", "a/b", "t"], ["a/b", "c/d", "t", "--otra"], ["a/b"]],
)
def test_argumentos_invalidos_salen_con_2(tmp_path: Path, args: list[str]) -> None:
    _gh(tmp_path, GH_TRANSFERIR)
    resultado = subprocess.run(
        [str(TRANSFERIR), *args],
        env=_entorno(tmp_path, LLAMADAS=str(tmp_path / "llamadas")),
        capture_output=True,
        text=True,
        check=False,
    )
    assert resultado.returncode == 2
