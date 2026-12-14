# SPDX-License-Identifier: AGPL-3.0-or-later
"""Configuración centralizada de logging a partir de `Ajustes`."""

from __future__ import annotations

import logging
from typing import Final

FORMATO_LOG: Final = "%(asctime)s %(levelname)s %(name)s %(message)s"
_NIVELES_VALIDOS: Final = frozenset({"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"})


def resolver_nivel(nivel: str) -> int:
    """Convierte el nombre de nivel (case-insensitive) a constante de `logging`."""
    nombre = nivel.strip().upper()
    if nombre not in _NIVELES_VALIDOS:
        return logging.INFO
    return int(getattr(logging, nombre))


def configurar_logging(nivel: str = "INFO") -> None:
    """Inicializa el logging raíz de la aplicación con el formato estándar."""
    logging.basicConfig(level=resolver_nivel(nivel), format=FORMATO_LOG)
