# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/deploy/test_authorized_keys.py
"""La línea command= de deploy/authorized_keys.ejemplo, ejecutada como lo hace sshd.

sshd no pasa el command= por un ssh simulado: ejecuta `/bin/sh -c "<command>"` con
SSH_ORIGINAL_COMMAND en el entorno. Aquí se hace exactamente eso, con la cadena extraída del
archivo real. Solo se cambian las rutas absolutas del servidor por rutas de prueba, y
MADY_USAR_SUDO=0 (el sudo real no existe aquí).
"""

from __future__ import annotations

import hashlib
import io
import subprocess
import tarfile
from pathlib import Path

import pytest

from tests.deploy.comando_forzado import adaptar_a_prueba, leer_command

RAIZ = Path(__file__).resolve().parents[2]
WRAPPER = RAIZ / "deploy" / "wrapper-ssh.sh"
A = "a" * 40
PATH = "/usr/sbin:/usr/bin:/sbin:/bin"


@pytest.fixture
def prueba(tmp_path: Path) -> dict[str, Path]:
    incoming = tmp_path / "incoming"
    incoming.mkdir()
    llamadas = tmp_path / "llamadas.txt"
    instalador = tmp_path / "instalador-doble"
    instalador.write_text(f'#!/bin/sh\necho "$1" >> "{llamadas}"\nexit 0\n', encoding="utf-8")
    instalador.chmod(0o755)
    return {"tmp": tmp_path, "incoming": incoming, "llamadas": llamadas, "instalador": instalador}


def _command(prueba: dict[str, Path]) -> str:
    return adaptar_a_prueba(leer_command(), WRAPPER, prueba["instalador"], prueba["incoming"])


def _sshd(
    prueba: dict[str, Path], cliente: str | None, stdin: bytes = b""
) -> subprocess.CompletedProcess[bytes]:
    """Lo que hace sshd: /bin/sh -c "<command>" con SSH_ORIGINAL_COMMAND (si hay comando)."""
    entorno = {"PATH": PATH, "HOME": str(prueba["tmp"]), "USER": "deploy-madypack-staging"}
    if cliente is not None:
        entorno["SSH_ORIGINAL_COMMAND"] = cliente
    return subprocess.run(
        ["/bin/sh", "-c", _command(prueba)],
        input=stdin,
        env=entorno,
        capture_output=True,
        timeout=60,
        check=False,
    )


def _paquete(commit: str) -> bytes:
    nombre = f"madypack-backend-{commit}.tar.gz"
    contenido = b"ficticio"
    sumatoria = f"{hashlib.sha256(contenido).hexdigest()}  {nombre}\n".encode()
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w") as tar:
        for ruta, datos in ((nombre, contenido), (f"{nombre}.sha256", sumatoria)):
            info = tarfile.TarInfo(ruta)
            info.size = len(datos)
            tar.addfile(info, io.BytesIO(datos))
    return buffer.getvalue()


def test_el_command_del_archivo_real_reenvia_el_commit(prueba: dict[str, Path]) -> None:
    comando = leer_command()
    assert 'SSH_ORIGINAL_COMMAND="$SSH_ORIGINAL_COMMAND"' in comando


def test_commit_valido_llega_al_instalador_por_el_command_real(prueba: dict[str, Path]) -> None:
    resultado = _sshd(prueba, A, stdin=_paquete(A))
    assert resultado.returncode == 0, resultado.stderr
    assert prueba["llamadas"].read_text().split() == [A]


def test_sin_reenvio_el_wrapper_no_recibe_el_commit(prueba: dict[str, Path]) -> None:
    """Regresión: el command= anterior (sin reenviar la variable) rechaza un commit válido."""
    anterior = _command(prueba).replace('SSH_ORIGINAL_COMMAND="$SSH_ORIGINAL_COMMAND" ', "")
    entorno = {"PATH": PATH, "SSH_ORIGINAL_COMMAND": A}
    resultado = subprocess.run(
        ["/bin/sh", "-c", anterior],
        input=_paquete(A),
        env=entorno,
        capture_output=True,
        timeout=60,
        check=False,
    )
    assert resultado.returncode == 2
    assert not prueba["llamadas"].exists()


HOSTILES = [
    "; id",
    "$(id)",
    "`id`",
    '"x"',
    "' ; id '",
    "",
    "a" * 41,
    f"{A}; touch MARCA",
    f"$(touch MARCA){A}",
    '"; touch MARCA; "',
]


@pytest.mark.parametrize("cliente", HOSTILES)
def test_valores_hostiles_no_ejecutan_nada_y_salen_con_2(
    prueba: dict[str, Path], cliente: str
) -> None:
    marca = prueba["tmp"] / "MARCA"
    # La marca vive en el directorio de trabajo: si algo ejecutara "touch MARCA" aparecería aquí.
    resultado = subprocess.run(
        ["/bin/sh", "-c", _command(prueba)],
        input=b"",
        env={"PATH": PATH, "SSH_ORIGINAL_COMMAND": cliente},
        cwd=prueba["tmp"],
        capture_output=True,
        timeout=60,
        check=False,
    )
    assert resultado.returncode == 2, resultado.stderr
    assert not marca.exists()
    assert not prueba["llamadas"].exists()
