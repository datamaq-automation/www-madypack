"""Formato de intercambio de la lista de precios (versión 1) para xubio-api. Sin costos ni márgenes.

Contrato: docs/FORMATO-INTERCAMBIO-LISTA.md de xubio-api. Reglas:
- Solo las claves del contrato. Ningún costo, margen ni cantidad de referencia puede entrar.
- Precios: texto con dos decimales, mayores que cero, netos (sin IVA). No positivo es error.
- Un producto pendiente (precio None) NO aparece: se informa aparte, nunca como cero.
- Códigos: BOLSA-001 a BOLSA-088 y CARGO-001. Un código desconocido es error.
- hash: sha256 de los ítems {codigo, precio} ordenados por código, JSON compacto con claves
  ordenadas, UTF-8 sin escapar, prefijo «sha256:».
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

FORMATO = "lista-precio-intercambio"
VERSION_FORMATO = 1
CODIGOS_VALIDOS = frozenset([f"BOLSA-{n:03d}" for n in range(1, 89)] + ["CARGO-001"])
CENTAVO = Decimal("0.01")


class ListaInvalida(ValueError):
    """La lista no se puede exportar: falta un dato obligatorio o un precio o código no sirve."""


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
) -> ListaDeIntercambio:
    if lista.iva is None:
        raise ListaInvalida("la alícuota de IVA no está definida")
    if not lista.nombre.strip():
        raise ListaInvalida("la lista necesita un nombre")
    items: list[dict[str, str]] = []
    pendientes: list[str] = []
    for codigo in sorted(precios):
        if codigo not in CODIGOS_VALIDOS:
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
        "version_formato": VERSION_FORMATO,
        "simulado": simulado,
        "lista": {
            "lista_precio_id": lista.lista_precio_id,
            "nombre": lista.nombre,
            "vigencia_desde": lista.vigencia_desde.isoformat(),
            "vigencia_hasta": (
                None if lista.vigencia_hasta is None else lista.vigencia_hasta.isoformat()
            ),
            "moneda": "ARS",
            "iva": lista.iva,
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
