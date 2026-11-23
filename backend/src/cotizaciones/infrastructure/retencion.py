"""Purga por retención de las cotizaciones (decisión del dueño, 23/11/2026).

Uso: python -m cotizaciones.infrastructure.retencion [--simular] [--db RUTA] [--respaldos CARPETA]
     [--ahora ISO]

Qué hace, con el plazo de RETENCION_COTIZACIONES_MESES (24 por defecto):
- Datos personales (nombre, empresa, correo, celular, mensaje y pedido): al vencer
  `retencion_hasta`, la fila se ANONIMIZA. No se borra: la fila conserva fecha, estado, origen,
  atribución y valor, así que los conteos del export no cambian. La clave pasa a `purgada-<id>`.
- Hash de IP: al vencer `ip_hash_hasta` (90 días), la columna se vacía.
- Intentos de límite por IP de más de 90 días: se borran.
- Exportes diarios: NO se borran. Son agregados por día, sin datos personales, y su historial
  es parte de los conteos.
- Respaldos de la base: se borran los tomados antes del corte de 24 meses. Un respaldo tomado
  después del corte puede contener datos ya vencidos hasta que él mismo venza.

Es un comando explícito: no corre al importar el módulo ni al arrancar la app. Con --simular solo
cuenta lo que haría y no toca nada. La salida son conteos y fechas, nunca datos personales.
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from cotizaciones.domain.retencion import sumar_meses
from cotizaciones.infrastructure import purga
from cotizaciones.infrastructure.config import cargar_ajustes
from cotizaciones.infrastructure.reloj import RelojSistema
from cotizaciones.infrastructure.respaldar_base import DESTINO_POR_DEFECTO


@dataclass(frozen=True, slots=True)
class Resumen:
    ahora: datetime
    corte_respaldos: datetime
    base: purga.ConteosBase
    respaldos: int
    simulado: bool


def restar_meses(momento: datetime, meses: int) -> datetime:
    """`momento` menos `meses` calendario (en UTC). Si el día no existe, cae al último del mes."""
    return sumar_meses(momento, -meses)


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
        respaldos=borrar_respaldos(carpeta_respaldos, corte, simular),
        simulado=simular,
    )


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Purga lo que venció el plazo de retención.")
    parser.add_argument("--simular", action="store_true", help="cuenta sin tocar nada")
    parser.add_argument(
        "--db", type=Path, default=None, help="base SQLite (default: la configurada)"
    )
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
        ruta_db, args.respaldos, ajustes.retencion_cotizaciones_meses, ahora, args.simular
    )
    verbo = "se harían" if resumen.simulado else "hechas"
    b = resumen.base
    print(f"momento (UTC): {resumen.ahora.isoformat()}")
    print(f"corte de respaldos (UTC): {resumen.corte_respaldos.isoformat()}")
    print(f"cotizaciones anonimizadas ({verbo}): {b.anonimizadas}")
    print(f"hashes de IP vaciados ({verbo}): {b.ips_vaciadas}")
    print(f"intentos de IP borrados ({verbo}): {b.intentos_borrados}")
    print(f"filas con fecha ilegible, sin tocar: {b.sin_fecha}")
    print(f"respaldos borrados ({verbo}): {resumen.respaldos}")
    if resumen.simulado:
        print("simulación: no se cambió nada")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
