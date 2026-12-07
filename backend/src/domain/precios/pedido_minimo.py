# SPDX-License-Identifier: AGPL-3.0-or-later
"""Pedido mínimo por costo de oportunidad (duda técnica, 29/11/2026; ver docs/pedido-minimo.md).

Los pedidos chicos salen de stock ya fabricado: no hay tirada nueva y el arranque fijo de la máquina
no entra en el modelo. El mínimo responde a lo que cuesta atender un pedido chico frente a los
clientes grandes. Sin dato, no hay número: la función devuelve None y nunca inventa un valor.

Modelo (todo en ARS sin IVA):
    margen neto(q) = q x (margen_unitario - costo_unitario x tasa_mensual x meses_en_stock)
                     - costo_fijo_por_pedido
    pedido mínimo  = menor q tal que margen neto(q) >= costo_de_oportunidad_por_pedido

Como el margen unitario y el costo de stock son constantes por unidad, la solución es cerrada:
    q* = ceil((costo_fijo_por_pedido + costo_de_oportunidad_por_pedido) / denominador)
con denominador = margen_unitario - costo_unitario x tasa_mensual x meses_en_stock.
Si el denominador no es positivo, ningún pedido cubre el costo de oportunidad: devuelve None.
"""

from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass
from datetime import date
from decimal import Decimal


def pedido_minimo(
    *,
    margen_unitario: Decimal | None,
    costo_unitario: Decimal | None,
    tasa_mensual_de_capital: Decimal | None,
    meses_en_stock: Decimal | None,
    costo_fijo_por_pedido: Decimal | None,
    costo_de_oportunidad_por_pedido: Decimal | None,
) -> int | None:
    """Cantidad mínima de bolsas para que el pedido cubra su costo fijo y el costo de oportunidad.

    Devuelve None si falta cualquier dato (pendiente del dueño) o si ningún pedido llega a cubrirlo.
    """
    if (
        margen_unitario is None
        or costo_unitario is None
        or tasa_mensual_de_capital is None
        or meses_en_stock is None
        or costo_fijo_por_pedido is None
        or costo_de_oportunidad_por_pedido is None
    ):
        return None
    if costo_unitario < 0 or tasa_mensual_de_capital < 0 or meses_en_stock < 0:
        raise ValueError("costo, tasa y meses no pueden ser negativos")
    if costo_fijo_por_pedido < 0 or costo_de_oportunidad_por_pedido < 0:
        raise ValueError("los costos por pedido no pueden ser negativos")
    denominador = margen_unitario - costo_unitario * tasa_mensual_de_capital * meses_en_stock
    if denominador <= 0:
        return None
    exigido = costo_fijo_por_pedido + costo_de_oportunidad_por_pedido
    return max(1, math.ceil(exigido / denominador))


# --- Tarifa de dos partes (decisión del dueño, 29/11/2026): total(q) = F + v x q. ---
# F (cargo fijo por pedido) se arma con componentes medidos fuera del repo. v es el precio variable
# por bolsa. El sitio público no cambia: esto es cálculo interno hasta que el dueño decida qué ve.


@dataclass(frozen=True, slots=True)
class TarifaDosPartes:
    """F (cargo fijo por pedido, ARS sin IVA) y v (precio variable por bolsa, ARS sin IVA)."""

    cargo_fijo: Decimal
    precio_variable: Decimal

    def total(self, bolsas: int) -> Decimal:
        if bolsas <= 0:
            raise ValueError("la cantidad debe ser positiva")
        return self.cargo_fijo + self.precio_variable * bolsas

    def precio_efectivo(self, bolsas: int) -> Decimal:
        """Precio unitario que ve el cliente: F/q + v. Mostrarlo o no es decisión del dueño."""
        if bolsas <= 0:
            raise ValueError("la cantidad debe ser positiva")
        return self.cargo_fijo / bolsas + self.precio_variable


def cargo_fijo_por_pedido(
    *,
    horas_de_atencion: Decimal | None,
    valor_de_la_hora: Decimal | None,
    materiales_de_embalaje: Decimal | None,
    flete_no_cobrado: Decimal | None,
    costo_de_stock_por_pedido: Decimal | None,
) -> Decimal | None:
    """F = atención directa + stock inmovilizado, por pedido. Sin un componente, no hay F (None).

    Atención directa: gestión comercial, armado desde stock, facturación, remito y envío.
    Stock: costo financiero y espacio del stock que sale con el pedido (ver docs/pedido-minimo.md).
    """
    if (
        horas_de_atencion is None
        or valor_de_la_hora is None
        or materiales_de_embalaje is None
        or flete_no_cobrado is None
        or costo_de_stock_por_pedido is None
    ):
        return None
    if min(horas_de_atencion, valor_de_la_hora, materiales_de_embalaje) < 0:
        raise ValueError("horas, valores y materiales no pueden ser negativos")
    if min(flete_no_cobrado, costo_de_stock_por_pedido) < 0:
        raise ValueError("flete y costo de stock no pueden ser negativos")
    atencion = horas_de_atencion * valor_de_la_hora + materiales_de_embalaje + flete_no_cobrado
    return atencion + costo_de_stock_por_pedido


def techo_de_oportunidad(
    *,
    cargo_fijo: Decimal | None,
    margen_por_hora_cliente_grande: Decimal | None,
    horas_desplazadas: Decimal | None,
) -> bool | None:
    """Verificación, no componente: F no debe ser menor a lo que se pierde por atender el pedido.

    Devuelve True si F cubre la pérdida, False si no, None si falta algún dato.
    """
    if cargo_fijo is None or margen_por_hora_cliente_grande is None or horas_desplazadas is None:
        return None
    return cargo_fijo >= margen_por_hora_cliente_grande * horas_desplazadas


def version_tarifa(contenido_parametros: bytes, cargada: date) -> str:
    """Versión de la tarifa: huella del archivo de parámetros (fuera del repo), como la lista de
    precios. No lleva F ni v: con el archivo archivado se reconstruye qué tarifa rigió."""
    huella = hashlib.sha256(contenido_parametros).hexdigest()[:16]
    return f"tarifa-dos-partes;parametros={huella};cargada={cargada.isoformat()}"
