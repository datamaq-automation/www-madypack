# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/deploy/test_cuenta_de_despliegue.py
"""La opción --cuenta de scripts/desplegar-staging.sh: a qué cuenta del servidor se conecta.

Un ssh doble registra los argumentos y no conecta a ningún lado. Lo que se prueba es la lista
cerrada de cuentas (staging y producción), el valor por defecto y que una cuenta inválida no
llegue a ssh.
"""

from __future__ import annotations

import hashlib
import os
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
DESPLEGAR = RAIZ / "scripts" / "desplegar-staging.sh"
COMMIT = subprocess.run(
    ["git", "rev-parse", "HEAD"], cwd=RAIZ, capture_output=True, text=True, check=True
).stdout.strip()
# El instalador del servidor tiene que ser el de este commit (Issue #68).
SHA_INSTALADOR = hashlib.sha256(
    subprocess.run(
        ["git", "show", f"{COMMIT}:deploy/instalar.sh"], cwd=RAIZ, capture_output=True, check=True
    ).stdout
).hexdigest()
HOST = "fake.test"

SSH_QUE_REGISTRA = """#!/bin/bash
# Registra los argumentos de ssh (uno por línea) y consume el stream sin hacer nada con él.
printf '%s\\n' "$@" > "{registro}"
cat > /dev/null
exit 0
"""


@pytest.fixture
def entorno(tmp_path: Path) -> dict[str, Path]:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    registro = tmp_path / "ssh-argumentos.txt"
    ssh = bin_dir / "ssh"
    ssh.write_text(SSH_QUE_REGISTRA.format(registro=registro), encoding="utf-8")
    ssh.chmod(0o755)

    nombre = f"madypack-backend-{COMMIT}.tar.gz"
    paquete = tmp_path / nombre
    paquete.write_bytes(b"contenido de prueba, no se instala")
    (tmp_path / f"{nombre}.sha256").write_text(
        f"{hashlib.sha256(paquete.read_bytes()).hexdigest()}  {nombre}\n", encoding="utf-8"
    )
    llave = tmp_path / "llave_falsa"
    llave.write_text("-----LLAVE FALSA-----\n", encoding="utf-8")
    llave.chmod(0o600)
    known = tmp_path / "known_hosts"
    known.write_text(f"{HOST} ssh-ed25519 AAAAFALSA\n", encoding="utf-8")
    return {
        "bin": bin_dir,
        "registro": registro,
        "paquete": paquete,
        "llave": llave,
        "known": known,
    }


def _correr(e: dict[str, Path], *extra: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            str(DESPLEGAR),
            str(e["paquete"]),
            "--llave",
            str(e["llave"]),
            "--known-hosts",
            str(e["known"]),
            "--host",
            HOST,
            "--puerto",
            "22",
            *(() if "--sha256-instalador" in extra else ("--sha256-instalador", SHA_INSTALADOR)),
            *extra,
        ],
        capture_output=True,
        text=True,
        env={**os.environ, "PATH": f"{e['bin']}:{os.environ['PATH']}"},
        timeout=60,
        check=False,
    )


def _destino_y_comando(e: dict[str, Path]) -> tuple[str, str]:
    """Los dos últimos argumentos de ssh son el destino (cuenta@host) y el commit como comando."""
    argumentos = e["registro"].read_text(encoding="utf-8").splitlines()
    return argumentos[-2], argumentos[-1]


def test_sin_cuenta_va_a_staging(entorno: dict[str, Path]) -> None:
    resultado = _correr(entorno)
    assert resultado.returncode == 0, resultado.stderr
    assert _destino_y_comando(entorno) == (f"deploy-madypack-staging@{HOST}", COMMIT)


def test_con_cuenta_de_produccion_va_a_produccion(entorno: dict[str, Path]) -> None:
    resultado = _correr(entorno, "--cuenta", "deploy-madypack")
    assert resultado.returncode == 0, resultado.stderr
    assert _destino_y_comando(entorno) == (f"deploy-madypack@{HOST}", COMMIT)
    assert "deploy-madypack" in resultado.stdout


@pytest.mark.parametrize(
    "cuenta",
    [
        "root",
        "deploy-madygraf",
        "deploy-madypack-staging2",
        "deploy-madypack;id",
        "",
        "Deploy-madypack",
    ],
)
def test_una_cuenta_fuera_de_la_lista_no_llega_a_ssh(entorno: dict[str, Path], cuenta: str) -> None:
    resultado = _correr(entorno, "--cuenta", cuenta)
    assert resultado.returncode == 2
    assert "--cuenta inválida" in resultado.stderr
    assert not entorno["registro"].exists(), "ssh no debería haberse invocado"


def test_cuenta_sin_valor_se_rechaza(entorno: dict[str, Path]) -> None:
    resultado = subprocess.run(
        [str(DESPLEGAR), str(entorno["paquete"]), "--cuenta"],
        capture_output=True,
        text=True,
        env={**os.environ, "PATH": f"{entorno['bin']}:{os.environ['PATH']}"},
        timeout=60,
        check=False,
    )
    assert resultado.returncode == 2
    assert not entorno["registro"].exists()


def test_la_llave_no_aparece_en_la_salida(entorno: dict[str, Path]) -> None:
    resultado = _correr(entorno, "--cuenta", "deploy-madypack")
    assert "LLAVE FALSA" not in resultado.stdout + resultado.stderr


def test_sin_sha256_del_instalador_no_se_envia(entorno: dict[str, Path]) -> None:
    resultado = subprocess.run(
        [
            str(DESPLEGAR),
            str(entorno["paquete"]),
            "--llave",
            str(entorno["llave"]),
            "--known-hosts",
            str(entorno["known"]),
            "--host",
            HOST,
            "--puerto",
            "22",
        ],
        capture_output=True,
        text=True,
        env={**os.environ, "PATH": f"{entorno['bin']}:{os.environ['PATH']}"},
        timeout=60,
        check=False,
    )
    assert resultado.returncode == 2
    assert "--sha256-instalador" in resultado.stderr
    assert not entorno["registro"].exists(), "ssh no debería haberse invocado"


def test_instalador_distinto_al_del_commit_no_se_envia(entorno: dict[str, Path]) -> None:
    resultado = _correr(entorno, "--sha256-instalador", "0" * 64)
    assert resultado.returncode == 2
    assert "no es el de" in resultado.stderr
    assert not entorno["registro"].exists(), "ssh no debería haberse invocado"


def test_sha256_del_instalador_mal_formado_no_se_envia(entorno: dict[str, Path]) -> None:
    resultado = _correr(entorno, "--sha256-instalador", "ABC")
    assert resultado.returncode == 2
    assert not entorno["registro"].exists()
