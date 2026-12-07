# SPDX-License-Identifier: AGPL-3.0-or-later
"""Correspondencia combinación pública → SKU propio (tabla explícita, no derivada).

El modelo de 6 dígitos es opaco por medida (12,5 cm no entra en dos dígitos): va en la tabla.
Verificado contra catalogo/correspondencia_bolsas.json de xubio-api (11 medidas, sin diferencias).
El sufijo sale de la combinación: C con manija o S sin, M fija, I con logo o L sin.
El gramaje: el observado (51 combinaciones, GRAMAJE_FIJADO); el resto, 100 g por decisión del dueño
(29/11/2026: es donde la máquina está optimizada). El 80 g es un producto aparte, fuera del sitio.
"""

from __future__ import annotations

from domain.precios.gramaje_fijado import GRAMAJE_FIJADO

GRAMAJE_POR_DEFECTO = 100  # decisión del dueño (29/11/2026), no un dato medido

MODELO_POR_MEDIDA: dict[str, str] = {
    "12,5 x 8 x 19 cm": "120819",
    "12,5 x 8 x 26 cm": "120826",
    "12,5 x 8 x 40 cm": "120840",
    "12,5 x 8 x 41 cm": "120841",
    "16 x 10 x 24 cm": "161024",
    "22 x 10 x 30 cm": "221030",
    "22 x 10 x 41 cm": "221041",
    "26 x 12 x 36 cm": "261236",
    "28 x 16 x 38 cm": "281638",
    "30 x 12 x 32 cm": "301232",
    "30 x 12 x 41 cm": "301241",
}
PAPEL_A_LETRA: dict[str, str] = {"Kraft marrón": "M", "Kraft blanco": "B"}


def gramaje_de_combinacion(papel: str, medida: str, manija: str, logo: str) -> int:
    """Gramaje observado si lo hay; si no, el por defecto del dueño."""
    return GRAMAJE_FIJADO.get((papel, medida, manija, logo), GRAMAJE_POR_DEFECTO)


def sku_de_combinacion(*, papel: str, medida: str, manija: str, logo: str) -> str:
    """SKU de la combinación. Un dato desconocido es error, no se adivina."""
    if medida not in MODELO_POR_MEDIDA:
        raise ValueError(f"medida sin modelo asignado: {medida!r}")
    if papel not in PAPEL_A_LETRA:
        raise ValueError(f"papel desconocido: {papel!r}")
    if manija not in ("Con manija", "Sin manija") or logo not in ("Con logo", "Sin logo"):
        raise ValueError("manija o logo desconocido")
    gramaje = gramaje_de_combinacion(papel, medida, manija, logo)
    sufijo = ("C" if manija == "Con manija" else "S") + "M" + ("I" if logo == "Con logo" else "L")
    return f"{MODELO_POR_MEDIDA[medida]}{PAPEL_A_LETRA[papel]}{gramaje:03d}{sufijo}"
