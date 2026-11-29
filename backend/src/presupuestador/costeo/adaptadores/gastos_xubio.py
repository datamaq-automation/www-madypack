"""Adaptador de gastos desde la API oficial /API/1.1 (asiento contable manual). Anticorrupción.

Traduce AsientoContableManualBean a RenglonDeGasto. No adivina códigos: el de DEBE y el de HABER
llegan configurados (Xubio no lo confirmó), y un debeHaber con otro valor falla. El campo
«grupo» es una extensión del simulador: no se lee. El cliente HTTP queda pendiente.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date
from decimal import Decimal
from typing import Any

from presupuestador.costeo.dominio.costos_fijos.fuente_de_gastos import RenglonDeGasto
from presupuestador.costeo.dominio.costos_fijos.grupos import CentroDeCosto


class AsientoInvalido(ValueError):
    """El bean no cumple el contrato (faltan requeridos o hay un código sin configurar)."""


def traducir_asiento(
    bean: Mapping[str, Any],
    *,
    codigo_debe: int,
    codigo_haber: int,
    centros: Mapping[str, CentroDeCosto],
) -> list[RenglonDeGasto]:
    for requerido in ("externalId", "nombre", "descripcion", "fecha", "numeroDocumento"):
        if not isinstance(bean.get(requerido), str):
            raise AsientoInvalido(f"falta el campo requerido {requerido}")
    periodo = date.fromisoformat(bean["fecha"][:10])
    renglones: list[RenglonDeGasto] = []
    for item in bean.get("asientoContableManualItem") or []:
        debe_haber = item.get("debeHaber")
        if debe_haber == codigo_debe:
            signo = 1
        elif debe_haber == codigo_haber:
            signo = -1
        else:
            raise AsientoInvalido("debeHaber sin código configurado")
        cuenta = item.get("cuenta") or {}
        if not isinstance(cuenta.get("codigo"), str):
            raise AsientoInvalido("renglón sin cuenta.codigo")
        centro = None
        if item.get("centroCosto") is not None:
            codigo_centro = (item["centroCosto"] or {}).get("codigo")
            if not isinstance(codigo_centro, str) or codigo_centro not in centros:
                raise AsientoInvalido("centro de costo sin mapear")
            centro = centros[codigo_centro]
        importe = Decimal(str(item.get("importe", 0)))
        renglones.append(
            RenglonDeGasto(
                periodo=periodo,
                cuenta_codigo=cuenta["codigo"],
                centro=centro,
                importe=signo * importe,
            )
        )
    return renglones
