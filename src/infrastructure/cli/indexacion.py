# SPDX-License-Identifier: AGPL-3.0-or-later
# src/infrastructure/cli/indexacion.py
"""Generador de indexación. Corre en el despliegue, sobre la copia del frontend que se publica.

Uso: python -m infrastructure.cli.indexacion <carpeta-del-frontend>
Lee INDEXABLE del entorno: "true" o "false" (vacío = false). Cualquier otro valor es error.
Solo usa la biblioteca estándar: el instalador lo corre antes de crear el venv.
"""

from __future__ import annotations

import argparse
import re
import sys
from collections.abc import Mapping
from pathlib import Path

from src.domain.cotizaciones.services import archivo_de_ruta, llms_txt, robots_txt, sitemap_xml
from src.domain.cotizaciones.value_objects import (
    HEADER_NOINDEX,
    META_INDEX,
    META_NOINDEX,
    RUTAS_PUBLICAS,
)

PAGINAS_HTML = ("index.html", "politica-de-privacidad.html")
# Marca que lleva cada página interna publicada (templates/sitio/pages/internal.html.j2).
MARCA_PAGINA_INTERNA = '<meta name="tipo-pagina" content="interna">'
_META_ROBOTS = re.compile(r'<meta name="robots" content="[^"]*">')


def leer_indexable(entorno: Mapping[str, str] | None = None) -> bool:
    if entorno is None:
        from src.infrastructure.settings.config import entorno_actual

        mapa: Mapping[str, str] = entorno_actual()
    else:
        mapa = entorno
    valor = mapa.get("INDEXABLE", "false").strip().lower()
    if valor in ("", "false"):
        return False
    if valor == "true":
        return True
    raise ValueError(f"INDEXABLE debe ser true o false, no {valor!r}")


def _ajustar_meta_robots(ruta: Path, indexable: bool) -> None:
    """Con INDEXABLE=true solo cambia un noindex: respeta el resto de la etiqueta de la página."""
    texto = ruta.read_text(encoding="utf-8")
    etiquetas = _META_ROBOTS.findall(texto)
    if len(etiquetas) != 1:
        raise ValueError(f"se esperaba una etiqueta meta robots en {ruta}: {len(etiquetas)}")
    if not indexable:
        nueva = META_NOINDEX
    else:
        nueva = META_INDEX if "noindex" in etiquetas[0] else etiquetas[0]
    ruta.write_text(texto.replace(etiquetas[0], nueva), encoding="utf-8")


def _ajustar_htaccess(ruta: Path, indexable: bool) -> None:
    """El .htaccess del repo trae el noindex: se saca solo con INDEXABLE=true."""
    texto = ruta.read_text(encoding="utf-8")
    if HEADER_NOINDEX not in texto:
        raise ValueError(f"falta la cabecera noindex en {ruta}")
    if indexable:
        lineas = [linea for linea in texto.splitlines(keepends=True) if HEADER_NOINDEX not in linea]
        ruta.write_text("".join(lineas), encoding="utf-8")


def rutas_internas(destino: Path) -> tuple[str, ...]:
    """Páginas internas publicadas del frontend: los .html que llevan la marca de página interna."""
    return tuple(
        f"/{html.name}"
        for html in sorted(destino.glob("*.html"))
        if MARCA_PAGINA_INTERNA in html.read_text(encoding="utf-8")
    )


def leer_fechas(destino: Path, rutas: tuple[str, ...] = RUTAS_PUBLICAS) -> dict[str, str]:
    """Fechas reales de cambio por ruta, del archivo LASTMOD que arma scripts/empaquetar.sh.

    LASTMOD está junto a la carpeta del frontend (en la raíz del release) y tiene líneas
    "<archivo> AAAA-MM-DD". Sin LASTMOD, el sitemap queda sin lastmod: nunca se inventa una fecha.
    """
    archivo = destino.parent / "LASTMOD"
    if not archivo.is_file():
        return {}
    por_archivo: dict[str, str] = {}
    for linea in archivo.read_text(encoding="utf-8").splitlines():
        partes = linea.split()
        if len(partes) == 2:
            por_archivo[partes[0]] = partes[1]
    fechas = {}
    for ruta in rutas:
        if archivo_de_ruta(ruta) in por_archivo:
            fechas[ruta] = por_archivo[archivo_de_ruta(ruta)]
    return fechas


def generar(destino: Path, indexable: bool) -> None:
    """Escribe en `destino` los archivos que dependen de INDEXABLE."""
    for pagina in PAGINAS_HTML:
        _ajustar_meta_robots(destino / pagina, indexable)
    _ajustar_htaccess(destino / ".htaccess", indexable)
    (destino / "robots.txt").write_text(robots_txt(indexable), encoding="utf-8")
    sitemap = destino / "sitemap.xml"
    if indexable:
        rutas = (*RUTAS_PUBLICAS, *rutas_internas(destino))
        sitemap.write_text(sitemap_xml(leer_fechas(destino, rutas), rutas), encoding="utf-8")
    else:
        sitemap.unlink(missing_ok=True)
    llms = destino / "llms.txt"
    if indexable:
        llms.write_text(llms_txt(), encoding="utf-8")
    else:
        llms.unlink(missing_ok=True)


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="python -m src.infrastructure.cli.indexacion")
    parser.add_argument("--indexable", default=None)
    parser.add_argument("carpeta")
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return int(exc.code) if isinstance(exc.code, int) else 2
    try:
        entorno = {"INDEXABLE": args.indexable} if args.indexable is not None else None
        indexable = leer_indexable(entorno)
        generar(Path(args.carpeta), indexable)
    except (ValueError, OSError) as error:
        print(f"indexación: {error}", file=sys.stderr)
        return 1
    print(f"indexación generada: INDEXABLE={'true' if indexable else 'false'} en {args.carpeta}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
