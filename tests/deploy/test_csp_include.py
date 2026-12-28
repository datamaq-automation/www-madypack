# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/deploy/test_csp_include.py
"""deploy/csp-include.sh: escribe, valida, recarga y restaura la cabecera CSP, sin tocar servidores.

Apache se simula con un «httpd» falso que registra lo que recibe y falla según variables de prueba.
"""

import os
import stat
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
SCRIPT = RAIZ / "deploy" / "csp-include.sh"
PLANTILLA = RAIZ / "deploy" / "csp-report-only.tmpl"
HASH = "sha256-PaYLKLhjAz7nruD2ZHyc/CDSvPgvmSbUJ/AStV4qidk="

HTTPD_FALSO = """#!/usr/bin/env bash
echo "$*" >> "$LOG_HTTPD"
if [[ "$*" == *"-t"* ]]; then [ -z "${FALLA_T:-}" ]; exit $?; fi
if [[ "$*" == *"graceful"* ]]; then [ -z "${FALLA_R:-}" ]; exit $?; fi
exit 0
"""


@pytest.fixture
def entorno(tmp_path: Path) -> dict[str, str]:
    httpd = tmp_path / "httpd"
    httpd.write_text(HTTPD_FALSO, encoding="utf-8")
    httpd.chmod(0o755)
    hashes = tmp_path / "csp-importmap.txt"
    hashes.write_text(f"index.html\t{HASH}\n", encoding="utf-8")
    return {
        **os.environ,
        "MADY_HTTPD": str(httpd),
        "MADY_USAR_SUDO": "0",
        "LOG_HTTPD": str(tmp_path / "httpd.log"),
        "HASHES": str(hashes),
    }


def _correr(
    entorno: dict[str, str], destino: Path, extra: dict[str, str] | None = None
) -> subprocess.CompletedProcess[str]:
    env = {**entorno, **(extra or {})}
    return subprocess.run(
        ["bash", str(SCRIPT), entorno["HASHES"], str(PLANTILLA), str(destino)],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def _log(entorno: dict[str, str]) -> str:
    p = Path(entorno["LOG_HTTPD"])
    return p.read_text(encoding="utf-8") if p.exists() else ""


def test_la_plantilla_tiene_el_token_del_hash_y_ninguna_linea_de_mas() -> None:
    texto = PLANTILLA.read_text(encoding="utf-8")
    assert texto.count("__HASHES_IMPORTMAP__") == 1
    assert "Content-Security-Policy-Report-Only" in texto


def test_simulacion_no_escribe_ni_recarga(entorno: dict[str, str], tmp_path: Path) -> None:
    destino = tmp_path / "madypack-csp.conf"
    r = _correr(entorno, destino, {"MADY_CSP_SIMULAR": "1", "MADY_CSP_RECARGAR": "1"})
    assert r.returncode == 0, r.stderr
    assert not destino.exists()
    assert _log(entorno) == ""
    assert f"'{HASH}'" in r.stdout


def test_escribe_la_cabecera_con_el_hash_y_permisos_644(
    entorno: dict[str, str], tmp_path: Path
) -> None:
    destino = tmp_path / "madypack-csp.conf"
    r = _correr(entorno, destino)
    assert r.returncode == 0, r.stderr
    texto = destino.read_text(encoding="utf-8")
    assert "Header always set Content-Security-Policy-Report-Only" in texto
    assert f"'{HASH}'" in texto
    assert "__HASHES_IMPORTMAP__" not in texto
    assert "'unsafe-inline'" not in texto.split("script-src")[1].split(";")[0]
    assert stat.S_IMODE(destino.stat().st_mode) == 0o644


def test_guarda_el_anterior_y_no_recarga_sin_el_permiso(
    entorno: dict[str, str], tmp_path: Path
) -> None:
    destino = tmp_path / "madypack-csp.conf"
    destino.write_text("ANTERIOR\n", encoding="utf-8")
    r = _correr(entorno, destino)
    assert r.returncode == 0, r.stderr
    assert (tmp_path / "madypack-csp.conf.anterior").read_text(encoding="utf-8") == "ANTERIOR\n"
    assert "graceful" not in _log(entorno)


def test_si_la_validacion_falla_restaura_la_anterior(
    entorno: dict[str, str], tmp_path: Path
) -> None:
    destino = tmp_path / "madypack-csp.conf"
    destino.write_text("ANTERIOR\n", encoding="utf-8")
    r = _correr(entorno, destino, {"FALLA_T": "1", "MADY_CSP_RECARGAR": "1"})
    assert r.returncode == 1
    assert destino.read_text(encoding="utf-8") == "ANTERIOR\n"
    assert "graceful" not in _log(entorno)


def test_si_la_validacion_falla_sin_anterior_borra_lo_escrito(
    entorno: dict[str, str], tmp_path: Path
) -> None:
    destino = tmp_path / "madypack-csp.conf"
    r = _correr(entorno, destino, {"FALLA_T": "1"})
    assert r.returncode == 1
    assert not destino.exists()


def test_recarga_solo_con_el_permiso_y_si_valida(entorno: dict[str, str], tmp_path: Path) -> None:
    destino = tmp_path / "madypack-csp.conf"
    r = _correr(entorno, destino, {"MADY_CSP_RECARGAR": "1"})
    assert r.returncode == 0, r.stderr
    assert "graceful" in _log(entorno)


def test_si_la_recarga_falla_vuelve_a_la_anterior(entorno: dict[str, str], tmp_path: Path) -> None:
    destino = tmp_path / "madypack-csp.conf"
    destino.write_text("ANTERIOR\n", encoding="utf-8")
    r = _correr(entorno, destino, {"FALLA_R": "1", "MADY_CSP_RECARGAR": "1"})
    assert r.returncode == 1
    assert destino.read_text(encoding="utf-8") == "ANTERIOR\n"


def test_sin_hash_valido_no_escribe_nada(entorno: dict[str, str], tmp_path: Path) -> None:
    Path(entorno["HASHES"]).write_text("index.html\tno-es-un-hash\n", encoding="utf-8")
    destino = tmp_path / "madypack-csp.conf"
    r = _correr(entorno, destino)
    assert r.returncode == 1
    assert not destino.exists()


def test_incluye_todos_los_hashes_distintos_en_script_src(
    entorno: dict[str, str], tmp_path: Path
) -> None:
    hash_tema = "sha256-AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA="
    Path(entorno["HASHES"]).write_text(
        f"index.html\t{HASH}\nindex.html\t{hash_tema}\n404.html\t{hash_tema}\n",
        encoding="utf-8",
    )
    destino = tmp_path / "madypack-csp.conf"
    r = _correr(entorno, destino)
    assert r.returncode == 0, r.stderr
    script_src = destino.read_text(encoding="utf-8").split("script-src")[1].split(";")[0]
    assert f"'{HASH}'" in script_src
    assert f"'{hash_tema}'" in script_src
