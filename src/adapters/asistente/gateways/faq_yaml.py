# SPDX-License-Identifier: AGPL-3.0-or-later
# src/adapters/asistente/gateways/faq_yaml.py
"""Carga el contenido del asistente desde YAML (SPEC 20, T8): preguntas frecuentes y textos."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Final

import yaml
from src.domain.asistente.services.dialogo import UMBRAL_POR_DEFECTO, IndiceFaq
from src.domain.asistente.value_objects import PreguntaFrecuente

CONTENIDO: Final = Path(__file__).resolve().parents[4] / "data" / "asistente"
RUTA_POR_DEFECTO: Final = CONTENIDO / "faq.yaml"
RUTA_TEXTOS: Final = CONTENIDO / "texts.yaml"
RUTA_INTENCIONES: Final = CONTENIDO / "intenciones.yaml"


def cargar_textos(ruta: Path = RUTA_TEXTOS) -> dict[str, str]:
    """Texto aprobado por clave. Vacío o ausente: el widget no muestra la burbuja."""
    datos: dict[str, Any] = yaml.safe_load(ruta.read_text(encoding="utf-8")) or {}
    return {str(clave): str(texto or "") for clave, texto in datos.items()}


def cargar_faq(ruta: Path = RUTA_POR_DEFECTO) -> IndiceFaq:
    """Un archivo mal formado falla al arrancar, no en medio de una conversación."""
    datos: dict[str, Any] = yaml.safe_load(ruta.read_text(encoding="utf-8")) or {}
    preguntas = [
        PreguntaFrecuente(str(p["id"]), tuple(str(f) for f in p["formas"]))
        for p in datos.get("preguntas") or []
    ]
    return IndiceFaq(preguntas, float(datos.get("umbral", UMBRAL_POR_DEFECTO)))


def cargar_intenciones(ruta: Path = RUTA_INTENCIONES) -> list[tuple[str, str]]:
    """Carga pares sintéticos `(texto, intencion)` para entrenar el clasificador."""
    datos: dict[str, Any] = yaml.safe_load(ruta.read_text(encoding="utf-8")) or {}
    bloque: dict[str, Any] = datos.get("intenciones") or {}
    return [
        (str(frase), str(intencion))
        for intencion, frases in bloque.items()
        for frase in (frases or ())
    ]
