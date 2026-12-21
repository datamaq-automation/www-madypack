# SPDX-License-Identifier: AGPL-3.0-or-later
# src/infrastructure/plantillas/entorno.py
"""Entorno único de Jinja2 para todo el proyecto."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

import jinja2
from src.infrastructure.settings.config import RAIZ_REPO

RAIZ_PLANTILLAS = RAIZ_REPO / "templates"


def crear_entorno(
    raiz_plantillas: Path = RAIZ_PLANTILLAS,
    *,
    trim_blocks: bool = True,
    lstrip_blocks: bool = True,
    globales: Mapping[str, Any] | None = None,
    politicas: Mapping[str, Any] | None = None,
) -> jinja2.Environment:
    """Crea el entorno Jinja2 único del proyecto."""
    entorno = jinja2.Environment(
        loader=jinja2.FileSystemLoader(str(raiz_plantillas)),
        autoescape=jinja2.select_autoescape(["html", "html.j2"]),
        undefined=jinja2.StrictUndefined,
        trim_blocks=trim_blocks,
        lstrip_blocks=lstrip_blocks,
        keep_trailing_newline=True,
    )
    if politicas:
        for clave, valor in politicas.items():
            entorno.policies[clave] = valor
    if globales:
        for clave, valor in globales.items():
            entorno.globals[clave] = valor
    return entorno


def renderizar(
    plantilla: str,
    contexto: Mapping[str, Any] | None = None,
    *,
    raiz_plantillas: Path = RAIZ_PLANTILLAS,
    trim_blocks: bool = True,
    lstrip_blocks: bool = True,
    globales: Mapping[str, Any] | None = None,
    politicas: Mapping[str, Any] | None = None,
) -> str:
    """Renderiza una plantilla relativa a `raiz_plantillas` con StrictUndefined."""
    entorno = crear_entorno(
        raiz_plantillas,
        trim_blocks=trim_blocks,
        lstrip_blocks=lstrip_blocks,
        globales=globales,
        politicas=politicas,
    )
    return entorno.get_template(plantilla).render(**(contexto or {}))
