# SPDX-License-Identifier: AGPL-3.0-or-later
# src/infrastructure/cli/recordar_consultas.py
"""Recordatorio de consultas sin marcar (#556). Sin --confirmar solo cuenta.

    python -m src.infrastructure.cli.recordar_consultas [--confirmar]

Apagado mientras falte SEGUIMIENTO_SECRETO, ASISTENTE_URL_SITIO o RECORDATORIO_DESDE.
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from datetime import date

from src.application.cotizaciones.dtos.recordatorio import PlazoRecordatorioRequest
from src.application.cotizaciones.use_cases.recordar_consultas import RecordarConsultasUseCase
from src.domain.compartido.ports import RelojGateway
from src.domain.cotizaciones.ports import CorreoGateway
from src.infrastructure.cli.reloj import RelojSistema
from src.infrastructure.fastapi.app import construir_correo
from src.infrastructure.fastapi.routers.seguimiento import firma_de
from src.infrastructure.settings.config import Ajustes, cargar_ajustes
from src.infrastructure.sqlite.repositories.seguimiento import SeguimientoSQLite
from src.infrastructure.sqlite.repositories.sqlite import RepositorioSQLite


def ejecutar_recordatorios(
    ajustes: Ajustes,
    confirmar: bool,
    correo: CorreoGateway | None = None,
    reloj: RelojGateway | None = None,
) -> tuple[int, str]:
    """(código de salida, texto). 0 bien o apagado, 1 hubo fallos, 2 falta el correo."""
    firma = firma_de(ajustes)
    base = ajustes.asistente_url_sitio.rstrip("/")
    if firma is None or not base or not ajustes.recordatorio_desde:
        return 0, "Recordatorios apagados: no se hizo nada."
    emisor = correo or (construir_correo(ajustes) if confirmar else None)
    if confirmar and emisor is None:
        return 2, "MAIL_HABILITADO=false: no se envió nada."
    # Crea o actualiza la base antes de leerla, como el resto de los comandos.
    RepositorioSQLite(
        ajustes.ruta_base_datos, plazo_datos_meses=ajustes.retencion_cotizaciones_meses
    )
    plazo = PlazoRecordatorioRequest(
        desde=date.fromisoformat(ajustes.recordatorio_desde),
        dias_habiles=ajustes.recordatorio_dias_habiles,
        feriados=ajustes.feriados,
        tope=ajustes.recordatorio_tope,
    )
    resumen = RecordarConsultasUseCase(
        SeguimientoSQLite(ajustes.ruta_base_datos),
        emisor,
        reloj or RelojSistema(),
        ajustes.mail_destino,
        lambda id_, ahora: base + firma.ruta(id_, ahora),
        plazo,
    ).execute(confirmar)
    if not confirmar:
        return 0, f"Simulación: {resumen.pendientes} consultas vencidas. Repetí con --confirmar."
    texto = f"Recordatorio: {resumen.enviados} consultas avisadas, {resumen.fallidos} sin enviar."
    return (1 if resumen.fallidos else 0), texto


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Recuerda las consultas sin marcar.")
    parser.add_argument("--confirmar", action="store_true", help="envía de verdad")
    args = parser.parse_args(argv)
    codigo, texto = ejecutar_recordatorios(cargar_ajustes(), args.confirmar)
    print(texto)
    return codigo


if __name__ == "__main__":
    raise SystemExit(main())
