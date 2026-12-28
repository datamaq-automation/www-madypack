# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/deploy/test_wrapper.py
"""Pruebas de deploy/wrapper-ssh.sh (forced command). Sin SSH real: el stream va por stdin y el
instalador es un doble que anota su llamada y las variables sensibles que ve. Todo corre en una
carpeta temporal."""

from __future__ import annotations

import hashlib
import io
import os
import subprocess
import tarfile
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import pytest

RAIZ_REPO = Path(__file__).resolve().parents[2]
WRAPPER = RAIZ_REPO / "deploy" / "wrapper-ssh.sh"
A = "a" * 40
RUTA_LIMPIA = "/usr/sbin:/usr/bin:/sbin:/bin"


@dataclass
class Caso:
    base: Path
    incoming: Path
    llamadas: Path  # sha que recibió el instalador doble
    visto: Path  # variables sensibles que ve el instalador doble
    instalador: Path


@pytest.fixture
def caso(tmp_path: Path) -> Caso:
    incoming = tmp_path / "incoming"
    incoming.mkdir()
    llamadas = tmp_path / "llamadas.log"
    visto = tmp_path / "visto.txt"
    instalador = tmp_path / "instalador-doble"
    instalador.write_text(
        f'#!/bin/sh\necho "$1" >> "{llamadas}"\n'
        f'echo "LD_PRELOAD=${{LD_PRELOAD:-unset}}" >> "{visto}"\n'
        f'echo "BASH_ENV=${{BASH_ENV:-unset}}" >> "{visto}"\n'
        'exit "${FAKE_RC:-0}"\n',
        encoding="utf-8",
    )
    instalador.chmod(0o755)
    return Caso(tmp_path, incoming, llamadas, visto, instalador)


def _tar(miembros: Sequence[tuple[str, bytes | None, str | None]]) -> bytes:
    """Cada miembro es (nombre, contenido, destino_de_enlace).
    Con destino de enlace, el miembro es un enlace simbólico."""
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w") as tar:
        for nombre, contenido, enlace in miembros:
            info = tarfile.TarInfo(nombre)
            if enlace is not None:
                info.type = tarfile.SYMTYPE
                info.linkname = enlace
                tar.addfile(info)
                continue
            assert contenido is not None
            info.size = len(contenido)
            tar.addfile(info, io.BytesIO(contenido))
    return buffer.getvalue()


def _sumatoria(nombre: str, contenido: bytes) -> bytes:
    return f"{hashlib.sha256(contenido).hexdigest()}  {nombre}\n".encode()


def _paquete_valido(sha: str = A) -> bytes:
    nombre = f"madypack-backend-{sha}.tar.gz"
    contenido = b"ficticio-" * 10
    return _tar(
        [
            (nombre, contenido, None),
            (f"{nombre}.sha256", _sumatoria(nombre, contenido), None),
        ]
    )


def _argv(caso: Caso, sha: str, **extra: str) -> list[str]:
    """Como lo lanza authorized_keys: env -i con la configuración fijada en la línea."""
    variables = {
        "PATH": RUTA_LIMPIA,
        "SSH_ORIGINAL_COMMAND": sha,
        "MADY_INCOMING": str(caso.incoming),
        "MADY_INSTALADOR": str(caso.instalador),
        "MADY_USAR_SUDO": "0",
        "MADY_TIMEOUT_SEG": "10",
        **extra,
    }
    asignaciones = [f"{k}={v}" for k, v in variables.items()]
    return ["/usr/bin/env", "-i", *asignaciones, "/bin/bash", str(WRAPPER)]


def _correr(
    caso: Caso, stream: bytes, sha: str = A, **extra: str
) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(
        _argv(caso, sha, **extra), input=stream, capture_output=True, timeout=60, check=False
    )


def _llamadas(caso: Caso) -> list[str]:
    return caso.llamadas.read_text().split() if caso.llamadas.exists() else []


