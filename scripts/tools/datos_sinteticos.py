# SPDX-License-Identifier: AGPL-3.0-or-later
"""Generador de cotizaciones SINTÉTICAS para ensayar el release en staging (sin datos reales).

Todo es ficticio: correos en @ejemplo.test (dominio reservado), nombres «Persona Ficticia NNNN»,
teléfonos
+54 11 0000-NNNN (prefijo 0000, no asignable), IPs de documentación (198.51.100.0/24 y
203.0.113.0/24).
Los precios de la fuente son de prueba y su versión dice «sintetica».

Comandos (los corre DevOps en staging, con la base de staging propia):

    PYTHONPATH=src python -m tools.datos_sinteticos generar --ruta /ruta/base.db --n 300 \\
        --meses 18 --semilla 1 --esquema-previo
    PYTHONPATH=src python -m tools.datos_sinteticos verificar --ruta /ruta/base.db
--con-version 5

`generar` crea la base con el esquema actual, carga N cotizaciones con fechas repartidas en
`--meses` hacia
atrás (las de más de 12 meses ya están vencidas para la retención) y, con `--esquema-previo`, quita
la columna
`version_precios`: queda el esquema anterior, con las filas viejas. `verificar` abre la base con el
código actual
(la migración agrega la columna con '' en las filas viejas) y, con `--con-version M`, carga M
cotizaciones nuevas
que sí guardan la versión.
"""

from __future__ import annotations

import argparse
import hashlib
import random
import sqlite3
import sys
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

from src.adapters.catalogo.gateways.yaml_catalogo import YamlCatalogoGateway
from src.adapters.cotizaciones.gateways.estrategia_formulario import EstrategiaFormularioGateway
from src.application.cotizaciones.use_cases.estimar_valor import EstimarValorConversionUseCase
from src.application.cotizaciones.use_cases.registrar_cotizacion import (
    Entrada,
    Politica,
    RegistrarCotizacionUseCase,
)
from src.domain.compartido.value_objects import Cantidad, Combinacion
from src.domain.cotizaciones.entities import CANAL_FORMULARIO
from src.domain.cotizaciones.value_objects import PLAZO_DATOS_MESES
from src.infrastructure.sqlite.repositories.sqlite import RepositorioSQLite

CATALOGO = YamlCatalogoGateway().cargar()
PRECIO_DE_PRUEBA = 100
VERSION_DE_PRUEBA = "sintetica;lista=de-prueba"


@dataclass
class RelojDeSerie:
    """Reloj que avanza por la serie: cada cotización cae en su propio momento."""

    momento: datetime

    def ahora(self) -> datetime:
        return self.momento


class FuenteDePruebaSintetica:
    """Precio fijo y versión de prueba: no es una lista real."""

    origen = "sintetica"
    version = VERSION_DE_PRUEBA

    def precio_unitario(self, combinacion: Combinacion, cantidad: Cantidad) -> Decimal | None:
        return Decimal(PRECIO_DE_PRUEBA)


def _politica() -> Politica:
    return Politica(
        limite_por_hora=100_000,
        tiempo_minimo_ms=3000,
        ventana_idempotencia_seg=600,
        mail_habilitado=False,
        mail_confirmacion=False,
        destino="destino@ejemplo.test",
        respuestas="respuestas@ejemplo.test",
        consentimiento_version="sintetico-v1",
    )


def _hash_ip(ip: str) -> str:
    # Hash de prueba, sin el secreto real: nunca se usa en producción.
    return hashlib.sha256(("sintetico|" + ip).encode()).hexdigest()


def _datos(rng: random.Random, i: int) -> dict[str, str]:
    lineas = rng.randint(1, 3)
    datos = {
        "nombre": f"Persona Ficticia {i:04d}",
        "empresa": f"Empresa Ficticia {i:04d} SA",
        "email": f"cliente{i:04d}@ejemplo.test",
        "celular": f"+54 11 0000-{i:04d}",
        "mensaje": "Dato sintético de prueba",
        "novedades": "No",
    }
    for k in range(lineas):
        datos[f"bolsas[{k}][cantidad]"] = str(rng.randrange(CATALOGO.cantidad_minima, 20001, 100))
        datos[f"bolsas[{k}][medida]"] = rng.choice(CATALOGO.medidas)
        datos[f"bolsas[{k}][manija]"] = rng.choice(CATALOGO.manijas)
        datos[f"bolsas[{k}][papel]"] = rng.choice(CATALOGO.papeles)
        datos[f"bolsas[{k}][logo]"] = rng.choice(CATALOGO.logos)
    return datos


