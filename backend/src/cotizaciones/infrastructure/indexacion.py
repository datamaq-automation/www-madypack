"""Generador de indexación. Corre en el despliegue, sobre la copia del frontend que se publica.

Uso: python -m cotizaciones.infrastructure.indexacion <carpeta-del-frontend>
Lee INDEXABLE del entorno: "true" o "false" (vacío = false). Cualquier otro valor es error.
Solo usa la biblioteca estándar: el instalador lo corre antes de crear el venv.
"""

from __future__ import annotations

import os
import sys
from collections.abc import Mapping
from pathlib import Path

from cotizaciones.domain.indexacion import (
    HEADER_NOINDEX,
    MARCA_META_ROBOTS,
    MARCA_X_ROBOTS,
    META_NOINDEX,
    robots_txt,
    sitemap_xml,
)

PAGINAS_HTML = (
    "index.html",
    "politica-de-privacidad.html",
    "terminos-y-condiciones/index.html",
    "contacto/index.html",
    "quienes-somos/index.html",
)


def leer_indexable(entorno: Mapping[str, str] | None = None) -> bool:
    valor = (os.environ if entorno is None else entorno).get("INDEXABLE", "false").strip().lower()
    if valor in ("", "false"):
        return False
    if valor == "true":
        return True
    raise ValueError(f"INDEXABLE debe ser true o false, no {valor!r}")


def _reemplazar_marca(ruta: Path, marca: str, reemplazo: str) -> None:
    texto = ruta.read_text(encoding="utf-8")
    if marca not in texto:
        # Ya generado o marca borrada. El despliegue copia del repo y genera una sola vez.
        raise ValueError(f"falta la marca {marca!r} en {ruta}")
    ruta.write_text(texto.replace(marca, reemplazo), encoding="utf-8")


def generar(destino: Path, indexable: bool) -> None:
    """Escribe en `destino` los archivos que dependen de INDEXABLE."""
    meta = "" if indexable else META_NOINDEX
    header = "" if indexable else HEADER_NOINDEX
    for pagina in PAGINAS_HTML:
        _reemplazar_marca(destino / pagina, MARCA_META_ROBOTS, meta)
    _reemplazar_marca(destino / ".htaccess", MARCA_X_ROBOTS, header)
    (destino / "robots.txt").write_text(robots_txt(indexable), encoding="utf-8")
    sitemap = destino / "sitemap.xml"
    if indexable:
        sitemap.write_text(sitemap_xml(), encoding="utf-8")
    else:
        sitemap.unlink(missing_ok=True)


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print(
            "uso: python -m cotizaciones.infrastructure.indexacion <carpeta-del-frontend>",
            file=sys.stderr,
        )
        return 2
    try:
        indexable = leer_indexable()
        generar(Path(argv[0]), indexable)
    except (ValueError, OSError) as error:
        print(f"indexación: {error}", file=sys.stderr)
        return 1
    print(f"indexación generada: INDEXABLE={'true' if indexable else 'false'} en {argv[0]}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
