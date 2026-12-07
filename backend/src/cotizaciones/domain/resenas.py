# SPDX-License-Identifier: AGPL-3.0-or-later
"""Reseñas públicas del negocio para la sección de opiniones. Solo texto plano, sin datos extra."""

from __future__ import annotations

from dataclasses import dataclass

MAX_RESENAS = 3


@dataclass(frozen=True, slots=True)
class Resena:
    autor: str
    estrellas: int
    texto: str
    fecha: str


@dataclass(frozen=True, slots=True)
class Resenas:
    promedio: float | None
    total: int
    url: str
    resenas: tuple[Resena, ...]

    @staticmethod
    def vacia() -> Resenas:
        """Sin reseñas: el front sigue sin la sección y deja solo el enlace a Google."""
        return Resenas(promedio=None, total=0, url="", resenas=())
