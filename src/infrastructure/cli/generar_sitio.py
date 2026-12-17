# SPDX-License-Identifier: AGPL-3.0-or-later
"""CLI para generar o verificar todas las páginas estáticas declaradas en `PAGINAS`."""

from __future__ import annotations

import argparse
from collections.abc import Sequence

from infrastructure.plantillas.sitio import PAGINAS, Pagina, renderizar_pagina


def generar_todas(paginas: Sequence[Pagina] = PAGINAS) -> None:
    """Renderiza y escribe cada página de `paginas`."""
    for pagina in paginas:
        pagina.salida.write_text(renderizar_pagina(pagina), encoding="utf-8")


def verificar_todas(paginas: Sequence[Pagina] = PAGINAS) -> list[Pagina]:
    """Devuelve las páginas cuyo archivo en disco difiere del render actual."""
    desactualizadas: list[Pagina] = []
    for pagina in paginas:
        actual = pagina.salida.read_text(encoding="utf-8") if pagina.salida.is_file() else ""
        if actual != renderizar_pagina(pagina):
            desactualizadas.append(pagina)
    return desactualizadas


def main(argv: Sequence[str] | None = None) -> int:
    """Genera las páginas de `PAGINAS`, o verifica con `--verificar`."""
    parser = argparse.ArgumentParser(description="Genera las páginas estáticas del sitio.")
    parser.add_argument(
        "--verificar",
        action="store_true",
        help="No escribe; sale con 1 si alguna página difiere del render actual.",
    )
    args = parser.parse_args(list(argv) if argv is not None else None)
    if args.verificar:
        desactualizadas = verificar_todas()
        for pagina in desactualizadas:
            print(f"{pagina.salida} está desactualizado respecto de {pagina.plantilla}")
        return 1 if desactualizadas else 0
    generar_todas()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
