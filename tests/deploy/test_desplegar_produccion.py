# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/deploy/test_desplegar_produccion.py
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

RAIZ = Path(__file__).resolve().parents[2]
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
cat > "{log_ssh}.stdin"
exit "${{FAKE_SSH_RC:-0}}"
"""

# ci.sh de prueba, dentro del clon: registra la corrida y sale con FAKE_CI_RC (0 por defecto).
CI_DOBLE = """#!/bin/bash
echo ci >> "{log_ci}"
exit "${{FAKE_CI_RC:-0}}"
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
    log_ci: Path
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
    # Los scripts van en el primer commit: el modo por defecto exige un árbol limpio.
    (clon / "scripts").mkdir()
    for script in (
        "desplegar-produccion.sh",
        "desplegar-staging.sh",
        "verificar-instalador.sh",
        "empaquetar.sh",
    ):
        destino = clon / "scripts" / script
        shutil.copy(RAIZ / "scripts" / script, destino)
        destino.chmod(0o755)
    log_ci = tmp_path / "ci.log"
    (clon / "scripts" / "ci.sh").write_text(CI_DOBLE.format(log_ci=log_ci), encoding="utf-8")
    (clon / "scripts" / "ci.sh").chmod(0o755)
    # empaquetar.sh exige los assets del sitio (static/ pasa a public/assets/).
    (clon / "static" / "css").mkdir(parents=True)
    (clon / "static" / "css" / "inicio.css").write_text("body{}\n", encoding="utf-8")
    (clon / "static" / "css" / "componentes.css").write_text("body{}\n", encoding="utf-8")
    (clon / "static" / "js" / "asistente").mkdir(parents=True)
    (clon / "static" / "js" / "asistente" / "asistente.js").write_text(
        "export {};\n", encoding="utf-8"
    )
    c1 = _commit(clon, "uno")
    c2 = _commit(clon, "dos")
    _git(clon, "push", "-q", "origin", "main")
    _git(clon, "checkout", "-q", "-b", "trabajo")
    lateral = _commit(clon, "lateral")
    _git(clon, "push", "-q", "origin", "trabajo")
    _git(clon, "checkout", "-q", "main")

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
    return Entorno(tmp_path, clon, bin_dir, llave, known, log_gh, log_ssh, log_ci, c1, c2, lateral)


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
    artefacto_ci: bool = True,
    **entorno_extra: str,
) -> subprocess.CompletedProcess[str]:
    """Corre el script. Por defecto en modo --artefacto-ci (las pruebas de la compuerta de GitHub);
    artefacto_ci=False usa el modo por defecto, que arma el paquete localmente con ci.sh."""
    if "--sha256-instalador" not in extra:
        extra = (*extra, "--sha256-instalador", SHA_INSTALADOR)
    if artefacto_ci:
        extra = ("--artefacto-ci", *extra)
    entorno = {
        **os.environ,
        "PATH": f"{e.bin}:{os.environ['PATH']}",
        "FAKE_RUNS": json.dumps(VERDE if corridas is None else corridas),
        "FAKE_ARTEFACTO": str(artefacto if artefacto is not None else _artefacto(e, e.c2)),
        "FAKE_CI_RC": "0",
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


# --- Modo por defecto: paquete local y compuertas con ci.sh (sin GitHub) --------------------------


def _paquete_enviado(e: Entorno) -> tuple[dict[str, bytes], str]:
    """Lo que el script mandó por ssh (tar con el paquete y su .sha256) y el nombre del paquete."""
    import io
    import tarfile

    datos = (e.log_ssh.parent / "ssh.log.stdin").read_bytes()
    archivos: dict[str, bytes] = {}
    with tarfile.open(fileobj=io.BytesIO(datos), mode="r:") as tar:
        for miembro in tar.getmembers():
            archivos[miembro.name] = tar.extractfile(miembro).read()  # type: ignore[union-attr]
    nombre = next(n for n in archivos if n.endswith(".tar.gz"))
    return archivos, nombre


def test_local_arma_el_paquete_del_commit_sin_consultar_github(entorno: Entorno) -> None:
    resultado = _correr(entorno, artefacto_ci=False)
    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    assert _ssh_destino_y_comando(entorno) == (f"deploy-madypack@{HOST}", entorno.c2)
    # Sin el modo --artefacto-ci no hay nada que pedirle a GitHub, ni corrida ni artefacto.
    assert not entorno.log_gh.exists()
    assert entorno.log_ci.exists(), "el CI local tiene que correr"

    archivos, nombre = _paquete_enviado(entorno)
    assert nombre == f"madypack-backend-{entorno.c2}.tar.gz"
    assert f"{nombre}.sha256" in archivos
    # El paquete enviado es el de git archive del commit, con VERSION = commit.
    import io
    import tarfile

    with tarfile.open(fileobj=io.BytesIO(archivos[nombre]), mode="r:gz") as tar:
        # tar -C carpeta . deja los nombres con "./": se comparan sin ese prefijo.
        nombres = {n.removeprefix("./") for n in tar.getnames()}
        version = tar.extractfile("./VERSION").read().decode().strip()  # type: ignore[union-attr]
        assert version == entorno.c2
        assert "scripts/desplegar-produccion.sh" in nombres


def test_local_el_sha_del_paquete_enviado_coincide(entorno: Entorno) -> None:
    resultado = _correr(entorno, artefacto_ci=False)
    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    archivos, nombre = _paquete_enviado(entorno)
    esperado = archivos[f"{nombre}.sha256"].decode().split()[0]
    assert hashlib.sha256(archivos[nombre]).hexdigest() == esperado


def test_local_no_necesita_el_artefacto_del_ci(entorno: Entorno) -> None:
    resultado = _correr(entorno, artefacto_ci=False, FAKE_SIN_ARTEFACTO="1")
    assert resultado.returncode == 0, resultado.stdout + resultado.stderr


def test_local_acepta_un_commit_anterior_si_HEAD_esta_ahi(entorno: Entorno) -> None:
    _git(entorno.clon, "checkout", "-q", entorno.c1)
    resultado = _correr(entorno, "--commit", entorno.c1, artefacto_ci=False)
    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    assert _ssh_destino_y_comando(entorno) == (f"deploy-madypack@{HOST}", entorno.c1)


def test_local_un_commit_distinto_de_HEAD_frena_sin_correr_el_ci(entorno: Entorno) -> None:
    resultado = _correr(entorno, "--commit", entorno.c1, artefacto_ci=False)
    assert resultado.returncode == 2
    assert "HEAD no está en" in resultado.stderr
    assert not entorno.log_ci.exists()
    assert not entorno.log_ssh.exists()


def test_local_un_commit_de_una_rama_de_trabajo_no_se_despliega(entorno: Entorno) -> None:
    resultado = _correr(entorno, "--commit", entorno.lateral, artefacto_ci=False)
    assert resultado.returncode == 2
    assert "NO pertenece a origin/main" in resultado.stderr
    assert not entorno.log_ci.exists()
    assert not entorno.log_ssh.exists()


def test_local_ci_en_rojo_no_se_envia(entorno: Entorno) -> None:
    resultado = _correr(entorno, artefacto_ci=False, FAKE_CI_RC="1")
    assert resultado.returncode == 2
    assert "CI local" in resultado.stderr and "no se despliega" in resultado.stderr
    assert entorno.log_ci.exists()
    assert not entorno.log_ssh.exists()
    assert "Se va a desplegar" not in resultado.stdout


def test_local_arbol_con_cambios_sin_commitear_no_se_despliega(entorno: Entorno) -> None:
    (entorno.clon / "uno").write_text("cambio sin commitear\n", encoding="utf-8")
    resultado = _correr(entorno, artefacto_ci=False)
    assert resultado.returncode == 2
    assert "cambios sin commitear" in resultado.stderr
    assert not entorno.log_ci.exists()
    assert not entorno.log_ssh.exists()


def test_local_instalador_distinto_frena_antes_del_ci(entorno: Entorno) -> None:
    resultado = _correr(entorno, "--sha256-instalador", "0" * 64, artefacto_ci=False)
    assert resultado.returncode == 2
    assert "NO coincide" in resultado.stderr
    assert not entorno.log_ci.exists(), "el instalador se verifica antes de correr el CI"
    assert not entorno.log_ssh.exists()


def test_local_sin_la_palabra_exacta_no_se_envia_nada(entorno: Entorno) -> None:
    resultado = _correr(entorno, artefacto_ci=False, entrada="no\n")
    assert resultado.returncode == 3
    assert "Cancelado" in resultado.stderr
    assert not entorno.log_ssh.exists()


def test_local_simular_corre_las_compuertas_y_no_se_conecta(entorno: Entorno) -> None:
    resultado = _correr(entorno, "--simular", artefacto_ci=False, entrada="")
    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    assert entorno.log_ci.exists()
    assert "--simular" in resultado.stdout
    assert not entorno.log_ssh.exists()


def test_local_no_requiere_gh_ni_python3_en_el_chequeo(entorno: Entorno) -> None:
    """El modo por defecto no exige gh: el chequeo de comandos solo mira git, tar y sha256sum."""
    texto = (RAIZ / "scripts" / "desplegar-produccion.sh").read_text(encoding="utf-8")
    assert 'requeridos="git tar sha256sum"' in texto


def test_artefacto_ci_sigue_disponible_y_no_corre_el_ci_local(entorno: Entorno) -> None:
    resultado = _correr(entorno)
    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    assert not entorno.log_ci.exists()
    assert "--workflow ci.yml" in entorno.log_gh.read_text(encoding="utf-8")
