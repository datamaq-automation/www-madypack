# SPDX-License-Identifier: AGPL-3.0-or-later
"""Servicios de dominio del catálogo: enumeración de combinaciones válidas."""

from __future__ import annotations

from collections.abc import Iterator

from domain.catalogo.value_objects import (
    LOGOS,
    MANIJAS,
    MEDIDAS,
    PAPELES,
    Combinacion,
    Medida,
)


def todas_las_combinaciones() -> Iterator[Combinacion]:
    """Las combinaciones válidas del catálogo: 10 medidas x 2 manijas x 2 papeles x 2 logos."""
    for papel in PAPELES:
        for manija in MANIJAS:
            for texto in MEDIDAS:
                for logo in LOGOS:
                    yield Combinacion(papel, manija, Medida(texto), logo)
