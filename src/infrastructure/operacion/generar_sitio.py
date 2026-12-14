# SPDX-License-Identifier: AGPL-3.0-or-later
"""Generador estático de páginas HTML desde `templates/` hacia `public/`."""

from __future__ import annotations

import argparse
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import jinja2

from infrastructure.settings.config import RAIZ_REPO

RAIZ_PLANTILLAS = RAIZ_REPO / "templates"
PAGINA_INICIO = "pages/inicio.html.j2"
RUTA_INICIO_POR_DEFECTO = RAIZ_REPO / "public" / "index.html"


def crear_entorno(raiz_plantillas: Path = RAIZ_PLANTILLAS) -> jinja2.Environment:
    """Crea el entorno Jinja2 para plantillas HTML estáticas."""
    return jinja2.Environment(
        loader=jinja2.FileSystemLoader(str(raiz_plantillas)),
        autoescape=jinja2.select_autoescape(["html", "j2"]),
        keep_trailing_newline=True,
    )


def renderizar(
    pagina: str = PAGINA_INICIO,
    *,
    datos: Mapping[str, Any] | None = None,
    raiz_plantillas: Path = RAIZ_PLANTILLAS,
) -> str:
    """Renderiza una plantilla relativa a `templates/` y devuelve su HTML."""
    entorno = crear_entorno(raiz_plantillas)
    plantilla = entorno.get_template(pagina)
    return plantilla.render(**(datos or {}))


def generar(
    destino: Path = RUTA_INICIO_POR_DEFECTO,
    pagina: str = PAGINA_INICIO,
    *,
    datos: Mapping[str, Any] | None = None,
    raiz_plantillas: Path = RAIZ_PLANTILLAS,
) -> Path:
    """Escribe el HTML renderizado de `pagina` en `destino`."""
    html = renderizar(pagina=pagina, datos=datos, raiz_plantillas=raiz_plantillas)
    destino.write_text(html, encoding="utf-8")
    return destino


def main(argv: Sequence[str] | None = None) -> int:
    """CLI: genera o verifica una página estática desde `templates/`."""
    parser = argparse.ArgumentParser(description="Genera páginas estáticas desde templates/.")
    parser.add_argument("--pagina", default=PAGINA_INICIO, help="Plantilla relativa a templates/.")
    parser.add_argument(
        "--salida", type=Path, default=RUTA_INICIO_POR_DEFECTO, help="Archivo destino."
    )
    parser.add_argument(
        "--verificar",
        action="store_true",
        help="No escribe; sale con 1 si el archivo difiere del render actual.",
    )
    args = parser.parse_args(list(argv) if argv is not None else None)
    esperado = renderizar(pagina=args.pagina)
    if args.verificar:
        actual = args.salida.read_text(encoding="utf-8") if args.salida.is_file() else ""
        if actual != esperado:
            print(f"{args.salida} está desactualizado respecto de {args.pagina}")
            return 1
        return 0
    generar(destino=args.salida, pagina=args.pagina)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
