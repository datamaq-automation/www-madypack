"""Compuertas de scripts/desplegar-produccion.sh (el disparador local de producción).

Se arma un repo real con un remoto `origin`, una rama `main` con dos commits y una rama de trabajo
aparte. `gh` y `ssh` son dobles: gh devuelve las corridas del CI que dicte cada prueba y "baja" un
artefacto preparado; ssh solo registra a qué destino se conectó. Nada toca GitHub ni un servidor.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[3]
INSTALAR = RAIZ / "deploy" / "instalar.sh"
SHA_INSTALADOR = hashlib.sha256(INSTALAR.read_bytes()).hexdigest()
HOST = "fake.test"
VERDE = [{"databaseId": 4242, "conclusion": "success", "event": "push", "headBranch": "main"}]

GH_DOBLE = """#!/bin/bash
echo "$*" >> "{log_gh}"
case "$1 $2" in
  "run list") printf '%s' "$FAKE_RUNS" ;;
  "run download")
    [ -z "${{FAKE_SIN_ARTEFACTO:-}}" ] || exit 1
    destino=""
    while [ $# -gt 0 ]; do
      case "$1" in --dir) destino="$2"; shift 2 ;; *) shift ;; esac
    done
    cp "$FAKE_ARTEFACTO"/* "$destino"/ ;;
  *) exit 1 ;;
esac
"""

SSH_DOBLE = """#!/bin/bash
printf '%s\\n' "$@" > "{log_ssh}"
cat > /dev/null
exit "${{FAKE_SSH_RC:-0}}"
"""


@dataclass
class Entorno:
    base: Path
    clon: Path
    bin: Path
    llave: Path
    known: Path
    log_gh: Path
    log_ssh: Path
    c1: str
    c2: str
    lateral: str


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        [
            "git",
            "-C",
            str(repo),
            "-c",
            "user.name=prueba",
            "-c",
            "user.email=p@ejemplo.test",
            *args,
        ],
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
    ).stdout.strip()


def _commit(repo: Path, nombre: str) -> str:
    (repo / nombre).write_text(nombre, encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", f"commit {nombre}")
    return _git(repo, "rev-parse", "HEAD")


@pytest.fixture
def entorno(tmp_path: Path) -> Entorno:
    origen = tmp_path / "origen.git"
    subprocess.run(
        ["git", "init", "-q", "--bare", "-b", "main", str(origen)], check=True, timeout=60
    )
    clon = tmp_path / "clon"
    subprocess.run(["git", "clone", "-q", str(origen), str(clon)], check=True, timeout=60)
    _git(clon, "checkout", "-q", "-B", "main")
    # verificar-instalador.sh lee deploy/instalar.sh del commit: cada commit lo trae.
    (clon / "deploy").mkdir()
    shutil.copy(INSTALAR, clon / "deploy" / "instalar.sh")
    c1 = _commit(clon, "uno")
    c2 = _commit(clon, "dos")
    _git(clon, "push", "-q", "origin", "main")
    _git(clon, "checkout", "-q", "-b", "trabajo")
    lateral = _commit(clon, "lateral")
    _git(clon, "push", "-q", "origin", "trabajo")
    _git(clon, "checkout", "-q", "main")

    (clon / "scripts").mkdir()
    for script in ("desplegar-produccion.sh", "desplegar-staging.sh", "verificar-instalador.sh"):
        destino = clon / "scripts" / script
        shutil.copy(RAIZ / "scripts" / script, destino)
        destino.chmod(0o755)

    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    log_gh = tmp_path / "gh.log"
    log_ssh = tmp_path / "ssh.log"
    (bin_dir / "gh").write_text(GH_DOBLE.format(log_gh=log_gh), encoding="utf-8")
    (bin_dir / "ssh").write_text(SSH_DOBLE.format(log_ssh=log_ssh), encoding="utf-8")
    for doble in ("gh", "ssh"):
        (bin_dir / doble).chmod(0o755)

    llave = tmp_path / "llave_falsa"
    llave.write_text("-----LLAVE FALSA DE PRODUCCION-----\n", encoding="utf-8")
    llave.chmod(0o600)
    known = tmp_path / "known_hosts"
    known.write_text(f"{HOST} ssh-ed25519 AAAAFALSA\n", encoding="utf-8")
    return Entorno(tmp_path, clon, bin_dir, llave, known, log_gh, log_ssh, c1, c2, lateral)


def _artefacto(e: Entorno, commit: str, *, alterar: bool = False) -> Path:
    carpeta = e.base / f"artefacto-{commit[:8]}"
    carpeta.mkdir(exist_ok=True)
    nombre = f"madypack-backend-{commit}.tar.gz"
    paquete = carpeta / nombre
    paquete.write_bytes(b"paquete de prueba, no se instala")
    (carpeta / f"{nombre}.sha256").write_text(
        f"{hashlib.sha256(paquete.read_bytes()).hexdigest()}  {nombre}\n", encoding="utf-8"
    )
    if alterar:
        with paquete.open("ab") as f:
            f.write(b"x")
    return carpeta


def _correr(
    e: Entorno,
    *extra: str,
    corridas: list[dict[str, object]] | None = None,
    artefacto: Path | None = None,
    entrada: str = "DESPLEGAR\n",
    **entorno_extra: str,
) -> subprocess.CompletedProcess[str]:
    if "--sha256-instalador" not in extra:
        extra = (*extra, "--sha256-instalador", SHA_INSTALADOR)
    entorno = {
        **os.environ,
        "PATH": f"{e.bin}:{os.environ['PATH']}",
        "FAKE_RUNS": json.dumps(VERDE if corridas is None else corridas),
        "FAKE_ARTEFACTO": str(artefacto if artefacto is not None else _artefacto(e, e.c2)),
        **entorno_extra,
    }
    return subprocess.run(
        [
            str(e.clon / "scripts" / "desplegar-produccion.sh"),
            "--llave",
            str(e.llave),
            "--known-hosts",
            str(e.known),
            "--host",
            HOST,
            "--puerto",
            "22",
            *extra,
        ],
        capture_output=True,
        text=True,
        input=entrada,
        env=entorno,
        cwd=e.clon,
        timeout=120,
        check=False,
    )


def _ssh_destino_y_comando(e: Entorno) -> tuple[str, str]:
    argumentos = e.log_ssh.read_text(encoding="utf-8").splitlines()
    return argumentos[-2], argumentos[-1]


def test_despliega_la_punta_de_main_a_la_cuenta_de_produccion(entorno: Entorno) -> None:
    resultado = _correr(entorno)
    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    assert _ssh_destino_y_comando(entorno) == (f"deploy-madypack@{HOST}", entorno.c2)
    assert "PRODUCCIÓN" in resultado.stdout
    assert entorno.c2 in resultado.stdout
    # Pregunta al CI por ese commit y por el workflow ci.yml.
    consulta = entorno.log_gh.read_text(encoding="utf-8")
    assert f"--commit {entorno.c2}" in consulta
    assert "--workflow ci.yml" in consulta


def test_acepta_un_commit_anterior_de_main(entorno: Entorno) -> None:
    resultado = _correr(entorno, "--commit", entorno.c1, artefacto=_artefacto(entorno, entorno.c1))
    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    assert _ssh_destino_y_comando(entorno) == (f"deploy-madypack@{HOST}", entorno.c1)


def test_un_commit_de_una_rama_de_trabajo_no_se_despliega(entorno: Entorno) -> None:
    resultado = _correr(
        entorno, "--commit", entorno.lateral, artefacto=_artefacto(entorno, entorno.lateral)
    )
    assert resultado.returncode == 2
    assert "NO pertenece a origin/main" in resultado.stderr
    assert not entorno.log_ssh.exists()
    assert not entorno.log_gh.exists(), "ni siquiera debe consultar a GitHub"


def test_ci_en_rojo_no_se_despliega(entorno: Entorno) -> None:
    rojo = [{"databaseId": 7, "conclusion": "failure", "event": "push", "headBranch": "main"}]
    resultado = _correr(entorno, corridas=rojo)
    assert resultado.returncode == 2
    assert "no hay una corrida del CI en verde" in resultado.stderr
    assert not entorno.log_ssh.exists()


@pytest.mark.parametrize(
    "corrida",
    [
        {"databaseId": 8, "conclusion": "success", "event": "pull_request", "headBranch": "main"},
        {"databaseId": 9, "conclusion": "success", "event": "push", "headBranch": "develop"},
        {"databaseId": 10, "conclusion": None, "event": "push", "headBranch": "main"},
    ],
)
def test_solo_cuenta_un_push_a_main_terminado_en_verde(
    entorno: Entorno, corrida: dict[str, object]
) -> None:
    resultado = _correr(entorno, corridas=[corrida])
    assert resultado.returncode == 2
    assert not entorno.log_ssh.exists()


def test_sin_corridas_no_se_despliega(entorno: Entorno) -> None:
    resultado = _correr(entorno, corridas=[])
    assert resultado.returncode == 2
    assert not entorno.log_ssh.exists()


def test_artefacto_vencido_no_se_despliega(entorno: Entorno) -> None:
    resultado = _correr(entorno, FAKE_SIN_ARTEFACTO="1")
    assert resultado.returncode == 2
    assert "venció" in resultado.stderr
    assert not entorno.log_ssh.exists()


def test_paquete_alterado_no_se_envia(entorno: Entorno) -> None:
    resultado = _correr(entorno, artefacto=_artefacto(entorno, entorno.c2, alterar=True))
    assert resultado.returncode == 2
    assert "SHA256" in resultado.stderr
    assert not entorno.log_ssh.exists()
    # Se detecta antes de pedir la confirmación: el dueño no llega a ver "Se va a desplegar".
    assert "Se va a desplegar" not in resultado.stdout


@pytest.mark.parametrize("entrada", ["no\n", "desplegar\n", "", "DESPLEGAR YA\n"])
def test_sin_la_palabra_exacta_no_se_envia_nada(entorno: Entorno, entrada: str) -> None:
    resultado = _correr(entorno, entrada=entrada)
    assert resultado.returncode == 3
    assert "Cancelado" in resultado.stderr
    assert not entorno.log_ssh.exists()


def test_simular_no_pide_confirmacion_ni_se_conecta(entorno: Entorno) -> None:
    resultado = _correr(entorno, "--simular", entrada="")
    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    assert "--simular" in resultado.stdout
    assert not entorno.log_ssh.exists()


def test_si_el_instalador_falla_el_codigo_es_1(entorno: Entorno) -> None:
    resultado = _correr(entorno, FAKE_SSH_RC="1")
    assert resultado.returncode == 1
    assert "falló" in resultado.stderr


@pytest.mark.parametrize("commit", ["abc", "G" * 40, "a" * 39, "a" * 41])
def test_commit_con_formato_invalido_se_rechaza(entorno: Entorno, commit: str) -> None:
    resultado = _correr(entorno, "--commit", commit)
    assert resultado.returncode == 2
    assert not entorno.log_ssh.exists()


def test_commit_inexistente_se_rechaza(entorno: Entorno) -> None:
    resultado = _correr(entorno, "--commit", "f" * 40)
    assert resultado.returncode == 2
    assert "no existe" in resultado.stderr


@pytest.mark.parametrize("faltante", ["--llave", "--known-hosts", "--host", "--puerto"])
def test_los_argumentos_obligatorios_no_tienen_valor_por_defecto(
    entorno: Entorno, faltante: str
) -> None:
    argumentos = {
        "--llave": str(entorno.llave),
        "--known-hosts": str(entorno.known),
        "--host": HOST,
        "--puerto": "22",
    }
    del argumentos[faltante]
    comando = [str(entorno.clon / "scripts" / "desplegar-produccion.sh")]
    for clave, valor in argumentos.items():
        comando += [clave, valor]
    resultado = subprocess.run(
        comando, capture_output=True, text=True, input="DESPLEGAR\n", cwd=entorno.clon, timeout=60
    )
    assert resultado.returncode == 2
    assert f"falta {faltante}" in resultado.stderr


def test_la_llave_no_aparece_en_la_salida(entorno: Entorno) -> None:
    resultado = _correr(entorno)
    assert "LLAVE FALSA" not in resultado.stdout + resultado.stderr


def test_sin_sha_del_instalador_no_arranca(entorno: Entorno) -> None:
    comando = [str(entorno.clon / "scripts" / "desplegar-produccion.sh")]
    comando += ["--llave", str(entorno.llave), "--known-hosts", str(entorno.known)]
    comando += ["--host", HOST, "--puerto", "22", "--simular"]
    sin_sha = subprocess.run(
        comando,
        capture_output=True,
        text=True,
        env={**os.environ, "PATH": f"{entorno.bin}:{os.environ['PATH']}"},
        cwd=entorno.clon,
        timeout=60,
        check=False,
    )
    assert sin_sha.returncode == 2
    assert "falta --sha256-instalador" in sin_sha.stderr
    assert not entorno.log_gh.exists(), "sin el sha no debe consultar a GitHub"


@pytest.mark.parametrize("valor", ["abc", "A" * 64, "0" * 63])
def test_sha_con_formato_invalido_se_rechaza(entorno: Entorno, valor: str) -> None:
    resultado = _correr(entorno, "--sha256-instalador", valor)
    assert resultado.returncode == 2
    assert "--sha256-instalador debe tener 64" in resultado.stderr
    assert not entorno.log_ssh.exists()


def test_instalador_distinto_frena_antes_de_bajar_el_paquete(entorno: Entorno) -> None:
    resultado = _correr(entorno, "--sha256-instalador", "0" * 64)
    assert resultado.returncode == 2
    assert "NO coincide" in resultado.stderr
    assert "actualizarlo antes de desplegar" in resultado.stderr
    assert "no se envió nada" in resultado.stderr
    assert not entorno.log_ssh.exists()
    # La compuerta va antes de bajar el artefacto y de pedir la confirmación.
    assert "run download" not in entorno.log_gh.read_text(encoding="utf-8")
    assert "Se va a desplegar" not in resultado.stdout
