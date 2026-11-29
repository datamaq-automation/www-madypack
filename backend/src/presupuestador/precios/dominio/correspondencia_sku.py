"""Correspondencia combinación pública → SKU propio (tabla explícita, no derivada).

El modelo de 6 dígitos es opaco por medida (12,5 cm no entra en dos dígitos): va en la tabla.
El sufijo sale de la combinación: C con manija o S sin, M fija, I con logo o L sin.
El gramaje sale de la tabla fijada (51 combinaciones); si no hay, el SKU queda pendiente (None).
"""

from __future__ import annotations

from presupuestador.precios.dominio.gramaje_fijado import GRAMAJE_FIJADO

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
GRAMAJES_VALIDOS = (80, 100)


def sku_de_combinacion(
    *, papel: str, medida: str, manija: str, logo: str, gramaje: int | None
) -> str | None:
    """SKU de la combinación, o None si falta el gramaje. Un dato desconocido es error."""
    if medida not in MODELO_POR_MEDIDA:
        raise ValueError(f"medida sin modelo asignado: {medida!r}")
    if papel not in PAPEL_A_LETRA:
        raise ValueError(f"papel desconocido: {papel!r}")
    if manija not in ("Con manija", "Sin manija") or logo not in ("Con logo", "Sin logo"):
        raise ValueError("manija o logo desconocido")
    if gramaje is None:
        gramaje = GRAMAJE_FIJADO.get((papel, medida, manija, logo))
    if gramaje is None:
        return None
    if gramaje not in GRAMAJES_VALIDOS:
        raise ValueError(f"gramaje no válido: {gramaje}")
    sufijo = ("C" if manija == "Con manija" else "S") + "M" + ("I" if logo == "Con logo" else "L")
    return f"{MODELO_POR_MEDIDA[medida]}{PAPEL_A_LETRA[papel]}{gramaje:03d}{sufijo}"
