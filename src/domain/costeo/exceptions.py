# SPDX-License-Identifier: AGPL-3.0-or-later
# src/domain/costeo/exceptions.py
"""Excepciones del costeo."""

from __future__ import annotations


class CuentaSinMapear(ValueError):
    """Una cuenta del asiento no está en el mapa cuenta → grupo. Falla en vez de ignorarla."""


class ValorNoAplicable(ValueError):
    """El cambio viola la regla de vigencia (empieza antes o el mismo día que el último vigente)."""
