# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/deploy/test_despliegue_manual.py
"""Flujo completo del primer despliegue manual, con los scripts reales:
empaquetar.sh -> desplegar-staging.sh -> ssh simulado -> wrapper-ssh.sh -> instalar.sh
-> release activo.

El ssh es un doble: ejecuta el wrapper real con las variables que authorized_keys fija en el
command= (env -i PATH=... MADY_INCOMING=... MADY_INSTALADOR=...). El instalador corre con un
entorno que fija un doble de sudo. systemctl y /api/health son dobles locales. Nada toca un
servidor real."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

from tests.deploy.comando_forzado import adaptar_a_prueba, leer_command
from tests.deploy.venv_doble import prepopular_venv

RAIZ = Path(__file__).resolve().parents[2]
EMPAQUETAR = RAIZ / "scripts" / "empaquetar.sh"
DESPLEGAR = RAIZ / "scripts" / "desplegar-staging.sh"
WRAPPER = RAIZ / "deploy" / "wrapper-ssh.sh"
INSTALAR = RAIZ / "deploy" / "instalar.sh"
HOST = "fake.test"
LLAVE_FALSA = "-----LLAVE FALSA DE PRUEBA-----\n"

SYSTEMCTL_DOBLE = """#!/bin/sh
echo "$*" >> "$FAKE_LOG"
activo=$(basename "$(readlink "$MADY_RAIZ/current")")
if [ "$activo" = "$FAKE_FALLA" ]; then
  printf '%s' "0000000000000000000000000000000000000000" > "$FAKE_SERVIDO"
else
  printf '%s' "$activo" > "$FAKE_SERVIDO"
fi
"""

SSH_DOBLE = """#!/bin/bash
# Doble de ssh: sshd ejecuta `/bin/sh -c "<command>"` con SSH_ORIGINAL_COMMAND en el entorno. El
# command= es el de deploy/authorized_keys.ejemplo, con solo las rutas cambiadas a las de la prueba.
comando=""
destino=""
while [ $# -gt 0 ]; do
  case "$1" in
    -i|-p|-o) shift 2 ;;
    -*) shift ;;
    *) destino="$1"; comando="${{2:-}}"; break ;;
  esac
done
[ "$destino" = "deploy-madypack-staging@{host}" ] \
  || {{ echo "ssh doble: destino inesperado" >&2; exit 255; }}
