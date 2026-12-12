# SPDX-License-Identifier: AGPL-3.0-or-later
"""Excepciones del costeo."""

from __future__ import annotations


class ValorNoAplicable(ValueError):
    """El cambio viola la regla de vigencia (empieza antes o el mismo día que el último vigente)."""
