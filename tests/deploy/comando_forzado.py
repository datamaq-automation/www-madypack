# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/deploy/comando_forzado.py
"""Extrae el command= de deploy/authorized_keys.ejemplo con las reglas de escape de authorized_keys.

OpenSSH lee el valor entre comillas de command=: dentro, \\" es una comilla y \\\\ es una barra. Así
replicamos lo que hace sshd antes de ejecutar `<shell de la cuenta> -c "<command>"`.
"""

from __future__ import annotations

from pathlib import Path

AUTHORIZED_KEYS = Path(__file__).resolve().parents[2] / "deploy" / "authorized_keys.ejemplo"

RUTA_WRAPPER_REAL = "/usr/local/sbin/deploy-madypack-staging-ssh-wrapper"
RUTA_INSTALADOR_REAL = "/usr/local/sbin/madypack-staging-install"
INCOMING_REAL = "/var/lib/deploy-madypack-staging/incoming"


def leer_command(archivo: Path = AUTHORIZED_KEYS) -> str:
    """Devuelve el valor de command= tal como lo recibe el shell de sshd (ya sin escapes)."""
    for linea in archivo.read_text(encoding="utf-8").splitlines():
        if linea.startswith('command="'):
            resto = linea[len('command="') :]
            valor: list[str] = []
            i = 0
            while i < len(resto):
                c = resto[i]
                if c == "\\" and i + 1 < len(resto) and resto[i + 1] in ('"', "\\"):
                    valor.append(resto[i + 1])
                    i += 2
                    continue
                if c == '"':
                    return "".join(valor)
                valor.append(c)
                i += 1
            raise ValueError("command= sin cierre de comillas")
    raise ValueError("no hay command= en authorized_keys.ejemplo")


def adaptar_a_prueba(command: str, wrapper: Path, instalador: Path, incoming: Path) -> str:
    """Solo cambia las rutas absolutas del servidor por las de la prueba. Lo demás queda intacto.
    MADY_USAR_SUDO=0 se agrega porque el sudo real no existe en la prueba
    (el servidor usa el default 1)."""
    assert command.count(RUTA_WRAPPER_REAL) == 1
    assert command.count(RUTA_INSTALADOR_REAL) == 1
    assert command.count(INCOMING_REAL) == 1
    return (
        command.replace(RUTA_WRAPPER_REAL, f"MADY_USAR_SUDO=0 {wrapper}")
        .replace(RUTA_INSTALADOR_REAL, str(instalador))
        .replace(INCOMING_REAL, str(incoming))
    )