def _ip(i: int) -> str:
    # IPs de documentación, una por cotización: el límite por IP no interviene.
    return f"198.51.{(i // 250) % 256}.{i % 250 + 1}" if i < 64_000 else f"203.0.113.{i % 250 + 1}"


def _caso(ruta: Path, reloj: RelojDeSerie, con_precio: bool) -> RegistrarCotizacionUseCase:
    estimador = (
        EstimarValorConversionUseCase(
            {CANAL_FORMULARIO: EstrategiaFormularioGateway()}, FuenteDePruebaSintetica()
        )
        if con_precio
        else None
    )
    return RegistrarCotizacionUseCase(
        RepositorioSQLite(ruta),
        None,
        reloj,
        _hash_ip,
        _politica(),
        catalogo=CATALOGO,
        estimador=estimador,
    )


def generar(ruta: Path, n: int, meses: int, semilla: int, esquema_previo: bool) -> int:
    if ruta.exists():
        raise SystemExit("la base ya existe: usar una ruta nueva")
    if n <= 0 or meses <= 0:
        raise SystemExit("--n y --meses deben ser positivos")
    rng = random.Random(semilla)
    fin = datetime(2026, 11, 30, 12, tzinfo=UTC)
    inicio = fin - timedelta(days=30 * meses)
    cargadas = 0
    for i in range(n):
        momento = inicio + (fin - inicio) * (i / max(n - 1, 1))
        caso = _caso(ruta, RelojDeSerie(momento), con_precio=False)
        resultado = caso.execute(Entrada(datos=_datos(rng, i), ip=_ip(i), tiempo_relleno_ms=5000))
        if resultado.ok:
            cargadas += 1
    if esquema_previo:
        _quitar_version(ruta)
    print(f"cotizaciones sintéticas cargadas: {cargadas} de {n}; esquema previo: {esquema_previo}")
    return 0 if cargadas == n else 1


def _quitar_version(ruta: Path) -> None:
    with sqlite3.connect(ruta) as con:
        con.execute("ALTER TABLE cotizaciones DROP COLUMN version_precios")


def verificar(ruta: Path, con_version: int, semilla: int) -> int:
    if not ruta.exists():
        raise SystemExit("la base no existe")
    # Abrir el repositorio aplica la migración (version_precios con ''): va primero.
    RepositorioSQLite(ruta)
    with sqlite3.connect(ruta) as con:
        columnas = {fila[1] for fila in con.execute("PRAGMA table_info(cotizaciones)")}
        total = con.execute("SELECT COUNT(*) FROM cotizaciones").fetchone()[0]
    print(f"columna version_precios presente: {'version_precios' in columnas}; filas: {total}")
    if "version_precios" not in columnas:
        return 1
    rng = random.Random(semilla)
    base = total
    for j in range(con_version):
        i = base + j
        momento = datetime(2026, 11, 29, 12, tzinfo=UTC)
        caso = _caso(ruta, RelojDeSerie(momento), con_precio=True)
        caso.execute(Entrada(datos=_datos(rng, i), ip=_ip(i), tiempo_relleno_ms=5000))
    with sqlite3.connect(ruta) as con:
        viejas_sin_version = con.execute(
            "SELECT COUNT(*) FROM cotizaciones WHERE version_precios = ''"
        ).fetchone()[0]
        con_version_guardada = con.execute(
            "SELECT COUNT(*) FROM cotizaciones WHERE version_precios = ?", (VERSION_DE_PRUEBA,)
        ).fetchone()[0]
    print(
        f"sin versión (filas viejas): {viejas_sin_version}; "
        f"con versión de prueba: {con_version_guardada}"
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Cotizaciones sintéticas (sin datos reales).")
    sub = parser.add_subparsers(dest="orden", required=True)
    g = sub.add_parser("generar")
    g.add_argument("--ruta", type=Path, required=True)
    g.add_argument("--n", type=int, required=True)
    g.add_argument("--meses", type=int, default=PLAZO_DATOS_MESES + 6)
    g.add_argument("--semilla", type=int, default=1)
    g.add_argument("--esquema-previo", action="store_true")
    v = sub.add_parser("verificar")
    v.add_argument("--ruta", type=Path, required=True)
    v.add_argument("--con-version", type=int, default=0)
    v.add_argument("--semilla", type=int, default=2)
    args = parser.parse_args(argv)
    if args.orden == "generar":
        return generar(args.ruta, args.n, args.meses, args.semilla, args.esquema_previo)
    return verificar(args.ruta, args.con_version, args.semilla)


if __name__ == "__main__":
    sys.exit(main())
