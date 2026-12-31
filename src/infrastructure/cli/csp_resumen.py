# SPDX-License-Identifier: AGPL-3.0-or-later
# src/infrastructure/cli/csp_resumen.py
"""Muestra los conteos de la CSP: día, directiva, destino y cantidad (#50).

Uso: python -m src.infrastructure.cli.csp_resumen [ARCHIVO]
"""

from __future__ import annotations

import sys
from pathlib import Path

from src.infrastructure.settings.config import cargar_ajustes
from src.infrastructure.sqlite.repositories.csp import ConteosCspSQLite


def main(argumentos: list[str] | None = None) -> int:
    argumentos = sys.argv[1:] if argumentos is None else argumentos
    ruta = Path(argumentos[0]) if argumentos else cargar_ajustes().ruta_csp_informes
    for dia, directiva, destino, cantidad in ConteosCspSQLite(ruta).resumen():
        sys.stdout.write(f"{dia}\t{directiva}\t{destino}\t{cantidad}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
