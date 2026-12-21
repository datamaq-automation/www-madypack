# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/deploy/test_empaquetar_reproducible.py
"""scripts/empaquetar.sh es determinista: el mismo commit da el mismo SHA256 del .tar.gz.

Repo temporal armado acá, con valores ficticios. Sin red.
"""

from __future__ import annotations

import gzip
import io
import os
import shutil
import subprocess
import tarfile
import time
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
EMPAQUETAR = RAIZ / "scripts" / "empaquetar.sh"
FECHA_COMMIT = "1767225600 +0000"  # 2026-01-01T00:00:00Z
EPOCH_COMMIT = 1767225600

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
        "GIT_AUTHOR_DATE": FECHA_COMMIT,
        "GIT_COMMITTER_DATE": FECHA_COMMIT,
        "GIT_CONFIG_NOSYSTEM": "1",
    }


def _repo_sintetico(tmp: Path) -> Path:
    repo = tmp / "repo"
    (repo / "scripts").mkdir(parents=True)
    shutil.copy(EMPAQUETAR, repo / "scripts" / "empaquetar.sh")
    (repo / "deploy").mkdir()
    (repo / "deploy" / "instalar.sh").write_text("#!/usr/bin/env bash\necho instalar\n")
    (repo / "public").mkdir()
    (repo / "public" / "index.html").write_text("<!doctype html><title>ficticio</title>\n")
    (repo / "public" / "politica-de-privacidad.html").write_text("<!doctype html>\n")
    (repo / "backend").mkdir()
    (repo / "backend" / "app.py").write_text("print('ficticio')\n")
    # empaquetar.sh exige los assets que el sitio necesita (static/ pasa a public/assets/).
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


def _empaquetar(repo: Path, tmp: Path, nombre: str) -> Path:
    salida = tmp / nombre
    resultado = subprocess.run(
        [str(repo / "scripts" / "empaquetar.sh"), "HEAD", "--salida", str(salida)],
        cwd=repo,
        env=_entorno(tmp),
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert resultado.returncode == 0, resultado.stderr
    paquetes = list(salida.glob("madypack-backend-*.tar.gz"))
    assert len(paquetes) == 1
    return paquetes[0]


def test_dos_corridas_con_distinto_reloj_dan_el_mismo_sha256(tmp_path: Path) -> None:
    repo = _repo_sintetico(tmp_path)
    primero = _empaquetar(repo, tmp_path, "uno")
    # El reloj del tar y el mtime de los archivos temporales cambian entre corridas: el paquete no.
    time.sleep(1.1)
    segundo = _empaquetar(repo, tmp_path, "dos")

    assert primero.read_bytes() == segundo.read_bytes()
    sha_1 = (tmp_path / "uno" / f"{primero.name}.sha256").read_text().split()[0]
    sha_2 = (tmp_path / "dos" / f"{segundo.name}.sha256").read_text().split()[0]
    assert sha_1 == sha_2


def test_el_tar_usa_la_fecha_del_commit_y_dueno_cero(tmp_path: Path) -> None:
    repo = _repo_sintetico(tmp_path)
    paquete = _empaquetar(repo, tmp_path, "salida")
    with gzip.open(paquete) as gz:
        datos = gz.read()
    with tarfile.open(fileobj=io.BytesIO(datos)) as tar:
        miembros = tar.getmembers()
        nombres = [m.name for m in miembros]
        assert nombres == sorted(nombres), "el orden de las entradas debe ser por nombre"
        assert {m.mtime for m in miembros} == {EPOCH_COMMIT}
        assert {(m.uid, m.gid) for m in miembros} == {(0, 0)}
        assert {(m.uname, m.gname) for m in miembros} == {("", "")}


def test_gzip_no_guarda_nombre_ni_fecha(tmp_path: Path) -> None:
    repo = _repo_sintetico(tmp_path)
    paquete = _empaquetar(repo, tmp_path, "salida")
    cabecera = paquete.read_bytes()[:10]
    flags = cabecera[3]
    assert flags & 0x08 == 0, "gzip -n no debe guardar el nombre original"
    assert cabecera[4:8] == b"\x00\x00\x00\x00", "gzip -n no debe guardar la fecha"
