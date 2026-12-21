# SPDX-License-Identifier: AGPL-3.0-or-later
# src/domain/precios/events.py
"""Formato de intercambio de la lista de precios (versión 1) para xubio-api. Sin costos ni márgenes.

Contrato: docs/FORMATO-INTERCAMBIO-LISTA.md de xubio-api. Reglas:
- Solo las claves del contrato. Ningún costo, margen ni cantidad de referencia puede entrar.
- Precios: texto con dos decimales, mayores que cero, netos (sin IVA). No positivo es error.
- Un producto pendiente (precio None) NO aparece: se informa aparte, nunca como cero.
- Códigos: SKU propio, CARGO-nnn y DESC-<MODELO> (v2). Un código desconocido es error.
- hash: sha256 de los ítems {codigo, precio} ordenados por código, JSON compacto con claves
  ordenadas, UTF-8 sin escapar, prefijo «sha256:».
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from src.domain.precios.exceptions import ListaInvalida

FORMATO = "lista-precio-intercambio"
VERSION_ACTUAL = 2  # desde la transición (29/11/2026): v2 con SKU; v1 queda solo como historial
VERSIONES_VALIDAS = (2,)  # solo v2: Xubio ya no acepta v1 (BOLSA-NNN retirado)
# v2: SKU propio <modelo 6 dígitos><M|B><080|100><sufijo de 3 letras>, CARGO-001, o DESC-<MODELO>.
PATRON_SKU_V2 = re.compile(r"^(\d{6})([MB])(080|100)([A-Z]{3})$")
PATRON_DESCARTABLE_V2 = re.compile(r"^DESC-[A-Z0-9-]+$")  # mismo regex que la réplica
PATRON_CARGO_V2 = re.compile(r"^CARGO-\d{3}$")  # mismo regex que la réplica
CARGO = "CARGO-001"


def codigo_valido(codigo: str, version: int) -> bool:
    """Si un código puede ir en la lista de esa versión del formato."""
    if PATRON_CARGO_V2.match(codigo):
        return True
    return bool(PATRON_SKU_V2.match(codigo) or PATRON_DESCARTABLE_V2.match(codigo))


CENTAVO = Decimal("0.01")


@dataclass(frozen=True, slots=True)
class DatosDeLista:
    lista_precio_id: int
    nombre: str
    vigencia_desde: date
    vigencia_hasta: date | None
    iva: Decimal | None  # alícuota en número, p. ej. 21; None = pendiente (no se exporta)


@dataclass(frozen=True, slots=True)
class ListaDeIntercambio:
    documento: dict[str, Any]
    pendientes: tuple[str, ...]  # códigos sin precio: no están en la lista

    @property
    def completa(self) -> bool:
        return not self.pendientes


def _precio_texto(precio: Decimal) -> str:
    return str(precio.quantize(CENTAVO, rounding=ROUND_HALF_UP))


def _alicuota_numero(iva: Decimal) -> int | float:
    """El formato pide la alícuota como número JSON (21, no "21"): entera si no tiene decimales."""
    return int(iva) if iva == iva.to_integral_value() else float(iva)


def hash_de_precios(items: list[dict[str, str]]) -> str:
    ordenados = sorted(items, key=lambda i: i["codigo"])
    serializado = json.dumps(ordenados, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return "sha256:" + hashlib.sha256(serializado.encode("utf-8")).hexdigest()


def construir_lista_intercambio(
    *,
    lista: DatosDeLista,
    precios: Mapping[str, Decimal | None],
    version_politica: str,
    version_capacidad: str,
    generador: str,
    version_generador: str,
    fecha: date,
    simulado: bool = False,
    version: int = VERSION_ACTUAL,
) -> ListaDeIntercambio:
    if version not in VERSIONES_VALIDAS:
        raise ListaInvalida(f"versión de formato no soportada: {version}")
    if lista.iva is None:
        raise ListaInvalida("la alícuota de IVA no está definida")
    if not lista.nombre.strip():
        raise ListaInvalida("la lista necesita un nombre")
    items: list[dict[str, str]] = []
    pendientes: list[str] = []
    for codigo in sorted(precios):
        if not codigo_valido(codigo, version):
            raise ListaInvalida(f"código fuera del catálogo: {codigo}")
        precio = precios[codigo]
        if precio is None:
            pendientes.append(codigo)
            continue
        if precio <= 0:
            raise ListaInvalida(f"precio no positivo para {codigo}")
        items.append({"codigo": codigo, "precio": _precio_texto(precio)})
    documento: dict[str, Any] = {
        "formato": FORMATO,
        "version_formato": version,
        "simulado": simulado,
        "lista": {
            "lista_precio_id": lista.lista_precio_id,
            "nombre": lista.nombre,
            "vigencia_desde": lista.vigencia_desde.isoformat(),
            "vigencia_hasta": (
                None if lista.vigencia_hasta is None else lista.vigencia_hasta.isoformat()
            ),
            "moneda": "ARS",
            "iva": _alicuota_numero(lista.iva),
            "precios_incluyen_iva": False,
        },
        "politica": {"version_politica": version_politica, "version_capacidad": version_capacidad},
        "precios": items,
        "procedencia": {
            "generador": generador,
            "version_generador": version_generador,
            "fecha": fecha.isoformat(),
        },
        "hash": hash_de_precios(items),
    }
    return ListaDeIntercambio(documento=documento, pendientes=tuple(pendientes))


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
