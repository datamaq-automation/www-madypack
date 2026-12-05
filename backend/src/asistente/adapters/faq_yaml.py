"""Carga las preguntas frecuentes del asistente desde YAML (SPEC 20, T8)."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Final

import yaml

from domain.asistente.faq import UMBRAL_POR_DEFECTO, IndiceFaq, PreguntaFrecuente

CONTENIDO: Final = Path(__file__).resolve().parents[1] / "contenido"
RUTA_POR_DEFECTO: Final = CONTENIDO / "preguntas_frecuentes.yaml"


def cargar_faq(ruta: Path = RUTA_POR_DEFECTO) -> IndiceFaq:
    """Un archivo mal formado falla al arrancar, no en medio de una conversación."""
    datos: dict[str, Any] = yaml.safe_load(ruta.read_text(encoding="utf-8")) or {}
    preguntas = [
        PreguntaFrecuente(str(p["id"]), tuple(str(f) for f in p["formas"]))
        for p in datos.get("preguntas") or []
    ]
    return IndiceFaq(preguntas, float(datos.get("umbral", UMBRAL_POR_DEFECTO)))