def test_paquete_valido_se_recibe_y_se_pasa_al_instalador(caso: Caso) -> None:
    resultado = _correr(caso, _paquete_valido())
    assert resultado.returncode == 0, resultado.stderr
    assert _llamadas(caso) == [A]
    assert (caso.incoming / f"madypack-backend-{A}.tar.gz").exists()
    assert (caso.incoming / f"madypack-backend-{A}.tar.gz.sha256").exists()


def test_fallo_del_instalador_limpia_incoming(caso: Caso) -> None:
    falla = caso.base / "falla"
    falla.write_text("#!/bin/sh\nexit 3\n", encoding="utf-8")
    falla.chmod(0o755)
    resultado = _correr(caso, _paquete_valido(), MADY_INSTALADOR=str(falla))
    assert resultado.returncode == 3
    assert list(caso.incoming.iterdir()) == []


@pytest.mark.parametrize(
    "sha",
    [
        "bash",
        "A" * 40,
        "a" * 39,
        "a" * 41,
        "a" * 40 + ";rm -rf /",
        "$(id)",
        "instalar " + A,
        "",
    ],
)
def test_pedido_invalido_sale_con_uso_sin_llamar_al_instalador(caso: Caso, sha: str) -> None:
    resultado = _correr(caso, _paquete_valido(), sha=sha)
    assert resultado.returncode == 2, resultado.stderr
    assert _llamadas(caso) == []


def test_tar_con_un_archivo_extra_se_rechaza(caso: Caso) -> None:
    nombre = f"madypack-backend-{A}.tar.gz"
    stream = _tar(
        [
            (nombre, b"x", None),
            (f"{nombre}.sha256", _sumatoria(nombre, b"x"), None),
            ("extra.txt", b"sobra", None),
        ]
    )
    resultado = _correr(caso, stream)
    assert resultado.returncode == 1
    assert "exactamente dos" in resultado.stderr.decode()
    assert _llamadas(caso) == []


def test_tar_sin_el_sha256_se_rechaza(caso: Caso) -> None:
    nombre = f"madypack-backend-{A}.tar.gz"
    resultado = _correr(caso, _tar([(nombre, b"x", None), ("otro.txt", b"y", None)]))
    assert resultado.returncode == 1
    assert "exactamente" in resultado.stderr.decode()


def test_nombre_distinto_al_del_commit_se_rechaza(caso: Caso) -> None:
    resultado = _correr(caso, _paquete_valido(sha="b" * 40))
    assert resultado.returncode == 1
    assert "nombres del tar" in resultado.stderr.decode()
    assert _llamadas(caso) == []


def test_enlace_dentro_del_tar_se_rechaza(caso: Caso) -> None:
    nombre = f"madypack-backend-{A}.tar.gz"
    stream = _tar(
        [
            (nombre, None, "/etc/passwd"),
            (f"{nombre}.sha256", _sumatoria(nombre, b""), None),
        ]
    )
    resultado = _correr(caso, stream)
    assert resultado.returncode == 1
    assert "archivo regular" in resultado.stderr.decode()
    assert _llamadas(caso) == []


def test_ruta_insegura_no_escribe_fuera_de_incoming(caso: Caso) -> None:
    nombre = f"madypack-backend-{A}.tar.gz"
    stream = _tar(
        [
            ("../escape.txt", b"x", None),
            (f"{nombre}.sha256", _sumatoria(nombre, b"x"), None),
        ]
    )
    resultado = _correr(caso, stream)
    assert resultado.returncode == 1
    assert not (caso.base / "escape.txt").exists()
    assert not (caso.incoming.parent / "escape.txt").exists()


def test_stream_truncado_se_rechaza(caso: Caso) -> None:
    # Corte dentro de los datos del segundo miembro: tarfile rellena a bloques de 10 KB, así que
    # cortar a la mitad dejaría los dos miembros completos.
    resultado = _correr(caso, _paquete_valido()[:1600])
    assert resultado.returncode == 1
    assert _llamadas(caso) == []