export SSH_ORIGINAL_COMMAND="$comando"
exec /bin/sh -c "$(cat '{cmdfile}')"
"""

INSTALADOR_DOBLE = """#!/bin/bash
# Lo que haría sudo con el entorno de /etc/madypack-staging/instalar.env (fijado aquí).
export MADY_RAIZ="{raiz}"
export MADY_SERVICIO="staging-madypack.service"
export MADY_PUERTO="{puerto}"
export MADY_INCOMING="{incoming}"
export MADY_CONSERVAR="3"
export MADY_PYTHON="{python}"
export MADY_SYSTEMCTL="{systemctl}"
export MADY_USAR_SUDO="0"
export MADY_SALUD_URL="http://127.0.0.1:{puerto}/api/health"
export MADY_ESPERA="0"
export MADY_REINTENTOS="2"
export FAKE_LOG="{log}"
export FAKE_SERVIDO="{servido}"
export FAKE_FALLA="$(cat '{falla}' 2>/dev/null || echo ninguno)"
exec /bin/bash "{instalar}" "$@"
"""


@dataclass
class Entorno:
    base: Path
    raiz: Path
    log: Path
    bin_ssh: Path
    llave: Path
    known_hosts: Path
    falla: Path


@pytest.fixture
def entorno(tmp_path: Path):  # type: ignore[no-untyped-def]
    raiz = tmp_path / "staging"
    incoming = raiz / "incoming"
    incoming.mkdir(parents=True)
    prepopular_venv(raiz, (RAIZ / "requirements" / "requirements.txt").read_bytes())
    servido = tmp_path / "servido.txt"
    servido.write_text("", encoding="utf-8")
    log = tmp_path / "systemctl.log"
    falla = tmp_path / "falla.txt"  # commit que el servidor "no" levanta, si existe
    systemctl = tmp_path / "systemctl"
    systemctl.write_text(SYSTEMCTL_DOBLE, encoding="utf-8")
    systemctl.chmod(0o755)

    class Salud(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            if self.path != "/api/health":
                self.send_response(404)
                self.end_headers()
                return
            cuerpo = json.dumps({"estado": "ok", "commit": servido.read_text()}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(cuerpo)

        def log_message(self, *args: object) -> None:
            return

    servidor = HTTPServer(("127.0.0.1", 0), Salud)
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    puerto = int(servidor.server_address[1])

    doble = tmp_path / "instalador-doble.sh"
    doble.write_text(
        INSTALADOR_DOBLE.format(
            raiz=raiz,
            puerto=puerto,
            incoming=incoming,
            python=sys.executable,
            systemctl=systemctl,
            log=log,
            servido=servido,
            falla=falla,
            instalar=INSTALAR,
        ),
        encoding="utf-8",
    )
    doble.chmod(0o755)

    bin_ssh = tmp_path / "bin"
    bin_ssh.mkdir()
    ssh = bin_ssh / "ssh"
    cmdfile = tmp_path / "command.txt"
    cmdfile.write_text(adaptar_a_prueba(leer_command(), WRAPPER, doble, incoming), encoding="utf-8")
    ssh.write_text(SSH_DOBLE.format(host=HOST, cmdfile=cmdfile), encoding="utf-8")
    ssh.chmod(0o755)

    llave = tmp_path / "llave_falsa"
    llave.write_text(LLAVE_FALSA, encoding="utf-8")
    llave.chmod(0o600)
    known = tmp_path / "known_hosts"
    known.write_text(f"{HOST} ssh-ed25519 AAAAFALSA\n", encoding="utf-8")

    try:
        yield Entorno(tmp_path, raiz, log, bin_ssh, llave, known, falla)
    finally:
        servidor.shutdown()
        servidor.server_close()


def _empaquetar(e: Entorno, commit: str = "HEAD", repo: Path = RAIZ) -> tuple[Path, str]:
    # Carpeta de salida propia de cada llamada: si se reutiliza, el glob puede devolver el paquete
    # de otra llamada (el orden de archivos cambia entre máquinas).
    salida = Path(tempfile.mkdtemp(dir=e.base, prefix="salida-"))
    resultado = subprocess.run(
        [
            str(repo / "scripts" / "empaquetar.sh"),
            commit,
            "--salida",
            str(salida),
            "--permitir-sucio",
        ],
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert resultado.returncode == 0, resultado.stderr
    paquete = next(salida.glob("madypack-backend-*.tar.gz"))
    coincidencia = re.search(r"madypack-backend-([0-9a-f]{40})", paquete.name)
    assert coincidencia is not None
    return paquete, coincidencia.group(1)


def _sha_instalador(paquete: Path, repo: Path = RAIZ) -> str:
    """SHA256 de deploy/instalar.sh del commit del paquete (lo que DevOps informaría)."""
    commit = re.search(r"madypack-backend-([0-9a-f]{40})", paquete.name)
    if commit is None:
        return "0" * 64  # nombre inválido: el script corta antes de comparar
    fuente = subprocess.run(
        ["git", "show", f"{commit.group(1)}:deploy/instalar.sh"],
        cwd=repo,
        capture_output=True,
        check=True,
    ).stdout
    return hashlib.sha256(fuente).hexdigest()


def _desplegar(e: Entorno, paquete: Path, repo: Path = RAIZ) -> subprocess.CompletedProcess[str]:
    entorno = {**os.environ, "PATH": f"{e.bin_ssh}:{os.environ['PATH']}"}
    return subprocess.run(
        [
            str(repo / "scripts" / "desplegar-staging.sh"),
            str(paquete),
            "--llave",
            str(e.llave),
            "--known-hosts",
            str(e.known_hosts),
            "--host",
            HOST,
            "--puerto",
            "22",
            "--sha256-instalador",
            _sha_instalador(paquete, repo),
        ],
        capture_output=True,
        text=True,
        env=entorno,
        timeout=180,
        check=False,
    )


def _activo(e: Entorno) -> str | None:
    enlace = e.raiz / "current"
    return os.path.basename(os.readlink(enlace)) if enlace.is_symlink() else None


def test_flujo_completo_deja_el_release_activo(entorno: Entorno) -> None:
    paquete, commit = _empaquetar(entorno)
    resultado = _desplegar(entorno, paquete)
    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    assert "Instalador: OK" in resultado.stdout
    assert _activo(entorno) == commit
    assert (entorno.raiz / "releases" / commit / "requirements" / "requirements.txt").is_file()
    release = entorno.raiz / "releases" / commit
    assert not [p for p in release.rglob("*") if p.stat().st_mode & 0o022]


def test_la_llave_no_aparece_en_la_salida(entorno: Entorno) -> None:
    paquete, _ = _empaquetar(entorno)
    resultado = _desplegar(entorno, paquete)
    assert "LLAVE FALSA" not in resultado.stdout + resultado.stderr


def test_fallo_del_chequeo_revierte_y_sale_con_1(entorno: Entorno) -> None:
    primero, commit_1 = _empaquetar(entorno)
    assert _desplegar(entorno, primero).returncode == 0
    # Segundo release con un commit distinto: un clon temporal con un commit extra, para no depender
    # del historial (los commits viejos no traen requirements-pip.txt).
    clon = entorno.base / "clon"
    subprocess.run(["git", "clone", "-q", str(RAIZ), str(clon)], check=True, timeout=120)
    subprocess.run(
        [
            "git",
            "-C",
            str(clon),
            "-c",
            "user.name=prueba",
            "-c",
            "user.email=prueba@ejemplo.test",
            "commit",
            "--allow-empty",
            "-q",
            "-m",
            "commit de prueba para el rollback",
        ],
        check=True,
        timeout=60,
    )
    # El commit del clon es nuevo: su hash no puede ser el del origen. Si el empaquetado devolviera
    # otro commit, sería que tomó un paquete viejo, no que el clon no hizo commit.
    commit_clon = subprocess.run(
        ["git", "-C", str(clon), "rev-parse", "HEAD"],
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
    ).stdout.strip()
    assert commit_clon != commit_1, "el clon no creó su commit extra"
    segundo, commit_2 = _empaquetar(entorno, "HEAD", repo=clon)
    assert commit_2 == commit_clon, "el empaquetado del clon no tomó su HEAD"
    assert commit_1 != commit_2
    entorno.falla.write_text(commit_2, encoding="utf-8")
    # Los scripts del clon son los del commit; se usan los de este árbol (con la compuerta nueva).
    shutil.copytree(RAIZ / "scripts", clon / "scripts", dirs_exist_ok=True)
    resultado = _desplegar(entorno, segundo, repo=clon)
    assert resultado.returncode == 1
    assert "Instalador: falló (código 1)" in resultado.stderr
    assert _activo(entorno) == commit_1


def test_paquete_alterado_no_se_envia(entorno: Entorno) -> None:
    paquete, _ = _empaquetar(entorno)
    with paquete.open("ab") as f:
        f.write(b"x")  # el .sha256 ya no coincide
    resultado = _desplegar(entorno, paquete)
    assert resultado.returncode == 2
    assert "no coincide" in resultado.stderr
    assert _activo(entorno) is None


def test_nombre_de_paquete_invalido_no_se_envia(entorno: Entorno) -> None:
    paquete, _ = _empaquetar(entorno)
    raro = paquete.with_name("paquete-cualquiera.tar.gz")
    paquete.rename(raro)
    raro.with_name(raro.name + ".sha256").write_text(
        hashlib.sha256(raro.read_bytes()).hexdigest() + "  " + raro.name + "\n", encoding="utf-8"
    )
    resultado = _desplegar(entorno, raro)
    assert resultado.returncode == 2
    assert _activo(entorno) is None


def test_llave_con_permisos_abiertos_no_se_usa(entorno: Entorno) -> None:
    paquete, _ = _empaquetar(entorno)
    entorno.llave.chmod(0o644)
    resultado = _desplegar(entorno, paquete)
    assert resultado.returncode == 2
    assert "permisos demasiado abiertos" in resultado.stderr
    assert stat.S_IMODE(entorno.llave.stat().st_mode) == 0o644
