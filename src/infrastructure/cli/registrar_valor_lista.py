# SPDX-License-Identifier: AGPL-3.0-or-later
# src/infrastructure/cli/registrar_valor_lista.py
"""Registra un valor de la lista v2 (#289) en la base de valores con vigencia, con auditoría.

Uso (en seco por defecto; el valor se lee de la entrada estándar, nunca de la línea de comandos):
    printf '%s' VALOR | python -m infrastructure.cli.registrar_valor_lista \
        --clave lista/manijas --desde 2026-12-01 --por "nombre" [--aplicar]

Solo acepta las claves que lee la lista (docs/guias/primera-lista-de-precios.md).
Valida el número, el margen de 0 a 0,30 y que el piso no supere al techo. Un valor nuevo cierra
el anterior y nunca se borra (quién y cuándo quedan registrados). La base se indica con
MADY_MYSQL_*. Ni la salida ni los errores muestran el valor: solo la clave.
"""

from __future__ import annotations

import argparse
import sys
from datetime import date, datetime
from typing import TextIO

from src.adapters.catalogo.gateways.yaml_catalogo import YamlCatalogoGateway
from src.adapters.costeo.gateways.config_mysql import desde_entorno
from src.application.costeo.dtos.valor_lista import ValidarCambioValorRequest
from src.application.costeo.use_cases.validar_cambio_valor import ValidarCambioValorUseCase
from src.application.precios.use_cases.valores_de_lista import (
    CLAVE_MARGEN_PISO,
    CLAVE_MARGEN_TECHO,
    ValorDeListaInvalido,
    claves_de_lista,
    validar_contenido,
)
from src.domain.compartido.value_objects import Catalogo
from src.domain.costeo.ports import ValoresRepository
from src.infrastructure.mysql.repositories.conexion import conectar
from src.infrastructure.mysql.repositories.repositorio_valores_sql import RepositorioDeValoresSQL
from src.infrastructure.settings.config import entorno_actual


def _validar_piso_y_techo(
    repositorio: ValoresRepository, clave: str, contenido: str, desde: date
) -> None:
    if clave not in (CLAVE_MARGEN_PISO, CLAVE_MARGEN_TECHO):
        return
    otra = CLAVE_MARGEN_TECHO if clave == CLAVE_MARGEN_PISO else CLAVE_MARGEN_PISO
    vigente = repositorio.vigente(otra, desde)
    if vigente is None:
        return
    nuevo, actual = validar_contenido(clave, contenido), validar_contenido(otra, vigente.contenido)
    piso, techo = (nuevo, actual) if clave == CLAVE_MARGEN_PISO else (actual, nuevo)
    if piso > techo:
        raise ValorDeListaInvalido(f"'{clave}' dejaría el piso del margen por encima del techo")


def revisar(
    repositorio: ValoresRepository, clave: str, contenido: str, desde: date, catalogo: Catalogo
) -> str:
    """Valida el cambio sin escribir. Devuelve qué haría, sin el valor."""
    if clave not in claves_de_lista(catalogo):
        raise ValorDeListaInvalido(f"'{clave}' no es una clave de la lista v2")
    validar_contenido(clave, contenido)
    historial = repositorio.historial(clave)
    ultimo = historial[-1] if historial else None
    ValidarCambioValorUseCase().execute(ValidarCambioValorRequest(ultimo=ultimo, desde=desde))
    _validar_piso_y_techo(repositorio, clave, contenido, desde)
    if ultimo is None:
        return f"'{clave}': primer valor, rige desde {desde.isoformat()}"
    return (
        f"'{clave}': rige desde {desde.isoformat()} y cierra el que regía desde "
        f"{ultimo.desde.isoformat()}"
    )


def registrar(
    repositorio: ValoresRepository,
    *,
    clave: str,
    contenido: str,
    desde: date,
    por: str,
    aplicar: bool,
    ahora: datetime,
    catalogo: Catalogo,
) -> str:
    plan = revisar(repositorio, clave, contenido, desde, catalogo)
    if not aplicar:
        return f"en seco (no se escribió nada; usá --aplicar): {plan}"
    repositorio.registrar(clave, contenido.strip(), desde, por, ahora)
    return f"registrado por {por}: {plan}"


def main(
    argv: list[str] | None = None,
    repositorio: ValoresRepository | None = None,
    entrada: TextIO | None = None,
) -> int:
    parser = argparse.ArgumentParser(description="Registra un valor de la lista v2 con vigencia.")
    parser.add_argument("--clave", required=True)
    parser.add_argument("--desde", type=date.fromisoformat, required=True)
    parser.add_argument("--por", required=True, help="quién registra el valor (auditoría)")
    parser.add_argument("--aplicar", action="store_true", help="sin esto, solo muestra el plan")
    args = parser.parse_args(argv)
    if not args.por.strip():
        print("registrar_valor_lista: --por no puede estar vacío", file=sys.stderr)
        return 2
    contenido = (entrada or sys.stdin).readline().strip()
    conexion = None
    if repositorio is None:
        try:
            conexion = conectar(desde_entorno(dict(entorno_actual())))
        except ValueError as error:  # configuración incompleta: el mensaje nunca trae la clave
            print(f"registrar_valor_lista: {error}", file=sys.stderr)
            return 2
        repositorio = RepositorioDeValoresSQL(conexion)
    try:
        print(
            registrar(
                repositorio,
                clave=args.clave,
                contenido=contenido,
                desde=args.desde,
                por=args.por.strip(),
                aplicar=args.aplicar,
                ahora=datetime.now().replace(microsecond=0),
                catalogo=YamlCatalogoGateway().cargar(),
            )
        )
    except ValueError as error:  # los mensajes nombran la clave, nunca el valor
        print(f"registrar_valor_lista: {error}", file=sys.stderr)
        return 1
    finally:
        if conexion is not None:
            conexion.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
