# SPDX-License-Identifier: AGPL-3.0-or-later
# src/domain/asistente/exceptions.py
"""Errores del asistente."""

from __future__ import annotations


class PublicacionRechazada(Exception):
    """Es seguro que el mensaje no llegó a Chatwoot: se puede volver a atender."""
