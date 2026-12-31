# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/deploy/test_csp_politica.py
"""csp-politica.txt: la CSP que cada versión lleva consigo (scripts/preparar-release.sh, #50)."""

from __future__ import annotations

import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
from collections.abc import Iterator
from pathlib import Path

import pytest
from src.infrastructure.cli.csp_importmap import hashes_del_html

RAIZ = Path(__file__).resolve().parents[2]
COMMIT = "a" * 40
IMPORT_MAP = '<script type="importmap">{"imports":{"/a.js":"/a.js?v=__VERSION__"}}</script>'


def _preparar(
    tmp_path: Path,
    *,
    cuerpo: str = IMPORT_MAP,
    plantilla: str | None = None,
    commit: str = COMMIT,
    informes: str = "",
) -> tuple[subprocess.CompletedProcess[str], Path]:
    version = tmp_path / commit[:8]
    shutil.copytree(RAIZ / "src", version / "src", ignore=shutil.ignore_patterns("__pycache__"))
    (version / "public").mkdir()
    pagina = '<html><head><meta name="robots" content="index, follow">\n{}</head></html>\n'
    (version / "public/index.html").write_text(pagina.format(cuerpo), encoding="utf-8")
    (version / "public/politica-de-privacidad.html").write_text(pagina.format(""), encoding="utf-8")
    shutil.copy(RAIZ / "public/.htaccess", version / "public/.htaccess")
    (version / "deploy").mkdir()
    texto = plantilla or (RAIZ / "deploy/csp-report-only.tmpl").read_text(encoding="utf-8")
    (version / "deploy" / "csp-report-only.tmpl").write_text(texto, encoding="utf-8")
    corrida = subprocess.run(
        ["bash", str(RAIZ / "scripts/preparar-release.sh")],
        capture_output=True,
        text=True,
        check=False,
        env={
            "PATH": os.environ["PATH"],
            "MADY_RELEASE_TMP": str(version),
            "MADY_COMMIT": commit,
            "MADY_PYTHON": sys.executable,
            "MADY_CSP_INFORMES": informes,
        },
    )
    return corrida, version


def test_la_politica_trae_los_hashes_de_la_pagina_publicada(tmp_path: Path) -> None:
    corrida, version = _preparar(tmp_path)
    assert corrida.returncode == 0, corrida.stderr
    politica = (version / "csp-politica.txt").read_text(encoding="utf-8")
    (hash_,) = hashes_del_html((version / "public/index.html").read_text(encoding="utf-8"))
    assert f"script-src 'self' '{hash_}' https://www.googletagmanager.com" in politica
    assert politica.startswith("default-src 'self'; ") and "object-src 'none'" in politica
    assert "Header" not in politica and "__" not in politica


def test_report_uri_solo_con_la_ruta_encendida(tmp_path: Path) -> None:
    for valor, esperado in (("", False), ("true", True)):
        corrida, version = _preparar(tmp_path, commit=("c" if valor else "d") * 40, informes=valor)
        assert corrida.returncode == 0, corrida.stderr
        politica = (version / "csp-politica.txt").read_text(encoding="utf-8")
        assert politica.endswith("; report-uri /api/csp-informe") is esperado
        assert "wss://madypack.com.ar" in politica
    corrida, _ = _preparar(tmp_path, commit="e" * 40, informes="si")
    assert corrida.returncode != 0


def test_dos_versiones_llevan_politicas_distintas(tmp_path: Path) -> None:
    _, una = _preparar(tmp_path)
    _, otra = _preparar(tmp_path, commit="b" * 40)
    assert (una / "csp-politica.txt").read_text() != (otra / "csp-politica.txt").read_text()


@pytest.mark.parametrize("cuerpo", [IMPORT_MAP, ""])
def test_es_un_solo_renglon_sin_salto_final(tmp_path: Path, cuerpo: str) -> None:
    corrida, version = _preparar(tmp_path, cuerpo=cuerpo)
    assert corrida.returncode == 0, corrida.stderr
    politica = (version / "csp-politica.txt").read_bytes()
    assert politica and all(0x20 <= byte <= 0x7E for byte in politica)


