# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/deploy/test_instalar.py
"""Pruebas de deploy/instalar.sh en una carpeta temporal. No toca servicios ni servidores reales:
systemctl y /api/health son dobles locales."""

from __future__ import annotations

import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import threading
from collections.abc import Iterator
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest
from src.infrastructure.cli.csp_importmap import hashes_del_html

from tests.deploy.venv_doble import prepopular_venv

RAIZ_REPO = Path(__file__).resolve().parents[2]
INSTALAR = RAIZ_REPO / "deploy" / "instalar.sh"
A = "a" * 40
B = "b" * 40
C = "c" * 40


@dataclass
class Entorno:
    raiz: Path
    incoming: Path
    log: Path
    servido: Path
    puerto: int


FAKE_SYSTEMCTL = """#!/bin/sh
# Doble de systemctl: anota la llamada y "sirve" el commit del release activo.
echo "$*" >> "$FAKE_LOG"
activo=$(basename "$(readlink "$MADY_RAIZ/current")")
if [ "$activo" = "$FAKE_FALLA" ]; then
  printf '%s' "0000000000000000000000000000000000000000" > "$FAKE_SERVIDO"
else
  printf '%s' "$activo" > "$FAKE_SERVIDO"
fi
"""


@pytest.fixture
def entorno(tmp_path: Path) -> Iterator[Entorno]:
    raiz = tmp_path / "staging"
    incoming = raiz / "incoming"
    incoming.mkdir(parents=True)
    prepopular_venv(raiz)
    servido = tmp_path / "servido.txt"
    servido.write_text("", encoding="utf-8")
    systemctl = tmp_path / "systemctl"
    systemctl.write_text(FAKE_SYSTEMCTL, encoding="utf-8")
    systemctl.chmod(0o755)

    class Salud(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            if self.path != "/api/health":
                self.send_response(404)
                self.end_headers()
                return
            # Con espacios a propósito: el chequeo del instalador no depende del formato exacto.
            cuerpo = json.dumps({"estado": "ok", "commit": servido.read_text()}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(cuerpo)

        def log_message(self, *args: object) -> None:
            return

    servidor = HTTPServer(("127.0.0.1", 0), Salud)
    hilo = threading.Thread(target=servidor.serve_forever, daemon=True)
    hilo.start()
    try:
        yield Entorno(
            raiz, incoming, tmp_path / "systemctl.log", servido, servidor.server_address[1]
        )
    finally:
        servidor.shutdown()
        servidor.server_close()


def _env(e: Entorno, systemctl: Path, **extra: str) -> dict[str, str]:
    base = {
        "PATH": os.environ["PATH"],
        "MADY_RAIZ": str(e.raiz),
        "MADY_SERVICIO": "madypack-staging.service",
        "MADY_PUERTO": str(e.puerto),
        "MADY_PYTHON": sys.executable,
        "MADY_SYSTEMCTL": str(systemctl),
        "MADY_USAR_SUDO": "0",
        "MADY_ESPERA": "0",
        "MADY_REINTENTOS": "2",
        "FAKE_LOG": str(e.log),
        "FAKE_SERVIDO": str(e.servido),
        "FAKE_FALLA": "ninguno",
    }
    return {**base, **extra}


PAGINA_FICTICIA = (
    b"<main>ficticio</main>\n"
    b'<link rel="stylesheet" href="/assets/css/legales.css?v=__VERSION__">\n'
    b'<meta name="robots" content="index, follow">\n'
)

_CODIGO_GENERADOR = (
    "src/domain/cotizaciones/__init__.py",
    "src/domain/cotizaciones/entities.py",
    "src/domain/cotizaciones/events.py",
    "src/domain/__init__.py",
    "src/domain/compartido/__init__.py",
    "src/domain/compartido/value_objects.py",
    "src/domain/cotizaciones/value_objects.py",
    "src/domain/cotizaciones/services.py",
    "src/domain/cotizaciones/exceptions.py",
    "src/infrastructure/cli/__init__.py",
    "src/infrastructure/cli/indexacion.py",
    "src/infrastructure/cli/csp_importmap.py",
    "scripts/preparar-release.sh",
    "deploy/csp-report-only.tmpl",
)


# El frontend final ya no trae este archivo, pero el instalador sigue reemplazando sus marcadores
# si un paquete lo incluye: esa rama se prueba con una copia ficticia.
CONFIG_MEDICION_FICTICIA = (
    b"window.MEDICION = {\n"
    b"  ga4: '__GA4__',\n"
    b"  googleAds: '__GOOGLE_ADS__',\n"
    b"  clarity: '__CLARITY__',\n"
    b"  metaPixel: '__META_PIXEL__',\n"
    b"  gtm: '__GTM__',\n"
    b"};\n"
)


def _paquete(
    e: Entorno,
    commit: str,
    *,
    extra: dict[str, bytes] | None = None,
    enlace: bool = False,
    sha: str | None = None,
    nombre_sha: str | None = None,
    version: str | None = None,
    quitar: tuple[str, ...] = (),
) -> None:
    """Escribe madypack-backend-<commit>.tar.gz y su .sha256 en incoming, con datos ficticios."""
    nombre = f"madypack-backend-{commit}.tar.gz"
    archivos: dict[str, bytes] = {
        "VERSION": (version if version is not None else commit).encode() + b"\n",
        "requirements/requirements.txt": b"",
        "requirements/requirements-pip.txt": b"",  # vacío: el instalador no necesita red en pruebas
        "public/index.html": (
            b"<h1>ficticio</h1>\n"
            b'<link rel="stylesheet" href="assets/css/inicio.css?v=__VERSION__">\n'
            b'<link rel="stylesheet" href="assets/css/componentes.css?v=__VERSION__">\n'
            b'<meta name="robots" content="index, follow">\n'
            b"<!-- CONSOLA_DESPLIEGUE -->\n"
            b"<script>console.info({commit: '__COMMIT__', rama: '__RAMA__', "
            b"desplegado: '__DESPLIEGUE__'});</script>\n"
            b"<!-- /CONSOLA_DESPLIEGUE -->\n"
        ),
        "public/politica-de-privacidad.html": (
            b"<p>ficticio</p>\n"
            b'<link rel="stylesheet" href="assets/css/legales.css?v=__VERSION__">\n'
            b'<meta name="robots" content="index, follow">\n'
        ),
        "public/.htaccess": b'Header always set X-Robots-Tag "noindex, nofollow"\n',
        "public/terminos-y-condiciones/index.html": PAGINA_FICTICIA,
        "public/contacto/index.html": PAGINA_FICTICIA,
        "public/quienes-somos/index.html": PAGINA_FICTICIA,
        "public/assets/js/medicion-config.js": CONFIG_MEDICION_FICTICIA,
    }
    # El generador de indexación viaja en el paquete, como en el commit real.
    for ruta in _CODIGO_GENERADOR:
        archivos[ruta] = (RAIZ_REPO / ruta).read_bytes()
    archivos.update(extra or {})
    for ruta in quitar:
        del archivos[ruta]
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
        for ruta, contenido in archivos.items():
            info = tarfile.TarInfo(ruta)
            info.size = len(contenido)
            tar.addfile(info, io.BytesIO(contenido))
        if enlace:
            info = tarfile.TarInfo("public/enlace")
            info.type = tarfile.SYMTYPE
            info.linkname = "/etc/passwd"
            tar.addfile(info)
    datos = buffer.getvalue()
    (e.incoming / nombre).write_bytes(datos)
    hash_real = sha or hashlib.sha256(datos).hexdigest()
    (e.incoming / f"{nombre}.sha256").write_text(
        f"{hash_real}  {nombre_sha or nombre}\n", encoding="utf-8"
    )


def _instalar(
    e: Entorno, commit: str, systemctl: Path, **env: str
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", str(INSTALAR), commit],
        env=_env(e, systemctl, **env),
        capture_output=True,
        text=True,
        timeout=180,
        check=False,
    )


@pytest.fixture
def systemctl(entorno: Entorno) -> Path:
    return entorno.raiz.parent / "systemctl"


def _activo(e: Entorno) -> str | None:
    enlace = e.raiz / "current"
    return os.path.basename(os.readlink(enlace)) if enlace.is_symlink() else None


def test_release_nuevo_se_activa_y_se_verifica(entorno: Entorno, systemctl: Path) -> None:
    _paquete(entorno, A)
    resultado = _instalar(entorno, A, systemctl)
    assert resultado.returncode == 0, resultado.stderr
    assert _activo(entorno) == A
    assert entorno.servido.read_text() == A
    assert entorno.log.read_text().splitlines() == ["restart madypack-staging.service"]
    assert not (entorno.incoming / f"madypack-backend-{A}.tar.gz").exists()


def test_poda_conserva_solo_los_releases_pedidos(entorno: Entorno, systemctl: Path) -> None:
    _paquete(entorno, A)
    assert _instalar(entorno, A, systemctl, MADY_CONSERVAR="1").returncode == 0
    _paquete(entorno, B)
    assert _instalar(entorno, B, systemctl, MADY_CONSERVAR="1").returncode == 0
    releases = sorted(p.name for p in (entorno.raiz / "releases").iterdir())
    assert releases == [B]
    assert _activo(entorno) == B


def test_fallo_del_chequeo_revierte_al_release_anterior(entorno: Entorno, systemctl: Path) -> None:
    _paquete(entorno, A)
    assert _instalar(entorno, A, systemctl).returncode == 0
    _paquete(entorno, B)
    resultado = _instalar(entorno, B, systemctl, FAKE_FALLA=B)
    assert resultado.returncode == 1
    assert "revirtió a" in resultado.stderr
    assert _activo(entorno) == A
    assert entorno.servido.read_text() == A


def test_fallo_sin_release_anterior_falla_con_mensaje(entorno: Entorno, systemctl: Path) -> None:
    _paquete(entorno, B)
    resultado = _instalar(entorno, B, systemctl, FAKE_FALLA=B)
    assert resultado.returncode == 1
    assert "no hay release anterior" in resultado.stderr


def test_sha256_invalido_no_activa_nada(entorno: Entorno, systemctl: Path) -> None:
    _paquete(entorno, A, sha="0" * 64)
    resultado = _instalar(entorno, A, systemctl)
    assert resultado.returncode == 1
    assert "no coincide" in resultado.stderr
    assert _activo(entorno) is None
    assert not (entorno.raiz / "releases" / A).exists()


def test_sha256_de_otro_archivo_se_rechaza(entorno: Entorno, systemctl: Path) -> None:
    _paquete(entorno, A, nombre_sha="madypack-backend-otro.tar.gz")
    resultado = _instalar(entorno, A, systemctl)
    assert resultado.returncode == 1
    assert "no corresponde" in resultado.stderr
    assert _activo(entorno) is None


def test_version_que_no_coincide_con_el_commit(entorno: Entorno, systemctl: Path) -> None:
    _paquete(entorno, A, version=B)
    resultado = _instalar(entorno, A, systemctl)
    assert resultado.returncode == 1
    assert "VERSION" in resultado.stderr
    assert _activo(entorno) is None


def test_ruta_insegura_en_el_paquete_se_rechaza(entorno: Entorno, systemctl: Path) -> None:
    _paquete(entorno, A, extra={"../escape.txt": b"x"})
    resultado = _instalar(entorno, A, systemctl)
    assert resultado.returncode == 1
    assert "ruta insegura" in resultado.stderr
    assert not (entorno.raiz / "escape.txt").exists()
    assert not (entorno.raiz.parent / "escape.txt").exists()


def test_enlace_en_el_paquete_se_rechaza(entorno: Entorno, systemctl: Path) -> None:
    _paquete(entorno, A, enlace=True)
    resultado = _instalar(entorno, A, systemctl)
    assert resultado.returncode == 1
    assert "no permitida" in resultado.stderr
    assert _activo(entorno) is None


@pytest.mark.parametrize(
    "argumentos",
    [
        ["../../etc"],
        [A + ";rm -rf /"],
        [A.upper()],
        [A[:39]],
        [],
        [A, B],
        ["$(id)"],
    ],
)
def test_argumentos_maliciosos_salen_con_uso(
    entorno: Entorno, systemctl: Path, argumentos: list[str]
) -> None:
    resultado = subprocess.run(
        ["bash", str(INSTALAR), *argumentos],
        env=_env(entorno, systemctl),
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert resultado.returncode == 2
    assert "uso:" in resultado.stderr
    assert not (entorno.raiz / "current").exists()


@pytest.mark.parametrize(
    "cambio",
    [
        {"MADY_RAIZ": "relativa/ruta"},
        {"MADY_RAIZ": "/opt/x/../y"},
        {"MADY_SERVICIO": "../otro"},
        {"MADY_SERVICIO": "madypack-staging"},
        {"MADY_PUERTO": "abc"},
        {"MADY_SALUD_URL": "http://ejemplo.test/api/health"},
        {"MADY_CONSERVAR": "0"},
        {"MADY_USAR_SUDO": "si"},
    ],
)
def test_configuracion_invalida_falla_antes_de_tocar_nada(
    entorno: Entorno, systemctl: Path, cambio: dict[str, str]
) -> None:
    _paquete(entorno, A)
    resultado = _instalar(entorno, A, systemctl, **cambio)
    assert resultado.returncode == 1
    assert _activo(entorno) is None


def test_configuracion_desde_archivo_de_root(entorno: Entorno, systemctl: Path) -> None:
    _paquete(entorno, A)
    config = entorno.raiz.parent / "despliegue.env"
    config.write_text(
        f'MADY_RAIZ="{entorno.raiz}"\n'
        'MADY_SERVICIO="madypack-staging.service"\n'
        f'MADY_PUERTO="{entorno.puerto}"\n'
        f'MADY_PYTHON="{sys.executable}"\n'
        f'MADY_SYSTEMCTL="{systemctl}"\n'
        'MADY_USAR_SUDO="0"\n'
        'MADY_ESPERA="0"\n'
        'MADY_REINTENTOS="2"\n',
        encoding="utf-8",
    )
    config.chmod(0o644)  # sin escritura para grupo ni otros, como en el servidor
    # Sin MADY_* salvo MADY_RAIZ, que necesita el doble de systemctl para saber el release activo.
    entorno_sin_config = {
        k: v
        for k, v in _env(entorno, systemctl).items()
        if not k.startswith("MADY_") or k == "MADY_RAIZ"
    }
    resultado = subprocess.run(
        ["bash", str(INSTALAR), A],
        env={
            **entorno_sin_config,
            "MADY_CONFIG": str(config),
            "MADY_UID_CONFIG": str(os.getuid()),
            "MADY_GID_CONFIG": str(os.getgid()),
        },
        capture_output=True,
        text=True,
        timeout=180,
        check=False,
    )
    assert resultado.returncode == 0, resultado.stderr
    assert _activo(entorno) == A


def _config(e: Entorno, modo: int) -> Path:
    config = e.raiz.parent / "instalar.env"
    config.write_text(f'MADY_RAIZ="{e.raiz}"\n', encoding="utf-8")
    config.chmod(modo)
    return config


def test_config_de_otro_dueno_se_rechaza(entorno: Entorno, systemctl: Path) -> None:
    # El archivo lo crea esta prueba con el uid de quien corre (root en CI o en el VPS). El dueño
    # esperado se fija a otro uid, así la prueba vale igual como root y como usuario normal: sin
    # MADY_UID_CONFIG el dueño esperado es root, y como root el archivo no se rechazaría.
    _paquete(entorno, A)
    config = _config(entorno, 0o644)
    otro_dueno = str(os.getuid() + 1)
    resultado = _instalar(
        entorno, A, systemctl, MADY_CONFIG=str(config), MADY_UID_CONFIG=otro_dueno
    )
    assert resultado.returncode == 1
    assert "dueño esperado" in resultado.stderr
    assert _activo(entorno) is None


@pytest.mark.parametrize("modo", [0o666, 0o664, 0o646])
def test_config_escribible_por_grupo_u_otros_se_rechaza(
    entorno: Entorno, systemctl: Path, modo: int
) -> None:
    _paquete(entorno, A)
    config = _config(entorno, modo)
    resultado = _instalar(
        entorno,
        A,
        systemctl,
        MADY_CONFIG=str(config),
        MADY_UID_CONFIG=str(os.getuid()),
        MADY_GID_CONFIG=str(os.getgid()),
    )
    assert resultado.returncode == 1
    assert "escribible por grupo u otros" in resultado.stderr
    assert _activo(entorno) is None


def test_config_que_es_un_enlace_se_rechaza(entorno: Entorno, systemctl: Path) -> None:
    _paquete(entorno, A)
    real = _config(entorno, 0o644)
    enlace = entorno.raiz.parent / "enlace.env"
    enlace.symlink_to(real)
    resultado = _instalar(
        entorno,
        A,
        systemctl,
        MADY_CONFIG=str(enlace),
        MADY_UID_CONFIG=str(os.getuid()),
        MADY_GID_CONFIG=str(os.getgid()),
    )
    assert resultado.returncode == 1
    assert "no es un archivo regular" in resultado.stderr


@pytest.mark.parametrize(
    ("nombre_script", "directorio_esperado"),
    [
        ("madypack-install", "madypack"),
        ("madypack-staging-install", "madypack-staging"),
        # Cualquier otro nombre conserva el comportamiento anterior: la config de staging.
        ("instalar.sh", "madypack-staging"),
        ("madypack-Prod-install", "madypack-staging"),
        ("otro-install", "madypack-staging"),
    ],
)
def test_la_config_por_defecto_sale_del_nombre_del_instalador(
    entorno: Entorno,
    systemctl: Path,
    nombre_script: str,
    directorio_esperado: str,
) -> None:
    """El mismo script, instalado con otro nombre, lee /etc/<nombre sin -install>/instalar.env.
    Cada config apunta a una raíz distinta: solo se debe tocar la del directorio esperado."""
    base = entorno.raiz.parent
    raices = {
        "madypack": base / "raiz-produccion",
        "madypack-staging": base / "raiz-staging",
    }
    for directorio, raiz in raices.items():
        carpeta = base / "etc" / directorio
        carpeta.mkdir(parents=True)
        config = carpeta / "instalar.env"
        config.write_text(
            f'MADY_RAIZ="{raiz}"\n'
            f'MADY_SERVICIO="{directorio}.service"\n'
            f'MADY_PUERTO="{entorno.puerto}"\n'
            f'MADY_PYTHON="{sys.executable}"\n'
            f'MADY_SYSTEMCTL="{systemctl}"\n'
            'MADY_USAR_SUDO="0"\n',
            encoding="utf-8",
        )
        config.chmod(0o644)
    script = base / nombre_script
    script.write_bytes(INSTALAR.read_bytes())
    script.chmod(0o755)

    resultado = subprocess.run(
        ["bash", str(script), "--revertir", A],
        env={
            "PATH": os.environ["PATH"],
            "MADY_DIR_ETC": str(base / "etc"),
            "MADY_UID_CONFIG": str(os.getuid()),
            "MADY_GID_CONFIG": str(os.getgid()),
        },
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )

    # Falla porque no hay releases, pero recién después de leer la config y tomar el lock.
    assert resultado.returncode == 1
    assert f"no hay release {A}" in resultado.stderr
    for directorio, raiz in raices.items():
        assert (raiz / ".despliegue.lock").exists() == (directorio == directorio_esperado), (
            f"{nombre_script}: se esperaba usar solo /etc/{directorio_esperado}"
        )


def test_release_no_es_escribible_por_grupo_ni_otros(entorno: Entorno, systemctl: Path) -> None:
    _paquete(entorno, A)
    assert _instalar(entorno, A, systemctl).returncode == 0
    release = entorno.raiz / "releases" / A
    escribibles = [p for p in release.rglob("*") if p.stat().st_mode & 0o022]
    assert escribibles == []


def test_path_hostil_no_cambia_las_herramientas(entorno: Entorno, systemctl: Path) -> None:
    # Un sha256sum falso al frente del PATH no debe usarse: el instalador fija su PATH.
    _paquete(entorno, A)
    trampa = entorno.raiz.parent / "trampa"
    trampa.mkdir()
    marca = entorno.raiz.parent / "marca-trampa"
    for herramienta in ("sha256sum", "tar", "curl"):
        falsa = trampa / herramienta
        falsa.write_text(
            f'#!/bin/sh\necho "{herramienta}" >> "{marca}"\nexit 1\n', encoding="utf-8"
        )
        falsa.chmod(0o755)
    hostil = f"{trampa}:{os.environ['PATH']}"
    resultado = _instalar(entorno, A, systemctl, PATH=hostil)
    assert resultado.returncode == 0, resultado.stderr
    assert not marca.exists()
    assert _activo(entorno) == A


def _revertir(
    e: Entorno, commit: str, systemctl: Path, **env: str
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", str(INSTALAR), "--revertir", commit],
        env=_env(e, systemctl, **env),
        capture_output=True,
        text=True,
        timeout=180,
        check=False,
    )


def _politica(e: Entorno) -> str:
    """CSP de la versión activa: trae los hashes de su portada y solo la puede escribir su dueño."""
    activa = e.raiz / "current"
    archivo = activa / "csp-politica.txt"
    assert archivo.stat().st_mode & 0o777 == 0o644
    politica = archivo.read_text(encoding="utf-8")
    hashes = hashes_del_html((activa / "public/index.html").read_text(encoding="utf-8"))
    assert hashes and all(f"'{h}'" in politica for h in hashes)
    return politica


def test_revertir_activa_un_release_presente(entorno: Entorno, systemctl: Path) -> None:
    _paquete(entorno, A)
    assert _instalar(entorno, A, systemctl).returncode == 0
    _paquete(entorno, B)
    assert _instalar(entorno, B, systemctl).returncode == 0
    assert _activo(entorno) == B
    politica_b = _politica(entorno)
    resultado = _revertir(entorno, A, systemctl)
    assert resultado.returncode == 0, resultado.stderr
    assert "reversión a" in resultado.stdout
    assert _activo(entorno) == A
    assert entorno.servido.read_text() == A
    assert _politica(entorno) != politica_b  # la CSP vuelve con la página (#50)
    # No toca el paquete ni descarga nada: solo cambia el enlace y reinicia.
    assert (entorno.raiz / "releases" / B).is_dir()


def test_revertir_sin_release_presente_falla_sin_tocar_current(
    entorno: Entorno, systemctl: Path
) -> None:
    _paquete(entorno, A)
    assert _instalar(entorno, A, systemctl).returncode == 0
    resultado = _revertir(entorno, C, systemctl)
    assert resultado.returncode == 1
    assert "no hay release" in resultado.stderr
    assert _activo(entorno) == A


def test_revertir_a_release_podado_falla_sin_tocar_current(
    entorno: Entorno, systemctl: Path
) -> None:
    # Con MADY_CONSERVAR=1 la poda borra A al instalar B: revertir a A ya no tiene release presente.
    _paquete(entorno, A)
    assert _instalar(entorno, A, systemctl, MADY_CONSERVAR="1").returncode == 0
    _paquete(entorno, B)
    assert _instalar(entorno, B, systemctl, MADY_CONSERVAR="1").returncode == 0
    assert not (entorno.raiz / "releases" / A).exists()
    log_antes = entorno.log.read_text()
    resultado = _revertir(entorno, A, systemctl, MADY_CONSERVAR="1")
    assert resultado.returncode == 1, resultado.stderr
    assert f"no hay release {A}" in resultado.stderr
    assert "reversión" not in resultado.stdout
    assert _activo(entorno) == B
    assert entorno.servido.read_text() == B
    # Falla antes de tocar el enlace: no hay reinicio nuevo.
    assert entorno.log.read_text() == log_antes


@pytest.mark.parametrize(
    "commit_invalido",
    [
        "",
        "a" * 39,
        "a" * 41,
        "A" * 40,
        "g" * 40,
        "../" + "a" * 37,
        "a" * 40 + "\n",
    ],
    ids=[
        "vacio",
        "39-caracteres",
        "41-caracteres",
        "mayusculas",
        "no-hexadecimal",
        "ruta",
        "salto-de-linea",
    ],
)
def test_revertir_con_sha_invalido_falla_con_uso_sin_tocar_nada(
    entorno: Entorno, systemctl: Path, commit_invalido: str
) -> None:
    _paquete(entorno, A)
    assert _instalar(entorno, A, systemctl).returncode == 0
    log_antes = entorno.log.read_text()
    resultado = _revertir(entorno, commit_invalido, systemctl)
    assert resultado.returncode == 2, resultado.stderr
    assert "uso:" in resultado.stderr
    assert "no hay release" not in resultado.stderr
    assert _activo(entorno) == A
    assert entorno.servido.read_text() == A
    assert entorno.log.read_text() == log_antes


def test_revertir_con_chequeo_fallido_sale_con_1(entorno: Entorno, systemctl: Path) -> None:
    _paquete(entorno, A)
    assert _instalar(entorno, A, systemctl).returncode == 0
    _paquete(entorno, B)
    assert _instalar(entorno, B, systemctl).returncode == 0
    resultado = _revertir(entorno, A, systemctl, FAKE_FALLA=A)
    assert resultado.returncode == 1
    assert "la reversión a" in resultado.stderr


@pytest.mark.parametrize(
    "argumentos", [["--revertir"], ["--revertir", "x y"], ["--revertir", "a" * 39]]
)
def test_revertir_con_argumentos_invalidos_sale_con_uso(
    entorno: Entorno, systemctl: Path, argumentos: list[str]
) -> None:
    resultado = subprocess.run(
        ["bash", str(INSTALAR), *argumentos],
        env=_env(entorno, systemctl),
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert resultado.returncode == 2
    assert "uso:" in resultado.stderr


def _frontend_del_release(e: Entorno, commit: str) -> Path:
    return e.raiz / "releases" / commit / "public"


def test_indexacion_false_deja_staging_noindex(entorno: Entorno, systemctl: Path) -> None:
    _paquete(entorno, A)
    resultado = _instalar(entorno, A, systemctl, INDEXABLE="false")
    assert resultado.returncode == 0, resultado.stderr
    frontend = _frontend_del_release(entorno, A)
    robots = (frontend / "robots.txt").read_text(encoding="utf-8")
    assert robots == "User-agent: *\nDisallow: /\n"
    assert "Sitemap:" not in robots
    assert not (frontend / "sitemap.xml").exists()
    assert 'name="robots" content="noindex, nofollow"' in (frontend / "index.html").read_text(
        encoding="utf-8"
    )
    assert 'Header always set X-Robots-Tag "noindex, nofollow"' in (
        frontend / ".htaccess"
    ).read_text(encoding="utf-8")


def test_indexacion_true_publica_robots_y_sitemap(entorno: Entorno, systemctl: Path) -> None:
    _paquete(entorno, A)
    resultado = _instalar(entorno, A, systemctl, INDEXABLE="true")
    assert resultado.returncode == 0, resultado.stderr
    frontend = _frontend_del_release(entorno, A)
    robots = (frontend / "robots.txt").read_text(encoding="utf-8")
    assert robots.startswith("User-agent: *\nAllow: /\n")
    assert "Sitemap: https://madypack.com.ar/sitemap.xml" in robots
    assert "noindex" not in (frontend / "index.html").read_text(encoding="utf-8")
    assert "X-Robots-Tag" not in (frontend / ".htaccess").read_text(encoding="utf-8")
    assert "<loc>https://madypack.com.ar/politica-de-privacidad.html</loc>" in (
        frontend / "sitemap.xml"
    ).read_text(encoding="utf-8")


def test_sin_variable_indexable_queda_en_false(entorno: Entorno, systemctl: Path) -> None:
    _paquete(entorno, A)
    assert _instalar(entorno, A, systemctl).returncode == 0
    robots = (_frontend_del_release(entorno, A) / "robots.txt").read_text(encoding="utf-8")
    assert robots == "User-agent: *\nDisallow: /\n"


def test_indexable_desde_archivo_de_root(entorno: Entorno, systemctl: Path) -> None:
    _paquete(entorno, A)
    config = entorno.raiz.parent / "despliegue-indexable.env"
    config.write_text(
        f'MADY_RAIZ="{entorno.raiz}"\n'
        'MADY_SERVICIO="madypack-staging.service"\n'
        f'MADY_PUERTO="{entorno.puerto}"\n'
        f'MADY_PYTHON="{sys.executable}"\n'
        f'MADY_SYSTEMCTL="{systemctl}"\n'
        'MADY_USAR_SUDO="0"\n'
        'MADY_ESPERA="0"\n'
        'MADY_REINTENTOS="2"\n'
        'INDEXABLE="true"\n',
        encoding="utf-8",
    )
    config.chmod(0o644)
    entorno_sin_config = {
        k: v
        for k, v in _env(entorno, systemctl).items()
        if not k.startswith("MADY_") or k == "MADY_RAIZ"
    }
    resultado = subprocess.run(
        ["bash", str(INSTALAR), A],
        env={
            **entorno_sin_config,
            "MADY_CONFIG": str(config),
            "MADY_UID_CONFIG": str(os.getuid()),
            "MADY_GID_CONFIG": str(os.getgid()),
        },
        capture_output=True,
        text=True,
        timeout=180,
        check=False,
    )
    assert resultado.returncode == 0, resultado.stderr
    robots = (_frontend_del_release(entorno, A) / "robots.txt").read_text(encoding="utf-8")
    assert robots.startswith("User-agent: *\nAllow: /\n")


def test_marca_faltante_aborta_sin_activar_nada(entorno: Entorno, systemctl: Path) -> None:
    _paquete(entorno, A, extra={"public/index.html": b"<h1>sin marca</h1>"})
    resultado = _instalar(entorno, A, systemctl, INDEXABLE="false")
    assert resultado.returncode == 1
    assert "no se pudo generar la indexación" in resultado.stderr
    assert _activo(entorno) is None
    assert not (entorno.raiz / "releases" / A).exists()


def test_indexable_invalido_aborta_sin_activar_nada(entorno: Entorno, systemctl: Path) -> None:
    _paquete(entorno, A)
    resultado = _instalar(entorno, A, systemctl, INDEXABLE="si")
    assert resultado.returncode == 1
    assert "no se pudo generar la indexación" in resultado.stderr
    assert _activo(entorno) is None


def test_cambiar_indexable_reemplaza_el_release_del_mismo_commit(
    entorno: Entorno, systemctl: Path
) -> None:
    _paquete(entorno, A)
    assert _instalar(entorno, A, systemctl, INDEXABLE="false").returncode == 0
    _paquete(entorno, A)
    resultado = _instalar(entorno, A, systemctl, INDEXABLE="true")
    assert resultado.returncode == 0, resultado.stderr
    robots = (_frontend_del_release(entorno, A) / "robots.txt").read_text(encoding="utf-8")
    assert robots.startswith("User-agent: *\nAllow: /\n")
    assert not (entorno.raiz / "releases" / f"{A}.reemplazado").exists()


def test_version_estaticos_reemplaza_marca_por_primeros_12_caracteres_del_commit(
    entorno: Entorno, systemctl: Path
) -> None:
    _paquete(entorno, A)
    resultado = _instalar(entorno, A, systemctl)
    assert resultado.returncode == 0, resultado.stderr

    frontend = _frontend_del_release(entorno, A)
    version_esperada = A[:12]
    assert f"?v={version_esperada}" in (frontend / "index.html").read_text(encoding="utf-8")
    assert f"?v={version_esperada}" in (
        frontend / "terminos-y-condiciones" / "index.html"
    ).read_text(encoding="utf-8")
    assert f"?v={version_esperada}" in (frontend / "politica-de-privacidad.html").read_text(
        encoding="utf-8"
    )

    # Ningún HTML del release instalado debe conservar la marca __VERSION__
    for html in frontend.rglob("*.html"):
        assert "__VERSION__" not in html.read_text(encoding="utf-8")


def test_repo_html_versiona_los_estilos() -> None:
    """Cada hoja de estilos propia lleva versión: la marca del instalador o una fija."""
    for html in (RAIZ_REPO / "public").rglob("*.html"):
        for hoja in re.findall(r'href="([^"]*assets/css/[^"]+)"', html.read_text(encoding="utf-8")):
            assert re.search(r"\?v=\w+$", hoja), f"{html}: {hoja} sin versión"


def test_version_estaticos_fallback_dev_si_falta_commit() -> None:
    # Simula la lógica de fallback de instalar.sh cuando commit está vacío
    script = (
        'commit=""\n'
        'version_estaticos="${commit:0:12}"\n'
        'version_estaticos="${version_estaticos:-dev}"\n'
        'printf "%s" "$version_estaticos"\n'
    )
    resultado = subprocess.run(["bash", "-c", script], capture_output=True, text=True, check=True)
    assert resultado.stdout == "dev"


def test_sin_variables_medicion_config_queda_con_valores_vacios(
    entorno: Entorno, systemctl: Path
) -> None:
    _paquete(entorno, A)
    resultado = _instalar(entorno, A, systemctl)
    assert resultado.returncode == 0, resultado.stderr
    cfg = (_frontend_del_release(entorno, A) / "assets" / "js" / "medicion-config.js").read_text(
        encoding="utf-8"
    )
    assert "ga4: ''," in cfg
    assert "googleAds: ''," in cfg
    assert "clarity: ''," in cfg
    assert "metaPixel: ''," in cfg
    assert "gtm: ''" in cfg
    assert "__GA4__" not in cfg
    assert "__GOOGLE_ADS__" not in cfg
    assert "__CLARITY__" not in cfg
    assert "__META_PIXEL__" not in cfg
    assert "__GTM__" not in cfg


def test_con_variables_validas_quedan_los_valores_en_medicion_config(
    entorno: Entorno, systemctl: Path
) -> None:
    _paquete(entorno, A)
    resultado = _instalar(
        entorno,
        A,
        systemctl,
        MADY_GA4="G-12345ABCDE",
        MADY_GOOGLE_ADS="AW-987654321",
        MADY_CLARITY="testclarity99",
        MADY_META_PIXEL="1122334455",
        MADY_GTM="GTM-WGDHKRW8",
    )
    assert resultado.returncode == 0, resultado.stderr
    cfg = (_frontend_del_release(entorno, A) / "assets" / "js" / "medicion-config.js").read_text(
        encoding="utf-8"
    )
    assert "ga4: 'G-12345ABCDE'," in cfg
    assert "googleAds: 'AW-987654321'," in cfg
    assert "clarity: 'testclarity99'," in cfg
    assert "metaPixel: '1122334455'," in cfg
    assert "gtm: 'GTM-WGDHKRW8'" in cfg


@pytest.mark.parametrize(
    ("variable", "valor_invalido"),
    [
        ("MADY_GA4", "UA-123456"),
        ("MADY_GA4", "G-invalido_minusculas"),
        ("MADY_GOOGLE_ADS", "AW-ABCDEF"),
        ("MADY_GOOGLE_ADS", "123456789"),
        ("MADY_CLARITY", "CLARITYMAYUS"),
        ("MADY_META_PIXEL", "pixel_no_numerico"),
        ("MADY_GTM", "gtm-minusculas"),
        ("MADY_GTM", "GTM_con_guion_bajo"),
    ],
)
def test_con_variable_medicion_invalida_instalador_falla(
    entorno: Entorno, systemctl: Path, variable: str, valor_invalido: str
) -> None:
    _paquete(entorno, A)
    resultado = _instalar(entorno, A, systemctl, **{variable: valor_invalido})
    assert resultado.returncode == 1
    assert f"{variable} debe tener formato" in resultado.stderr
    assert _activo(entorno) is None


def test_consola_despliegue_activa_reemplaza_marcadores(entorno: Entorno, systemctl: Path) -> None:
    _paquete(entorno, A)
    resultado = _instalar(
        entorno,
        A,
        systemctl,
        MADY_CONSOLA="1",
        MADY_RAMA="develop",
        MADY_DESPLIEGUE="2026-10-26T16:00:00-03:00",
    )
    assert resultado.returncode == 0, resultado.stderr
    html = (_frontend_del_release(entorno, A) / "index.html").read_text(encoding="utf-8")
    assert f"commit: '{A}'" in html
    assert "rama: 'develop'" in html
    assert "desplegado: '2026-10-26T16:00:00-03:00'" in html
    assert "__COMMIT__" not in html
    assert "__RAMA__" not in html
    assert "__DESPLIEGUE__" not in html


def test_consola_despliegue_inactiva_remueve_bloque(entorno: Entorno, systemctl: Path) -> None:
    _paquete(entorno, A)
    resultado = _instalar(entorno, A, systemctl, MADY_CONSOLA="0")
    assert resultado.returncode == 0, resultado.stderr
    html = (_frontend_del_release(entorno, A) / "index.html").read_text(encoding="utf-8")
    assert "console.info" not in html
    assert "CONSOLA_DESPLIEGUE" not in html
    assert "__COMMIT__" not in html


def test_consola_despliegue_fallback_dev_si_falta_commit() -> None:
    script = 'commit=""\ncommit_consola="${commit:-dev}"\nprintf "%s" "$commit_consola"\n'
    resultado = subprocess.run(["bash", "-c", script], capture_output=True, text=True, check=True)
    assert resultado.stdout == "dev"


@pytest.mark.parametrize(
    ("variable", "valor_invalido", "mensaje_esperado"),
    [
        ("MADY_RAMA", "rama con espacios", "MADY_RAMA debe tener formato"),
        ("MADY_CONSOLA", "2", "MADY_CONSOLA debe ser 0 o 1"),
        ("MADY_DESPLIEGUE", "2026/10/26 10:00", "fecha de despliegue debe tener formato ISO"),
    ],
)
def test_consola_despliegue_validacion_falla_antes_de_activar(
    entorno: Entorno,
    systemctl: Path,
    variable: str,
    valor_invalido: str,
    mensaje_esperado: str,
) -> None:
    _paquete(entorno, A)
    resultado = _instalar(entorno, A, systemctl, **{variable: valor_invalido})
    assert resultado.returncode == 1
    assert mensaje_esperado in resultado.stderr
    assert _activo(entorno) is None


# --- Turnstile: clave pública en formulario-config.js (inerte sin la variable ni el archivo) ---
CONFIG_FORMULARIO_FICTICIA = (
    b"window.MP_FORMULARIO = {\n  turnstileSitekey: '__TURNSTILE_SITEKEY__'\n};\n"
)
_RUTA_FORMULARIO = "public/assets/js/formulario-config.js"


def _formulario(e: Entorno) -> str:
    ruta = _frontend_del_release(e, A) / "assets" / "js" / "formulario-config.js"
    return ruta.read_text(encoding="utf-8")


@pytest.mark.parametrize(
    "clave", ["0x4AAAAAAAbcdefghij", "1x00000000000000000000AA", "3x_-AAAAAAAAAAAA"]
)
def test_sitekey_valida_reemplaza_el_marcador(
    entorno: Entorno, systemctl: Path, clave: str
) -> None:
    _paquete(entorno, A, extra={_RUTA_FORMULARIO: CONFIG_FORMULARIO_FICTICIA})
    resultado = _instalar(entorno, A, systemctl, MADY_TURNSTILE_SITEKEY=clave)
    assert resultado.returncode == 0, resultado.stderr
    cfg = _formulario(entorno)
    assert f"turnstileSitekey: '{clave}'" in cfg and "__TURNSTILE_SITEKEY__" not in cfg


def test_sin_sitekey_el_marcador_queda_y_el_frontend_no_carga_nada(
    entorno: Entorno, systemctl: Path
) -> None:
    _paquete(entorno, A, extra={_RUTA_FORMULARIO: CONFIG_FORMULARIO_FICTICIA})
    resultado = _instalar(entorno, A, systemctl)
    assert resultado.returncode == 0, resultado.stderr
    assert "turnstileSitekey: '__TURNSTILE_SITEKEY__'" in _formulario(entorno)


def test_sitekey_con_paquete_sin_el_archivo_no_hace_nada_ni_falla(
    entorno: Entorno, systemctl: Path
) -> None:
    """No depende de que #133 (que trae formulario-config.js) esté mergeado."""
    _paquete(entorno, A)
    resultado = _instalar(entorno, A, systemctl, MADY_TURNSTILE_SITEKEY="1x00000000000000000000AA")
    assert resultado.returncode == 0, resultado.stderr
    ruta = _frontend_del_release(entorno, A) / "assets" / "js" / "formulario-config.js"
    assert not ruta.exists()


@pytest.mark.parametrize(
    "valor",
    [
        "4x00000000000000000000AA",
        "0xcorta",
        "x0AAAAAAAAAAAAAA",
        "0x con espacios aaaaaa",
        "0xAAAAAAAAAA/&;a",
        "sitekey",
    ],
)
def test_sitekey_invalida_aborta_sin_activar_nada(
    entorno: Entorno, systemctl: Path, valor: str
) -> None:
    _paquete(entorno, A, extra={_RUTA_FORMULARIO: CONFIG_FORMULARIO_FICTICIA})
    resultado = _instalar(entorno, A, systemctl, MADY_TURNSTILE_SITEKEY=valor)
    assert resultado.returncode == 1
    assert "MADY_TURNSTILE_SITEKEY debe tener formato" in resultado.stderr
    assert _activo(entorno) is None


# --- formulario-config.js: la URL versionada lleva el hash de su contenido final (#180) ---
_INDEX_CON_FORMULARIO = (
    b'<h1>ficticio</h1>\n<script src="assets/js/formulario-config.js?v=__VERSION__"></script>\n'
    b'<meta name="robots" content="index, follow">\n'
)


def _hash12(ruta: Path) -> str:
    return hashlib.sha256(ruta.read_bytes()).hexdigest()[:12]


def test_formulario_config_se_versiona_con_hash_de_su_contenido(
    entorno: Entorno, systemctl: Path
) -> None:
    _paquete(
        entorno,
        A,
        extra={
            _RUTA_FORMULARIO: CONFIG_FORMULARIO_FICTICIA,
            "public/index.html": _INDEX_CON_FORMULARIO,
        },
    )
    clave = "0x4AAAAAAAbcdefghij"
    resultado = _instalar(entorno, A, systemctl, MADY_TURNSTILE_SITEKEY=clave)
    assert resultado.returncode == 0, resultado.stderr

    frontend = _frontend_del_release(entorno, A)
    html = (frontend / "index.html").read_text(encoding="utf-8")
    hash_esperado = _hash12(frontend / "assets" / "js" / "formulario-config.js")
    assert f"formulario-config.js?v={hash_esperado}" in html
    assert f"formulario-config.js?v={A[:12]}" not in html
    assert "__VERSION__" not in html


def test_cambiar_la_clave_del_mismo_commit_cambia_la_url_de_formulario(
    entorno: Entorno, systemctl: Path
) -> None:
    """Mismo commit y otra clave dan otra URL; si no, la caché de 4 h sirve la vieja."""
    _paquete(
        entorno,
        A,
        extra={
            _RUTA_FORMULARIO: CONFIG_FORMULARIO_FICTICIA,
            "public/index.html": _INDEX_CON_FORMULARIO,
        },
    )
    primera = _instalar(entorno, A, systemctl, MADY_TURNSTILE_SITEKEY="0x4AAAAAAAbcdefghij")
    assert primera.returncode == 0, primera.stderr
    html_1 = (_frontend_del_release(entorno, A) / "index.html").read_text(encoding="utf-8")

    # El instalador consume el paquete: se vuelve a dejar en incoming para la segunda instalación.
    _paquete(
        entorno,
        A,
        extra={
            _RUTA_FORMULARIO: CONFIG_FORMULARIO_FICTICIA,
            "public/index.html": _INDEX_CON_FORMULARIO,
        },
    )
    segunda = _instalar(entorno, A, systemctl, MADY_TURNSTILE_SITEKEY="0x4AAAAAAAzyxwvutsrqpo")
    assert segunda.returncode == 0, segunda.stderr
    html_2 = (_frontend_del_release(entorno, A) / "index.html").read_text(encoding="utf-8")

    url_1 = re.search(r"formulario-config\.js\?v=(\w+)", html_1)
    url_2 = re.search(r"formulario-config\.js\?v=(\w+)", html_2)
    assert url_1 and url_2 and url_1.group(1) != url_2.group(1)


def test_sin_formulario_config_queda_la_version_del_commit(
    entorno: Entorno, systemctl: Path
) -> None:
    """Sin el archivo en el paquete, la referencia (si existiera) conserva la versión del commit."""
    _paquete(entorno, A, extra={"public/index.html": _INDEX_CON_FORMULARIO})
    resultado = _instalar(entorno, A, systemctl)
    assert resultado.returncode == 0, resultado.stderr
    html = (_frontend_del_release(entorno, A) / "index.html").read_text(encoding="utf-8")
    assert f"formulario-config.js?v={A[:12]}" in html


# --- medicion-config.js: URL versionada con el hash de su contenido final (#180) ---
_INDEX_CON_MEDICION = (
    b'<h1>ficticio</h1>\n<script src="assets/js/medicion-config.js?v=__VERSION__"></script>\n'
    b'<script src="assets/js/formulario-config.js?v=__VERSION__"></script>\n'
    b'<meta name="robots" content="index, follow">\n'
)


def test_medicion_config_se_versiona_con_hash_de_su_contenido_final(
    entorno: Entorno, systemctl: Path
) -> None:
    _paquete(entorno, A, extra={"public/index.html": _INDEX_CON_MEDICION})
    resultado = _instalar(entorno, A, systemctl, MADY_META_PIXEL="1122334455")
    assert resultado.returncode == 0, resultado.stderr

    frontend = _frontend_del_release(entorno, A)
    html = (frontend / "index.html").read_text(encoding="utf-8")
    # El hash es del archivo instalado, con los IDs ya inyectados (no del marcador del repo).
    hash_esperado = _hash12(frontend / "assets" / "js" / "medicion-config.js")
    assert f"medicion-config.js?v={hash_esperado}" in html
    assert f"medicion-config.js?v={A[:12]}" not in html
    assert "metaPixel: '1122334455'" in (
        frontend / "assets" / "js" / "medicion-config.js"
    ).read_text(encoding="utf-8")


def test_cambiar_la_medicion_del_mismo_commit_cambia_la_url_de_medicion(
    entorno: Entorno, systemctl: Path
) -> None:
    """Mismo commit y otro ID de medición dan otra URL; si no, la caché de 4 h sirve la vieja."""
    _paquete(entorno, A, extra={"public/index.html": _INDEX_CON_MEDICION})
    primera = _instalar(entorno, A, systemctl, MADY_META_PIXEL="1122334455")
    assert primera.returncode == 0, primera.stderr
    html_1 = (_frontend_del_release(entorno, A) / "index.html").read_text(encoding="utf-8")

    _paquete(entorno, A, extra={"public/index.html": _INDEX_CON_MEDICION})
    segunda = _instalar(entorno, A, systemctl, MADY_META_PIXEL="9988776655")
    assert segunda.returncode == 0, segunda.stderr
    html_2 = (_frontend_del_release(entorno, A) / "index.html").read_text(encoding="utf-8")

    url_1 = re.search(r"medicion-config\.js\?v=(\w+)", html_1)
    url_2 = re.search(r"medicion-config\.js\?v=(\w+)", html_2)
    assert url_1 and url_2 and url_1.group(1) != url_2.group(1)


def test_sin_medicion_config_queda_la_version_del_commit(entorno: Entorno, systemctl: Path) -> None:
    """Sin el archivo en el paquete, la referencia conserva la versión del commit."""
    _paquete(
        entorno,
        A,
        extra={"public/index.html": _INDEX_CON_MEDICION},
        quitar=("public/assets/js/medicion-config.js",),
    )
    resultado = _instalar(entorno, A, systemctl)
    assert resultado.returncode == 0, resultado.stderr
    html = (_frontend_del_release(entorno, A) / "index.html").read_text(encoding="utf-8")
    assert f"medicion-config.js?v={A[:12]}" in html


def test_formulario_config_sigue_versionado_junto_a_medicion(
    entorno: Entorno, systemctl: Path
) -> None:
    """Con las dos versiones en la misma página, cada una lleva su propio hash de contenido."""
    _paquete(
        entorno,
        A,
        extra={
            _RUTA_FORMULARIO: CONFIG_FORMULARIO_FICTICIA,
            "public/index.html": _INDEX_CON_MEDICION,
        },
    )
    resultado = _instalar(entorno, A, systemctl, MADY_TURNSTILE_SITEKEY="0x4AAAAAAAbcdefghij")
    assert resultado.returncode == 0, resultado.stderr

    frontend = _frontend_del_release(entorno, A)
    html = (frontend / "index.html").read_text(encoding="utf-8")
    assert (
        f"formulario-config.js?v={_hash12(frontend / 'assets' / 'js' / 'formulario-config.js')}"
        in html
    )
    assert (
        f"medicion-config.js?v={_hash12(frontend / 'assets' / 'js' / 'medicion-config.js')}" in html
    )
    assert "__VERSION__" not in html


# --- Marcador __CTA_FILTRO__ (#474): recibe el inverso de ES_WHATSAPP (false = Chatwoot) ---
CONFIG_CON_FILTRO = (
    b"window.MP_FORMULARIO = {\n"
    b"  turnstileSitekey: '__TURNSTILE_SITEKEY__',\n"
    b"  ctaFiltro: '__CTA_FILTRO__'\n};\n"
)


@pytest.mark.parametrize(("valor", "esperado"), [("true", "false"), ("false", "true")])
def test_cta_filtro_reemplaza_el_marcador_con_el_valor_invertido(
    entorno: Entorno, systemctl: Path, valor: str, esperado: str
) -> None:
    _paquete(entorno, A, extra={_RUTA_FORMULARIO: CONFIG_CON_FILTRO})
    resultado = _instalar(entorno, A, systemctl, ES_WHATSAPP=valor)
    assert resultado.returncode == 0, resultado.stderr
    cfg = _formulario(entorno)
    assert f"ctaFiltro: '{esperado}'" in cfg and "__CTA_FILTRO__" not in cfg


@pytest.mark.parametrize("extra", [{}, {"ES_WHATSAPP": ""}])
def test_sin_cta_filtro_o_vacio_queda_false(
    entorno: Entorno, systemctl: Path, extra: dict[str, str]
) -> None:
    _paquete(entorno, A, extra={_RUTA_FORMULARIO: CONFIG_CON_FILTRO})
    resultado = _instalar(entorno, A, systemctl, **extra)
    assert resultado.returncode == 0, resultado.stderr
    assert "ctaFiltro: 'false'" in _formulario(entorno)


@pytest.mark.parametrize(
    "valor", ["True", "TRUE", "1", "0", "yes", "si", "filtro", "true;x", "a b"]
)
def test_cta_filtro_invalido_aborta_sin_activar_nada(
    entorno: Entorno, systemctl: Path, valor: str
) -> None:
    _paquete(entorno, A, extra={_RUTA_FORMULARIO: CONFIG_CON_FILTRO})
    resultado = _instalar(entorno, A, systemctl, ES_WHATSAPP=valor)
    assert resultado.returncode == 1
    assert "ES_WHATSAPP debe ser true o false" in resultado.stderr
    assert _activo(entorno) is None


# --- Renombre (dueño, 12/12/2026): ES_WHATSAPP (true = WhatsApp directo, false = Chatwoot).
# Los nombres viejos (MADY_CTA_ASISTIDO, MADY_CTA_FILTRO) no se traducen: abortan. ---
CONFIG_CON_ASISTIDO = (
    b"window.MP_FORMULARIO = {\n  turnstileSitekey: '__TURNSTILE_SITEKEY__',\n"
    b"  ctaAsistido: '__CTA_ASISTIDO__'\n};\n"
)


@pytest.mark.parametrize("config", [CONFIG_CON_ASISTIDO, CONFIG_CON_FILTRO])
@pytest.mark.parametrize(("valor", "cta_asistido"), [("true", "false"), ("false", "true")])
def test_es_whatsapp_invierte_el_valor_que_recibe_el_frontend(
    entorno: Entorno, systemctl: Path, valor: str, cta_asistido: str, config: bytes
) -> None:
    _paquete(entorno, A, extra={_RUTA_FORMULARIO: config})
    resultado = _instalar(entorno, A, systemctl, ES_WHATSAPP=valor)
    assert resultado.returncode == 0, resultado.stderr
    cfg = _formulario(entorno)
    assert f"'{cta_asistido}'" in cfg and "__CTA_" not in cfg
    assert "nombre viejo" not in resultado.stderr


def test_es_whatsapp_ausente_instala_como_whatsapp_directo(
    entorno: Entorno, systemctl: Path
) -> None:
    _paquete(entorno, A, extra={_RUTA_FORMULARIO: CONFIG_CON_ASISTIDO})
    resultado = _instalar(entorno, A, systemctl)
    assert resultado.returncode == 0, resultado.stderr
    assert "ctaAsistido: 'false'" in _formulario(entorno)


@pytest.mark.parametrize("variable", ["MADY_CTA_ASISTIDO", "MADY_CTA_FILTRO"])
@pytest.mark.parametrize("valor", ["true", "false", ""])
def test_el_nombre_viejo_aborta_sin_activar_nada(
    entorno: Entorno, systemctl: Path, variable: str, valor: str
) -> None:
    _paquete(entorno, A, extra={_RUTA_FORMULARIO: CONFIG_CON_ASISTIDO})
    resultado = _instalar(entorno, A, systemctl, **{variable: valor})
    assert resultado.returncode == 1
    assert f"{variable} es el nombre viejo del modo del CTA: renombrala a ES_WHATSAPP" in (
        resultado.stderr
    )
    assert _activo(entorno) is None


@pytest.mark.parametrize("valor", ["True", "1", "whatsapp", "true;x"])
def test_es_whatsapp_invalido_aborta_sin_activar_nada(
    entorno: Entorno, systemctl: Path, valor: str
) -> None:
    _paquete(entorno, A, extra={_RUTA_FORMULARIO: CONFIG_CON_ASISTIDO})
    resultado = _instalar(entorno, A, systemctl, ES_WHATSAPP=valor)
    assert resultado.returncode == 1
    assert "ES_WHATSAPP debe ser true o false" in resultado.stderr
    assert _activo(entorno) is None


HTML_CON_BLOQUES_NUEVOS = (
    b"<h1>base</h1>\n"
    b"<!-- mp-cta:directo -->\n<p>solo directo</p>\n<!-- /mp-cta -->\n"
    b"<!-- mp-cta:asistido -->\n<p>solo asistido</p>\n<!-- /mp-cta -->\n"
    b"<!-- mp-cta:original -->\n<p>viejo directo</p>\n<!-- /mp-cta -->\n"
    b"<!-- mp-cta:filtro -->\n<p>viejo asistido</p>\n<!-- /mp-cta -->\n"
    b"<p>comun</p>\n" + b'<meta name="robots" content="index, follow">\n'
)
DIRECTO = (b"solo directo", b"viejo directo")
ASISTIDO = (b"solo asistido", b"viejo asistido")


@pytest.mark.parametrize(
    ("variables", "quedan", "salen"),
    [
        ({}, DIRECTO, ASISTIDO),
        ({"ES_WHATSAPP": "true"}, DIRECTO, ASISTIDO),
        ({"ES_WHATSAPP": "false"}, ASISTIDO, DIRECTO),
    ],
)
def test_marcadores_nuevos_y_viejos_resuelven_al_mismo_modo(
    entorno: Entorno,
    systemctl: Path,
    variables: dict[str, str],
    quedan: tuple[bytes, ...],
    salen: tuple[bytes, ...],
) -> None:
    _paquete(entorno, A, extra={"public/index.html": HTML_CON_BLOQUES_NUEVOS})
    resultado = _instalar(entorno, A, systemctl, INDEXABLE="true", **variables)
    assert resultado.returncode == 0, resultado.stderr
    html = _index_instalado(entorno)
    assert all(t in html for t in quedan) and not any(t in html for t in salen)
    assert b"mp-cta" not in html


# --- Bloques del CTA (#474): queda solo el bloque del modo de ES_WHATSAPP; sin marcas ---
ROBOTS = b'<meta name="robots" content="index, follow">\n'
HTML_CON_BLOQUES = (
    b"<h1>base</h1>\n"
    b"<!-- mp-cta:original -->\n<p>solo original</p>\n<!-- /mp-cta -->\n"
    b"<!-- mp-cta:filtro -->\n<p>solo filtro</p>\n<!-- /mp-cta -->\n"
    b"<p>comun</p>\n" + ROBOTS
)


def _index_instalado(e: Entorno) -> bytes:
    return (_frontend_del_release(e, A) / "index.html").read_bytes()


@pytest.mark.parametrize(
    ("modo", "quedan", "salen"),
    [
        (None, b"solo original", b"solo filtro"),
        ("true", b"solo original", b"solo filtro"),
        ("false", b"solo filtro", b"solo original"),
    ],
)
def test_bloques_cta_dejan_solo_el_del_modo(
    entorno: Entorno, systemctl: Path, modo: str | None, quedan: bytes, salen: bytes
) -> None:
    _paquete(entorno, A, extra={"public/index.html": HTML_CON_BLOQUES})
    extra = {} if modo is None else {"ES_WHATSAPP": modo}
    resultado = _instalar(entorno, A, systemctl, INDEXABLE="true", **extra)
    assert resultado.returncode == 0, resultado.stderr
    html = _index_instalado(entorno)
    assert quedan in html and salen not in html and b"mp-cta" not in html


def test_bloques_cta_en_original_dan_el_html_sin_marcadores_byte_a_byte(
    entorno: Entorno, systemctl: Path
) -> None:
    """Con false: el HTML es el mismo que sin bloques (la portada no cambia)."""
    original = (
        HTML_CON_BLOQUES.replace(b"<!-- mp-cta:original -->\n", b"")
        .replace(b"<!-- mp-cta:filtro -->\n<p>solo filtro</p>\n<!-- /mp-cta -->\n", b"")
        .replace(b"<!-- /mp-cta -->\n", b"")
    )
    _paquete(entorno, A, extra={"public/index.html": HTML_CON_BLOQUES})
    assert _instalar(entorno, A, systemctl, INDEXABLE="true").returncode == 0
    assert _index_instalado(entorno) == original


@pytest.mark.parametrize(
    "html",
    [
        b"<!-- mp-cta:filtro -->\n<p>sin cerrar</p>\n",
        b"<p>cierra sin abrir</p>\n<!-- /mp-cta -->\n",
        b"<!-- mp-cta:filtro -->\n<!-- mp-cta:original -->\n<!-- /mp-cta -->\n",
    ],
)
def test_bloques_cta_mal_formados_abortan_sin_activar_nada(
    entorno: Entorno, systemctl: Path, html: bytes
) -> None:
    _paquete(entorno, A, extra={"public/index.html": html})
    resultado = _instalar(entorno, A, systemctl)
    assert resultado.returncode == 1
    assert "bloques mp-cta mal formados" in resultado.stderr
    assert _activo(entorno) is None


@pytest.mark.parametrize(
    ("html", "linea"),
    [
        (b"<!-- mp-cta:otro -->\n<p>x</p>\n<!-- /mp-cta -->\n", "1:"),
        (b"<p>uno</p>\n<p>mp-cta:filtro en medio de un texto</p>\n", "2:"),
        (b"<p>uno</p>\n<!-- mp-cta:filtro --> y mas texto en la misma linea\n", "2:"),
        (b"<p>uno</p>\n<!--mp-cta:filtro-->\n", "2:"),
    ],
)
def test_un_marcador_mp_cta_invalido_dice_el_archivo_y_la_linea(
    entorno: Entorno, systemctl: Path, html: bytes, linea: str
) -> None:
    _paquete(entorno, A, extra={"public/index.html": html})
    resultado = _instalar(entorno, A, systemctl)
    assert resultado.returncode == 1
    assert "marcador mp-cta inválido en public/index.html" in resultado.stderr
    assert f"(línea: {linea}" in resultado.stderr
    assert _activo(entorno) is None


def test_un_marcador_de_cta_sin_reemplazar_fuera_de_la_configuracion_aborta(
    entorno: Entorno, systemctl: Path
) -> None:
    _paquete(entorno, A, extra={"public/assets/js/otro.js": b"var x = '__CTA_FILTRO__';\n"})
    resultado = _instalar(entorno, A, systemctl)
    assert resultado.returncode == 1
    assert "quedó un comodín del modo del CTA sin reemplazar" in resultado.stderr
    assert "otro.js" in resultado.stderr
    assert _activo(entorno) is None


def test_una_mencion_de_mp_cta_en_cualquier_tipo_de_archivo_aborta(
    entorno: Entorno, systemctl: Path
) -> None:
    css = b"/* se enlaza desde un bloque mp-cta:filtro */\n.a { color: red; }\n"
    _paquete(entorno, A, extra={"public/assets/css/otro.css": css})
    resultado = _instalar(entorno, A, systemctl)
    assert resultado.returncode == 1
    assert "mención de mp-cta sin resolver" in resultado.stderr and "otro.css" in resultado.stderr
    assert _activo(entorno) is None


def test_bloques_cta_tambien_con_marcas_de_comentario_js(entorno: Entorno, systemctl: Path) -> None:
    """Dentro de un <script> las marcas son /* mp-cta:modo */ (un <!-- rompería el módulo)."""
    js = (
        b"<script>\n/* mp-cta:original */\nvar a = 1;\n/* /mp-cta */\n"
        b"/* mp-cta:filtro */\nvar a = 2;\n/* /mp-cta */\n</script>\n" + ROBOTS
    )
    _paquete(entorno, A, extra={"public/index.html": js})
    assert _instalar(entorno, A, systemctl, INDEXABLE="true", ES_WHATSAPP="false").returncode == 0
    assert _index_instalado(entorno) == b"<script>\nvar a = 2;\n</script>\n" + ROBOTS


def test_crea_venv_desde_cero_si_no_existe(entorno: Entorno, systemctl: Path) -> None:
    """Ejercita la creación real de venv y verificación de requisitos en instalar.sh."""
    shutil.rmtree(entorno.raiz / "venv")
    _paquete(entorno, A)
    resultado = _instalar(entorno, A, systemctl)
    assert resultado.returncode == 0
    assert "== creando venv" in resultado.stdout
    assert (entorno.raiz / "venv" / "bin" / "python").is_file()


def test_aborta_si_falta_preparar_release_en_el_paquete(entorno: Entorno, systemctl: Path) -> None:
    _paquete(entorno, A, quitar=("scripts/preparar-release.sh",))
    resultado = _instalar(entorno, A, systemctl)
    assert resultado.returncode == 1
    assert "falta scripts/preparar-release.sh" in resultado.stderr
    assert _activo(entorno) is None


def test_rechaza_usuario_preparacion_invalido(entorno: Entorno, systemctl: Path) -> None:
    _paquete(entorno, A)
    resultado = _instalar(entorno, A, systemctl, MADY_USUARIO_PREPARACION="root;rm -rf /")
    assert resultado.returncode == 1
    assert "MADY_USUARIO_PREPARACION" in resultado.stderr
    assert _activo(entorno) is None


def test_releases_travesable_y_sin_escritura_para_grupo_ni_otros(
    entorno: Entorno, systemctl: Path
) -> None:
    _paquete(entorno, A)
    resultado = _instalar(entorno, A, systemctl)
    assert resultado.returncode == 0
    releases = entorno.raiz / "releases"
    assert (releases.stat().st_mode & 0o111) == 0o111
    destino = releases / A
    assert (destino.stat().st_mode & 0o022) == 0
