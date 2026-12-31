# SPDX-License-Identifier: AGPL-3.0-or-later
# src/infrastructure/cli/retencion.py
"""Borrado por retención de las cotizaciones (SPEC 14: 12 meses, RETENCION_COTIZACIONES_MESES).

Uso: python -m infrastructure.cli.retencion [--simular] [--db RUTA] [--exportes CARPETA]
     [--respaldos CARPETA] [--ahora ISO]

Qué hace:
- Cotizaciones: al vencer `retencion_hasta`, la fila se BORRA (secure_delete y -wal truncado).
- Hash de IP: al vencer `ip_hash_hasta` (90 días), la columna se vacía.
- Intentos de límite por IP de más de 90 días: se borran.
- Asistente (SPEC 20): conversaciones y mensajes no entendidos con la retención vencida.
- Exportes diarios: se borra el AAAA-MM-DD.json de los días anteriores al día del corte.
- Respaldos de la base: se borran los tomados antes del corte. Un respaldo tomado después del
  corte puede contener datos ya vencidos hasta que él mismo venza.

Es un comando explícito: no corre al importar el módulo ni al arrancar la app. Con --simular solo
cuenta lo que haría y no toca nada. La salida son conteos y fechas, nunca datos personales.
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from src.application.cotizaciones.dtos.retencion import CalcularVencimientosRequest
from src.application.cotizaciones.use_cases.calcular_vencimientos import CalcularVencimientosUseCase
from src.infrastructure.cli import purga
from src.infrastructure.cli.exportar_cotizaciones import DIRECTORIO_SALIDA_POR_DEFECTO
from src.infrastructure.cli.reloj import RelojSistema
from src.infrastructure.cli.respaldar_base import DESTINO_POR_DEFECTO
from src.infrastructure.settings.config import cargar_ajustes
from src.infrastructure.sqlite.repositories.csp import ConteosCspSQLite


@dataclass(frozen=True, slots=True)
class Resumen:
    ahora: datetime
    corte_respaldos: datetime
    base: purga.ConteosBase
    exportes: int
    respaldos: int
    simulado: bool


def restar_meses(momento: datetime, meses: int) -> datetime:
    """`momento` menos `meses` calendario (en UTC). Si el día no existe, cae al último del mes."""
    return (
        CalcularVencimientosUseCase()
        .execute(CalcularVencimientosRequest(momento=momento, meses_desplazamiento=-meses))
        .fecha_desplazada
    )


def _utc(momento: datetime) -> datetime:
    return momento.replace(tzinfo=UTC) if momento.tzinfo is None else momento.astimezone(UTC)


def borrar_respaldos(carpeta: Path, corte: datetime, simular: bool) -> int:
    """Respaldos madypack-AAAAMMDD-HHMMSS[-n].db tomados antes del corte (hora UTC)."""
    if not carpeta.is_dir():
        return 0
    contador = 0
    for ruta in sorted(carpeta.glob("madypack-*.db")):
        marca = ruta.name.removeprefix("madypack-")[:15]
        try:
            tomado = datetime.strptime(marca, "%Y%m%d-%H%M%S").replace(tzinfo=UTC)
        except ValueError:
            continue
        if tomado < corte:
            contador += 1
            if not simular:
                ruta.unlink()
    return contador


def aplicar_retencion(
    ruta_db: Path,
    carpeta_exportes: Path,
    carpeta_respaldos: Path,
    plazo_meses: int,
    ahora: datetime,
    simular: bool,
) -> Resumen:
    ahora = _utc(ahora)
    corte = restar_meses(ahora, plazo_meses)
    return Resumen(
        ahora=ahora,
        corte_respaldos=corte,
        base=purga.purgar_base(ruta_db, ahora, plazo_meses, simular),
        exportes=0,  # sin plazo de borrado (decisión del dueño, 07/12): solo conteos, no se poda
        respaldos=borrar_respaldos(carpeta_respaldos, corte, simular),
        simulado=simular,
    )


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Purga lo que venció el plazo de retención.")
    parser.add_argument("--simular", action="store_true", help="cuenta sin tocar nada")
    parser.add_argument(
        "--db", type=Path, default=None, help="base SQLite (default: la configurada)"
    )
    parser.add_argument("--exportes", type=Path, default=DIRECTORIO_SALIDA_POR_DEFECTO)
    parser.add_argument("--respaldos", type=Path, default=DESTINO_POR_DEFECTO)
    parser.add_argument(
        "--ahora", type=datetime.fromisoformat, default=None, help="ISO, para pruebas"
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    ajustes = cargar_ajustes()
    ruta_db = args.db if args.db is not None else ajustes.ruta_base_datos
    if not ruta_db.is_file():
        print(f"no existe la base: {ruta_db}")
        return 1
    ahora = args.ahora if args.ahora is not None else RelojSistema().ahora()
    resumen = aplicar_retencion(
        ruta_db,
        args.exportes,
        args.respaldos,
        ajustes.retencion_cotizaciones_meses,
        ahora,
        args.simular,
    )
    if not args.simular and ajustes.ruta_csp_informes.is_file():
        conteos = ConteosCspSQLite(ajustes.ruta_csp_informes)
        print(f"conteos de CSP borrados: {conteos.purgar(ahora.date())}")
    verbo = "se borrarían" if resumen.simulado else "borradas"
    b = resumen.base
    print(f"momento (UTC): {resumen.ahora.isoformat()}")
    print(f"corte de respaldos (UTC): {resumen.corte_respaldos.isoformat()}")
    print(f"cotizaciones {verbo}: {b.borradas}")
    print(f"hashes de IP vaciados ({verbo}): {b.ips_vaciadas}")
    print(f"intentos de IP borrados ({verbo}): {b.intentos_borrados}")
    print(f"filas con fecha ilegible, sin tocar: {b.sin_fecha}")
    print(f"filas del asistente {verbo}: {b.asistente_borradas}")
    print(f"filas del estado de Chatwoot {verbo}: {b.chatwoot_borradas}")
    print("exportes: sin plazo de borrado, se conservan (solo conteos)")
    print(f"respaldos {verbo}: {resumen.respaldos}")
    if resumen.simulado:
        print("simulación: no se borró nada")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
