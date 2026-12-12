# SPDX-License-Identifier: AGPL-3.0-or-later
"""Excepciones de cotizaciones."""

from __future__ import annotations


class ConflictoDeCuerpo(ValueError):
    """La clave externa ya existe con otro cuerpo."""
