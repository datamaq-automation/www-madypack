"""Generador de indexación. Corre en el despliegue, sobre la copia del frontend que se publica.

Uso: python -m cotizaciones.infrastructure.indexacion <carpeta-del-frontend>
Lee INDEXABLE del entorno (o de backend/.env). Default: false.
"""

from __future__ import annotations

import sys
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

from cotizaciones.domain.indexacion import (
    HEADER_NOINDEX,
    MARCA_META_ROBOTS,
    MARCA_X_ROBOTS,
    META_NOINDEX,
    robots_txt,
    sitemap_xml,
)
from cotizaciones.infrastructure.config import RUTA_BACKEND

PAGINAS_HTML = ("index.html", "politica-de-privacidad.html")


class _IndexacionEnv(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore", case_sensitive=False)
    indexable: bool = False


def leer_indexable() -> bool:
    return _IndexacionEnv(_env_file=RUTA_BACKEND / ".env").indexable  # type: ignore[call-arg]


def _reemplazar_marca(ruta: Path, marca: str, reemplazo: str) -> None:
    texto = ruta.read_text(encoding="utf-8")
    if marca not in texto:
        # Ya generado o marca borrada. El despliegue copia del repo y genera una sola vez.
        raise ValueError(f"falta la marca {marca!r} en {ruta}")
    ruta.write_text(texto.replace(marca, reemplazo), encoding="utf-8")


def generar(destino: Path, indexable: bool) -> None:
    """Escribe en `destino` los archivos que dependen de INDEXABLE."""
    meta = META_NOINDEX if not indexable else ""
    header = HEADER_NOINDEX if not indexable else ""
    for pagina in PAGINAS_HTML:
        _reemplazar_marca(destino / pagina, MARCA_META_ROBOTS, meta)
    _reemplazar_marca(destino / ".htaccess", MARCA_X_ROBOTS, header)
    (destino / "robots.txt").write_text(robots_txt(indexable), encoding="utf-8")
    (destino / "sitemap.xml").write_text(sitemap_xml(), encoding="utf-8")


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print(
            "uso: python -m cotizaciones.infrastructure.indexacion <carpeta-del-frontend>",
            file=sys.stderr,
        )
        return 2
    indexable = leer_indexable()
    generar(Path(argv[0]), indexable)
    print(f"indexación generada: INDEXABLE={'true' if indexable else 'false'} en {argv[0]}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
