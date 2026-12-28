# SPDX-License-Identifier: AGPL-3.0-or-later
# src/domain/avisos/exceptions.py
from __future__ import annotations


class ErrorDeAviso(Exception):
    """No se pudo avisar. El texto nunca lleva el token, el chat ni la URL del monitor."""
