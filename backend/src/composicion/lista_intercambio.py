"""Genera la lista de intercambio v2 (SKU) para xubio-api (raíz de composición).

Uso (los parámetros de costos y el resto, fuera del repo):
    python -m composicion.lista_intercambio --version-capacidad VERSION --iva 21 \
        --lista-id 9101 --nombre "Lista 2026-12" --vigencia-desde 2026-12-01 \
        --fecha 2026-12-01 --salida /ruta/lista.json

Hoy la lista sale con todos los SKU pendientes: el precio por SKU depende del gramaje y del modelo,
y ese mapeo está pendiente (docs/sku-y-gramaje.md). Un SKU pendiente no entra en la lista y nunca
se pone en cero. --solo-completa falla mientras haya pendientes.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

from composicion.costo_sku import CostosDeBolsa, precios_por_sku
from presupuestador.precios.aplicacion.lista_intercambio import generar_lista
from presupuestador.precios.dominio.intercambio import DatosDeLista, ListaInvalida

CARGO = "CARGO-001"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Lista de intercambio v2 (SKU) para xubio-api.")
    parser.add_argument("--version-capacidad", required=True)
    parser.add_argument("--iva", type=Decimal, required=True)
    parser.add_argument("--nombre", required=True)
    parser.add_argument("--vigencia-desde", type=date.fromisoformat, required=True)
    parser.add_argument("--fecha", type=date.fromisoformat, required=True)
    parser.add_argument("--lista-id", type=int, required=True)
    parser.add_argument("--salida", type=Path, required=True)
    parser.add_argument("--solo-completa", action="store_true")
    parser.add_argument("--simulado", action="store_true")
    args = parser.parse_args(argv)
    # Sin costos cargados, todos los SKU quedan pendientes (no se pone cero). Los costos y el margen
    # los cargará el dueño; hasta entonces la lista sale sin precios.
    precios: dict[str, Decimal | None] = precios_por_sku(
        CostosDeBolsa(base={}, manijas=None, impresion=None, descartables={}), parametros=None
    )
    precios[CARGO] = None
    try:
        resultado = generar_lista(
            lista=DatosDeLista(
                lista_precio_id=args.lista_id,
                nombre=args.nombre,
                vigencia_desde=args.vigencia_desde,
                vigencia_hasta=None,
                iva=args.iva,
            ),
            precios=precios,
            version_politica="pendiente",
            version_capacidad=args.version_capacidad,
            generador_version="composicion.lista_intercambio",
            fecha=args.fecha,
            solo_completa=args.solo_completa,
            simulado=args.simulado,
        )
    except ListaInvalida as error:
        print(f"lista_intercambio: {error}", file=sys.stderr)
        return 1
    args.salida.write_text(
        json.dumps(resultado.documento, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    pendientes = len(resultado.pendientes)
    print(
        f"lista escrita: {args.salida} (completa: {resultado.completa}, pendientes: {pendientes})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