def test_stream_que_excede_el_limite_se_rechaza(caso: Caso) -> None:
    stream = _paquete_valido()
    resultado = _correr(caso, stream, MADY_LIMITE_BYTES=str(len(stream) // 2))
    assert resultado.returncode == 1
    assert "excede el límite" in resultado.stderr.decode()
    assert _llamadas(caso) == []


def test_stream_que_no_termina_se_corta_por_tiempo(caso: Caso) -> None:
    error_log = caso.base / "error-tiempo.txt"
    with error_log.open("wb") as err:
        proceso = subprocess.Popen(
            _argv(caso, A, MADY_TIMEOUT_SEG="2"),
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=err,
        )
        assert proceso.stdin is not None
        proceso.stdin.write(b"datos-incompletos")
        proceso.stdin.flush()
        # Sin cerrar stdin: el wrapper debe cortar por tiempo, no por EOF.
        try:
            codigo = proceso.wait(timeout=30)
        finally:
            if proceso.poll() is None:
                proceso.kill()
                proceso.wait()
            proceso.stdin.close()
    assert codigo == 1
    assert "tiempo agotado" in error_log.read_text()
    assert _llamadas(caso) == []


def test_entorno_hostil_no_se_usa(caso: Caso) -> None:
    """Como authorized_keys: el proceso exterior trae LD_PRELOAD, BASH_ENV y un PATH con trampas,
    y env -i los descarta antes de que corra el wrapper."""
    trampa = caso.base / "trampa"
    trampa.mkdir()
    marca = caso.base / "marca-trampa"
    for herramienta in ("tar", "head", "sha256sum", "sudo", "timeout"):
        falsa = trampa / herramienta
        falsa.write_text(
            f'#!/bin/sh\necho "{herramienta}" >> "{marca}"\nexit 1\n', encoding="utf-8"
        )
        falsa.chmod(0o755)
    marca_bash_env = caso.base / "marca-bash-env"
    bash_env = caso.base / "bash-env.sh"
    bash_env.write_text(f'echo bash-env >> "{marca_bash_env}"\n', encoding="utf-8")
    hostil = {
        **os.environ,
        "PATH": f"{trampa}:{os.environ['PATH']}",
        "LD_PRELOAD": str(caso.base / "no-existe.so"),
        "BASH_ENV": str(bash_env),
    }
    resultado = subprocess.run(
        _argv(caso, A),
        input=_paquete_valido(),
        capture_output=True,
        env=hostil,
        timeout=60,
        check=False,
    )
    assert resultado.returncode == 0, resultado.stderr.decode()
    assert not marca.exists()
    assert not marca_bash_env.exists()
    # El cargador de /usr/bin/env avisa del LD_PRELOAD antes de env -i; lo que importa es que el
    # valor no llega al wrapper ni a sus hijos.
    assert _llamadas(caso) == [A]
    assert caso.visto.read_text().split() == ["LD_PRELOAD=unset", "BASH_ENV=unset"]


def test_invocacion_directa_con_path_hostil_reejecuta_limpio(caso: Caso) -> None:
    trampa = caso.base / "trampa"
    trampa.mkdir()
    marca = caso.base / "marca-trampa"
    falsa = trampa / "tar"
    falsa.write_text(f'#!/bin/sh\necho tar >> "{marca}"\nexit 1\n', encoding="utf-8")
    falsa.chmod(0o755)
    entorno = {
        "PATH": f"{trampa}:{RUTA_LIMPIA}",
        "SSH_ORIGINAL_COMMAND": A,
        "MADY_INCOMING": str(caso.incoming),
        "MADY_INSTALADOR": str(caso.instalador),
        "MADY_USAR_SUDO": "0",
    }
    resultado = subprocess.run(
        ["/bin/bash", str(WRAPPER)],
        input=_paquete_valido(),
        env=entorno,
        capture_output=True,
        timeout=60,
        check=False,
    )
    assert resultado.returncode == 0, resultado.stderr.decode()
    assert not marca.exists()


def test_configuracion_invalida_del_wrapper(caso: Caso) -> None:
    resultado = _correr(caso, _paquete_valido(), MADY_USAR_SUDO="2")
    assert resultado.returncode == 1
    assert _llamadas(caso) == []
