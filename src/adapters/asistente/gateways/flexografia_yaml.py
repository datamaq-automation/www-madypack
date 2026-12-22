# SPDX-License-Identifier: AGPL-3.0-or-later
# src/adapters/asistente/gateways/flexografia_yaml.py
"""Carga y valida los parámetros flexográficos desde `data/asistente/flexografia.yaml`."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Final

import yaml
from src.domain.asistente.value_objects import ConfigFlexografia, TintaFlexo

RUTA_FLEXOGRAFIA: Final = (
    Path(__file__).resolve().parents[4] / "data" / "asistente" / "flexografia.yaml"
)


def _rgb(valor: Any, contexto: str) -> tuple[int, int, int]:
    if not isinstance(valor, list) or len(valor) != 3:
        raise ValueError(f"RGB inválido en {contexto}")
    canales = tuple(int(c) for c in valor)
    if any(c < 0 or c > 255 for c in canales):
        raise ValueError(f"Canal RGB fuera de 0..255 en {contexto}")
    return canales[0], canales[1], canales[2]


def _cargar_lpi(datos: dict[str, Any]) -> tuple[tuple[int, ...], int]:
    lpi_presets = tuple(int(v) for v in datos.get("lpi_presets") or ())
    if not lpi_presets or any(v <= 0 for v in lpi_presets):
        raise ValueError("lpi_presets debe tener enteros positivos")
    lpi_defecto = int(datos.get("lpi_defecto", lpi_presets[0]))
    if lpi_defecto not in lpi_presets:
        raise ValueError("lpi_defecto debe pertenecer a lpi_presets")
    return lpi_presets, lpi_defecto


def _cargar_angulos(datos: dict[str, Any]) -> dict[int, tuple[float, ...]]:
    angulos_raw: dict[Any, Any] = datos.get("angulos_por_colores") or {}
    angulos = {int(k): tuple(float(a) for a in v) for k, v in angulos_raw.items()}
    if 1 not in angulos or len(angulos[1]) != 1 or 2 not in angulos or len(angulos[2]) != 2:
        raise ValueError("angulos_por_colores debe definir 1 y 2 colores")
    return angulos


def _cargar_tintas(datos: dict[str, Any]) -> tuple[TintaFlexo, ...]:
    tintas = tuple(
        TintaFlexo(
            id=str(t["id"]),
            nombre=str(t["nombre"]),
            rgb=_rgb(t["rgb"], f"tinta {t['id']}"),
        )
        for t in datos.get("tintas") or ()
    )
    if len(tintas) < 2:
        raise ValueError("Se requieren al menos 2 tintas en flexografia.yaml")
    return tintas


def _cargar_sustratos(datos: dict[str, Any]) -> dict[str, tuple[int, int, int]]:
    sustratos_raw: dict[Any, Any] = datos.get("sustratos") or {}
    sustratos = {str(k): _rgb(v, f"sustrato {k}") for k, v in sustratos_raw.items()}
    if not sustratos:
        raise ValueError("Se requiere al menos un sustrato")
    return sustratos


def cargar_flexografia(ruta: Path = RUTA_FLEXOGRAFIA) -> ConfigFlexografia:
    """Carga los presets de LPI, ángulos, tintas y sustratos."""
    datos: dict[str, Any] = yaml.safe_load(ruta.read_text(encoding="utf-8")) or {}
    lpi_presets, lpi_defecto = _cargar_lpi(datos)
    return ConfigFlexografia(
        lpi_presets=lpi_presets,
        lpi_defecto=lpi_defecto,
        angulos_por_colores=_cargar_angulos(datos),
        tintas=_cargar_tintas(datos),
        sustratos=_cargar_sustratos(datos),
    )
