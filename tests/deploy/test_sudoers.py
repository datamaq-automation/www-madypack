# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/deploy/test_sudoers.py
"""Pruebas de la regla sudoers de ejemplo en deploy/sudoers.ejemplo.

Verifica la sintaxis con visudo (si está disponible) y comprueba con fnmatch(3)
-que es la función que usa sudo para comparar patrones- que la regla del instalador
acepta exclusivamente commits de exactamente 40 caracteres hexadecimales minúsculos
y rechaza cualquier otro argumento o inyección.
"""

from __future__ import annotations

import fnmatch
import shutil
import subprocess
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
SUDOERS = RAIZ / "deploy" / "sudoers.ejemplo"
COMMIT_VALIDO = "a1b2c3d4e5f60718293a4b5c6d7e8f9012345678"


def _extraer_regla_instalador() -> str:
    for linea in SUDOERS.read_text(encoding="utf-8").splitlines():
        linea = linea.strip()
        if "/usr/local/sbin/madypack-staging-install" in linea:
            return linea
    raise AssertionError(f"no se encontró la regla del instalador en {SUDOERS}")


def test_sudoers_sintaxis_valida_con_visudo() -> None:
    visudo = shutil.which("visudo") or "/usr/sbin/visudo"
    if not Path(visudo).is_file():
        return
    res = subprocess.run([visudo, "-cf", str(SUDOERS)], capture_output=True, text=True)
    assert res.returncode == 0, f"visudo falló: {res.stderr}"


def test_sudoers_no_usa_comodin_asterisco() -> None:
    regla = _extraer_regla_instalador()
    # No debe terminar con comodín '*' para evitar argumentos arbitrarios.
    assert not regla.endswith(" *")


def test_sudoers_acepta_commit_hexadecimal_de_40_caracteres() -> None:
    regla = _extraer_regla_instalador()
    partes = regla.split()
    patron_comando = partes[-2] + " " + partes[-1]
    comando = f"/usr/local/sbin/madypack-staging-install {COMMIT_VALIDO}"
    assert fnmatch.fnmatchcase(comando, patron_comando)


def test_sudoers_rechaza_argumentos_no_hexadecimales_o_longitud_incorrecta() -> None:
    regla = _extraer_regla_instalador()
    partes = regla.split()
    patron_comando = partes[-2] + " " + partes[-1]

    argumentos_invalidos = [
        "a" * 39,
        "a" * 41,
        "g" * 40,
        "A" * 40,  # solo minúsculas
        "; id",
        "$(id)",
        f"{COMMIT_VALIDO} extra",
        "--revertir " + COMMIT_VALIDO,
        "",
    ]
    for arg in argumentos_invalidos:
        comando = f"/usr/local/sbin/madypack-staging-install {arg}"
        assert not fnmatch.fnmatchcase(comando, patron_comando), f"no debió coincidir: {arg}"
