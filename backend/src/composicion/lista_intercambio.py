"""Genera la lista de intercambio para xubio-api desde el YAML de costos (raíz de composición).

Uso (fuera del repo, con el YAML de parámetros):
    PARAMETROS_COSTOS_RUTA=/ruta/parametros.yaml python -m composicion.lista_intercambio \
        --version-capacidad VERSION --iva 21 --vigencia-desde 2026-12-01 --nombre "Lista 2026-12" \
        --fecha 2026-12-01 --salida /ruta/lista.json [--solo-completa] [--simulado]

Sin --solo-completa, escribe la lista parcial: los productos sin precio quedan fuera y se informan.
La versión de la capacidad es obligatoria: sin ella, la lista no se puede versionar.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

from catalogo.valores import Combinacion
from cotizaciones.adapters.precios.correspondencia import cargar_correspondencia
from presupuestador.composicion import precios_desde_archivo
from presupuestador.precios.aplicacion.lista_intercambio import generar_lista, precios_por_codigo
from presupuestador.precios.dominio.intercambio import DatosDeLista, ListaInvalida

CARGO = "CARGO-001"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Lista de intercambio para xubio-api.")
    parser.add_argument("--parametros", type=Path, required=True)
    parser.add_argument("--version-capacidad", required=True)
    parser.add_argument("--iva", type=Decimal, required=True)
    parser.add_argument("--nombre", required=True)
    parser.add_argument("--vigencia-desde", type=date.fromisoformat, required=True)
    parser.add_argument("--fecha", type=date.fromisoformat, required=True)
    parser.add_argument("--salida", type=Path, required=True)
    parser.add_argument("--solo-completa", action="store_true")
    parser.add_argument("--simulado", action="store_true")
    args = parser.parse_args(argv)

    try:
        precios = precios_desde_archivo(args.parametros)
        corr = cargar_correspondencia()
        if corr.lista_precio_id is None:
            raise ListaInvalida("la correspondencia no tiene lista_precio_id")
        por_combinacion: dict[Combinacion, Decimal | None] = precios.lista_de_precios()
        por_codigo = precios_por_codigo(por_combinacion, corr.codigo)
        por_codigo[CARGO] = None  # cargo por pedido: pendiente hasta que el dueño lo fije
        resultado = generar_lista(
            lista=DatosDeLista(
                lista_precio_id=corr.lista_precio_id,
                nombre=args.nombre,
                vigencia_desde=args.vigencia_desde,
                vigencia_hasta=None,
                iva=args.iva,
            ),
            precios=por_codigo,
            version_politica=getattr(precios, "version", ""),
            version_capacidad=args.version_capacidad,
            generador_version="composicion.lista_intercambio",
            fecha=args.fecha,
            solo_completa=args.solo_completa,
            simulado=args.simulado,
        )
    except (ListaInvalida, ValueError) as error:
        print(f"lista_intercambio: {error}", file=sys.stderr)
        return 1
    args.salida.write_text(
        json.dumps(resultado.documento, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"lista escrita: {args.salida} (completa: {resultado.completa})")
    if resultado.pendientes:
        print("pendientes (fuera de la lista): " + ", ".join(resultado.pendientes))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
