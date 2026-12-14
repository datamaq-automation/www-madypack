# SPDX-License-Identifier: AGPL-3.0-or-later
"""Generador estático de `public/politica-de-privacidad.html` con Jinja2 desde YAML."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import jinja2
import yaml

from infrastructure.settings.config import RAIZ_REPO

RAIZ_PLANTILLAS = RAIZ_REPO / "templates"
RAIZ_CONTENIDO = RAIZ_REPO / "content"
RUTA_YAML = RAIZ_CONTENIDO / "politica-de-privacidad.yaml"
RUTA_PLANTILLA = RAIZ_PLANTILLAS / "pages" / "politica-de-privacidad.html.j2"
RUTA_SALIDA_POR_DEFECTO = RAIZ_REPO / "public" / "politica-de-privacidad.html"


def cargar_datos(ruta_yaml: Path = RUTA_YAML) -> dict[str, Any]:
    """Lee el YAML de la política de privacidad y valida su estructura raíz."""
    datos = yaml.safe_load(ruta_yaml.read_text(encoding="utf-8"))
    if not isinstance(datos, dict):
        raise ValueError(f"Se esperaba un mapeo YAML en {ruta_yaml}")
    return datos


def renderizar(
    ruta_yaml: Path = RUTA_YAML,
    ruta_plantilla: Path = RUTA_PLANTILLA,
) -> str:
    """Renderiza el HTML estático desde el YAML y la plantilla Jinja2."""
    datos = cargar_datos(ruta_yaml)
    if ruta_plantilla.is_relative_to(RAIZ_PLANTILLAS):
        base_loader = RAIZ_PLANTILLAS
        nombre_plantilla = ruta_plantilla.relative_to(RAIZ_PLANTILLAS).as_posix()
    else:
        base_loader = ruta_plantilla.parent
        nombre_plantilla = ruta_plantilla.name
    entorno = jinja2.Environment(
        loader=jinja2.FileSystemLoader(str(base_loader)),
        autoescape=jinja2.select_autoescape(["html", "j2"]),
        trim_blocks=True,
        lstrip_blocks=True,
        keep_trailing_newline=True,
    )
    plantilla = entorno.get_template(nombre_plantilla)
    return plantilla.render(**datos)


def generar(
    destino: Path = RUTA_SALIDA_POR_DEFECTO,
    ruta_yaml: Path = RUTA_YAML,
    ruta_plantilla: Path = RUTA_PLANTILLA,
) -> Path:
    """Escribe el HTML generado en `destino`."""
    html = renderizar(ruta_yaml=ruta_yaml, ruta_plantilla=ruta_plantilla)
    destino.write_text(html, encoding="utf-8")
    return destino


def main(argv: Sequence[str] | None = None) -> int:
    """Punto de entrada CLI: regenera el HTML o verifica que esté sincronizado."""
    parser = argparse.ArgumentParser(
        description="Genera public/politica-de-privacidad.html desde su YAML y plantilla Jinja2."
    )
    parser.add_argument(
        "--salida",
        type=Path,
        default=RUTA_SALIDA_POR_DEFECTO,
        help="Ruta de salida del HTML generado.",
    )
    parser.add_argument(
        "--verificar",
        action="store_true",
        help="No escribe; sale con 1 si el archivo difiere del render actual.",
    )
    args = parser.parse_args(list(argv) if argv is not None else None)
    esperado = renderizar()
    if args.verificar:
        actual = args.salida.read_text(encoding="utf-8") if args.salida.is_file() else ""
        if actual != esperado:
            print(f"{args.salida} está desactualizado respecto de {RUTA_YAML.name}")
            return 1
        return 0
    generar(destino=args.salida)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
