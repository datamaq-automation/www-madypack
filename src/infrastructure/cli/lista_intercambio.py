# SPDX-License-Identifier: AGPL-3.0-or-later
# src/infrastructure/cli/lista_intercambio.py
"""Genera la lista de intercambio v2 (SKU) para xubio-api (raíz de composición).

Uso (los parámetros de costos y el resto, fuera del repo):
    python -m infrastructure.cli.lista_intercambio --version-capacidad VERSION --iva 21 \
        --lista-id 9101 --nombre "Lista 2026-12" --vigencia-desde 2026-12-01 \
        --fecha 2026-12-01 --salida /ruta/lista.json [--valores-mysql] [--valores-yaml RUTA]

Los costos y el margen vigentes en --vigencia-desde salen de la base de valores con vigencia
(--valores-mysql, con la configuración MADY_MYSQL_*) y, para lo que falte, de la sección
`valores_lista` del YAML de parámetros (--valores-yaml). Sin valores, el SKU queda pendiente: no
entra en la lista y nunca se pone en cero. --solo-completa falla mientras haya pendientes.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

from src.adapters.catalogo.gateways.yaml_catalogo import YamlCatalogoGateway
from src.adapters.costeo.gateways.config_mysql import desde_entorno
from src.application.precios.use_cases.lista_intercambio import generar_lista
from src.application.precios.use_cases.valores_de_lista import (
    leer_valores_de_lista,
    version_de_valores,
)
from src.domain.costeo.ports import ValoresRepository
from src.domain.precios.events import DatosDeLista
from src.domain.precios.exceptions import ListaInvalida
from src.infrastructure.composicion.costo_sku import precios_por_sku
from src.infrastructure.composicion.valores_lista import a_costos_y_margen, armar_fuente
from src.infrastructure.mysql.repositories.conexion import conectar
from src.infrastructure.mysql.repositories.repositorio_valores_sql import RepositorioDeValoresSQL
from src.infrastructure.settings.config import entorno_actual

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
    parser.add_argument("--valores-mysql", action="store_true")
    parser.add_argument("--valores-yaml", type=Path)
    args = parser.parse_args(argv)
    try:
        conexion = conectar(desde_entorno(dict(entorno_actual()))) if args.valores_mysql else None
    except ValueError as error:  # configuración incompleta: el mensaje nunca trae la clave
        print(f"lista_intercambio: {error}", file=sys.stderr)
        return 2
    try:
        return _generar(args, None if conexion is None else RepositorioDeValoresSQL(conexion))
    finally:
        if conexion is not None:
            conexion.close()


def _generar(args: argparse.Namespace, repositorio: ValoresRepository | None) -> int:
    try:
        catalogo = YamlCatalogoGateway().cargar()
        fuente = armar_fuente(repositorio, args.valores_yaml)
        valores = leer_valores_de_lista(fuente, args.vigencia_desde, catalogo)
        costos, margen = a_costos_y_margen(valores)
    except ValueError as error:  # los mensajes nombran la clave o el parámetro, nunca el valor
        print(f"lista_intercambio: {error}", file=sys.stderr)
        return 1
    precios: dict[str, Decimal | None] = precios_por_sku(
        costos, parametros=margen, catalogo=catalogo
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
            version_politica=version_de_valores(valores, args.vigencia_desde),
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