@pytest.mark.parametrize(
    "plantilla",
    [
        "# sin cabecera\n",
        "Header always set Content-Security-Policy-Report-Only \"default-src 'self'\"\n",
        "Header always set Content-Security-Policy-Report-Only \"script-src 'self' __OTRO__\"\n",
        "Header always set Content-Security-Policy-Report-Only \"script-src 'self' ñ\"\n",
        "Header always set Content-Security-Policy-Report-Only \"script-src 'self' x\"\n" * 2,
    ],
)
def test_una_plantilla_mala_corta_antes_de_activar(tmp_path: Path, plantilla: str) -> None:
    corrida, version = _preparar(tmp_path, plantilla=plantilla)
    assert corrida.returncode == 1 and "CSP" in corrida.stderr
    assert not (version / "csp-politica.txt").exists()


APACHE = Path("/usr/sbin/apache2")
MODULOS = Path("/usr/lib/apache2/modules")
CABECERA = "Content-Security-Policy-Report-Only"


@pytest.fixture
def servidor(tmp_path: Path) -> Iterator[tuple[Path, str]]:
    """Apache real con las líneas de CSP del vhost de ejemplo, sirviendo current/public."""
    if not (APACHE.exists() and (MODULOS / "mod_headers.so").exists()):
        pytest.skip("Apache no está instalado")
    vhost = (RAIZ / "deploy/vhost-produccion.conf.ejemplo").read_text(encoding="utf-8")
    csp = [x for x in vhost.splitlines() if x.strip().startswith(f"Header always set {CABECERA}")]
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        puerto = s.getsockname()[1]
    _activar(tmp_path, "inicial", None)
    modulos = ("mpm_event", "authz_core", "headers")
    conf = tmp_path / "httpd.conf"
    conf.write_text(
        "\n".join(
            [
                f"ServerRoot {tmp_path}",
                f"PidFile {tmp_path}/pid",
                f"ErrorLog {tmp_path}/error.log",
                f"Listen 127.0.0.1:{puerto}",
                "ServerName sitio.test",
                *(f"LoadModule {m}_module {MODULOS}/mod_{m}.so" for m in modulos),
                f"DocumentRoot {tmp_path}/current/public",
                *(x.replace("/opt/apache/madypack", str(tmp_path)) for x in csp),
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    proceso = subprocess.Popen([str(APACHE), "-f", str(conf), "-DFOREGROUND"])
    try:
        for _ in range(100):
            with socket.socket() as s:
                if s.connect_ex(("127.0.0.1", puerto)) == 0:
                    break
            time.sleep(0.05)
        yield tmp_path, f"http://127.0.0.1:{puerto}/index.html"
    finally:
        proceso.terminate()
        proceso.wait(timeout=10)


def _activar(raiz: Path, nombre: str, politica: str | None) -> None:
    """Como instalar.sh: cambia el enlace current/ de forma atómica y no recarga Apache."""
    publica = raiz / nombre / "public"
    publica.mkdir(parents=True, exist_ok=True)
    (publica / "index.html").write_text(nombre, encoding="utf-8")
    if politica is not None:
        (raiz / nombre / "csp-politica.txt").write_text(politica, encoding="utf-8")
    (raiz / "nuevo").symlink_to(raiz / nombre)
    (raiz / "nuevo").replace(raiz / "current")


def _pedir(url: str) -> tuple[str, str]:
    with urllib.request.urlopen(url, timeout=5) as respuesta:
        return respuesta.read().decode(), respuesta.headers[CABECERA]


def test_apache_cambia_la_cabecera_junto_con_la_pagina(servidor: tuple[Path, str]) -> None:
    raiz, url = servidor
    _activar(raiz, "una", "script-src 'sha256-una='")
    assert _pedir(url) == ("una", "script-src 'sha256-una='")
    _activar(raiz, "otra", "script-src 'sha256-otra='")
    assert _pedir(url) == ("otra", "script-src 'sha256-otra='")
    _activar(raiz, "una", "script-src 'sha256-una='")  # vuelta atrás
    assert _pedir(url) == ("una", "script-src 'sha256-una='")


@pytest.mark.parametrize("politica", [None, "", "script-src 'self'\n", "a\nb"])
def test_sin_un_archivo_sano_apache_usa_la_de_respaldo(
    servidor: tuple[Path, str], politica: str | None
) -> None:
    raiz, url = servidor
    _activar(raiz, "sana", "script-src 'sha256-sana='")
    _activar(raiz, "vieja", politica)
    pagina, cabecera = _pedir(url)  # con otro código que no sea 200, urlopen lanza
    assert pagina == "vieja"
    assert cabecera.startswith("default-src 'self'; script-src 'self' 'unsafe-inline' ")
