# SPDX-License-Identifier: AGPL-3.0-or-later
# src/infrastructure/cli/generar_sitio.py
"""CLI para generar o verificar las páginas estáticas: las fijas y las internas publicadas."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path

from src.infrastructure.plantillas.paginas_internas import (
    cargar_paginas,
    enlaces_en_portada,
    pagina_a_pagina,
    paginas_publicadas,
    url_de_inicio,
)
from src.infrastructure.plantillas.sitio import PAGINAS, RAIZ_PUBLIC, Pagina, renderizar_pagina


def _portada_con_enlaces(portada: Pagina, enlaces: list[dict[str, str]]) -> Pagina:
    """La portada con los enlaces a páginas internas que lo pidieron. Sin enlaces, no cambia."""
    datos_base = portada.cargar_datos

    def cargar() -> dict[str, object]:
        return {**datos_base(), "enlaces_paginas": enlaces}

    return replace(portada, cargar_datos=cargar)


def paginas_a_generar() -> list[Pagina]:
    """Las páginas fijas, más cada página interna con `publicada: true` en data/sitio/pages/."""
    url = url_de_inicio()
    publicadas = paginas_publicadas()
    fijas = list(PAGINAS)
    if enlaces := enlaces_en_portada(publicadas):
        fijas[0] = _portada_con_enlaces(fijas[0], enlaces)
    return [*fijas, *(pagina_a_pagina(p, url) for p in publicadas)]


def archivos_retirados() -> list[Path]:
    """Archivos de páginas internas declaradas y ya no publicadas. Solo se tocan esos archivos."""
    return [
        RAIZ_PUBLIC / p.archivo
        for p in cargar_paginas()
        if not p.publicada and (RAIZ_PUBLIC / p.archivo).is_file()
    ]


def generar_todas(paginas: Sequence[Pagina] | None = None) -> None:
    """Renderiza y escribe cada página, y retira las internas que ya no están publicadas."""
    for pagina in paginas if paginas is not None else paginas_a_generar():
        pagina.salida.write_text(renderizar_pagina(pagina), encoding="utf-8")
    for archivo in archivos_retirados():
        archivo.unlink()


def verificar_todas(paginas: Sequence[Pagina] | None = None) -> list[Pagina]:
    """Devuelve las páginas cuyo archivo en disco difiere del render actual."""
    desactualizadas: list[Pagina] = []
    for pagina in paginas if paginas is not None else paginas_a_generar():
        actual = pagina.salida.read_text(encoding="utf-8") if pagina.salida.is_file() else ""
        if actual != renderizar_pagina(pagina):
            desactualizadas.append(pagina)
    return desactualizadas


def main(argv: Sequence[str] | None = None) -> int:
    """Genera las páginas, o verifica con `--verificar`."""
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
        for archivo in archivos_retirados():
            print(f"{archivo} sobra: su página ya no está publicada")
        return 1 if desactualizadas or archivos_retirados() else 0
    generar_todas()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
