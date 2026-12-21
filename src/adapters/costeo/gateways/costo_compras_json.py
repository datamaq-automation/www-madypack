# SPDX-License-Identifier: AGPL-3.0-or-later
# src/adapters/costeo/gateways/costo_compras_json.py
"""Lee el formato v1 de costo de compras (JSON ya cargado) a CostoCompras. Sin red ni escritura.

Si la fuente no declara `simulado: false`, el costo se trata como simulado (seguro por defecto).
Importes como texto decimal; lo que falte queda None.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any

from src.domain.costeo.value_objects import CostoCompras, CostoInsumo


class FormatoCostoComprasInvalido(ValueError):
    """El documento no tiene la forma v1 esperada."""


def leer_costo_compras(documento: Mapping[str, Any]) -> CostoCompras:
    if documento.get("version") != 1 or not isinstance(documento.get("productos"), list):
        raise FormatoCostoComprasInvalido("se espera el formato v1 con productos")
    insumos = tuple(i for i in (_insumo(p) for p in documento["productos"]) if i is not None)
    excepciones = tuple(
        (str(e.get("comprobante", "")), str(e.get("motivo", "")))
        for e in documento.get("excepciones") or []
        if isinstance(e, Mapping)
    )
    moneda = documento.get("moneda")
    return CostoCompras(
        simulado=documento.get("simulado") is not False,
        moneda=moneda if isinstance(moneda, str) else None,
        insumos=insumos,
        excepciones=excepciones,
    )


def _insumo(crudo: Any) -> CostoInsumo | None:
    if not isinstance(crudo, Mapping) or not isinstance(crudo.get("codigo"), str):
        return None
    comprobantes = crudo.get("comprobantes")
    return CostoInsumo(
        codigo=crudo["codigo"],
        ultimo_costo_unitario=_decimal(crudo.get("ultimo_costo_unitario")),
        fecha_ultimo=_fecha(crudo.get("fecha_ultimo")),
        costo_promedio_ponderado=_decimal(crudo.get("costo_promedio_ponderado")),
        cantidad_total=_decimal(crudo.get("cantidad_total")),
        comprobantes=comprobantes if isinstance(comprobantes, int) else None,
        fuente=str(crudo.get("fuente", "")),
    )


def _decimal(valor: Any) -> Decimal | None:
    if valor is None:
        return None
    try:
        return Decimal(str(valor))
    except (InvalidOperation, ValueError):
        return None


def _fecha(valor: Any) -> date | None:
    try:
        return date.fromisoformat(str(valor)) if valor is not None else None
    except ValueError:
        return None
