# SPDX-License-Identifier: AGPL-3.0-or-later
# src/application/cotizaciones/dtos/indexacion.py
"""DTOs para generación de archivos de indexación pública."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class GenerarIndexacionRequest:
    indexable: bool
    rutas: tuple[str, ...] = ()
    fechas_por_archivo: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class GenerarIndexacionResponse:
    robots_txt: str
    sitemap_xml: str | None = None
    llms_txt: str | None = None
