# SPDX-License-Identifier: AGPL-3.0-or-later
"""Excepciones de cotizaciones."""

from __future__ import annotations


class ConflictoDeCuerpo(ValueError):
    """La clave externa ya existe con otro cuerpo."""


class ErroresDeValidacion(Exception):
    """Lista de campos inválidos. El nombre de cada campo coincide con el `name` del HTML."""

    def __init__(self, campos: list[str]) -> None:
        super().__init__(f"campos inválidos: {', '.join(campos)}")
        self.campos = sorted(set(campos))
