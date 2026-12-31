# SPDX-License-Identifier: AGPL-3.0-or-later
# src/infrastructure/cli/reenviar_pendientes.py
"""Comando de reenvío de mails pendientes o fallidos.

Uso: ./run.sh reenviar-pendientes [--confirmar] [--lote N] [--pausa SEGUNDOS]

Sin --confirmar solo simula (no envía). Con --confirmar envía, y solo si MAIL_HABILITADO=true.
La salida muestra conteos, nunca datos personales.
"""

from __future__ import annotations

import argparse
import sys
import time
from collections.abc import Callable, Sequence

from src.application.cotizaciones.use_cases.reenviar_pendientes import (
    ReenviarPendientesUseCase,
    Resumen,
)
from src.domain.cotizaciones.ports import CorreoGateway
from src.infrastructure.cli.reloj import RelojSistema
from src.infrastructure.fastapi.app import construir_correo
from src.infrastructure.fastapi.routers.seguimiento import enlace_respondida
from src.infrastructure.plantillas.entorno import renderizar as renderizar_plantilla
from src.infrastructure.settings.config import Ajustes, cargar_ajustes
from src.infrastructure.sqlite.repositories.sqlite import RepositorioSQLite


def ejecutar_reenvio(
    ajustes: Ajustes,
    confirmar: bool,
    lote: int,
    pausa: float,
    correo: CorreoGateway | None = None,
    repositorio: RepositorioSQLite | None = None,
    pausar: Callable[[float], None] = time.sleep,
) -> tuple[int, str]:
    """Devuelve (código de salida, texto para mostrar). 0 ok, 1 hubo fallos, 2 uso incorrecto."""
    repo = repositorio or RepositorioSQLite(
        ajustes.ruta_base_datos, plazo_datos_meses=ajustes.retencion_cotizaciones_meses
    )
    if confirmar and not ajustes.mail_habilitado:
        return 2, (
            "MAIL_HABILITADO=false: no se envió nada. Poné MAIL_HABILITADO=true en backend/.env "
            "para reenviar de verdad."
        )
    if not confirmar:
        resumen = ReenviarPendientesUseCase(
            repo,
            None,
            RelojSistema(),
            ajustes.mail_destino,
            ajustes.mail_respuestas,
            ajustes.mail_confirmacion,
            lote,
            pausa,
            pausar,
        ).execute(confirmar=False)
        return 0, _texto(resumen)

    emisor = correo if correo is not None else construir_correo(ajustes)
    if emisor is None:
        return 2, "No hay correo configurado."
    resumen = ReenviarPendientesUseCase(
        repo,
        emisor,
        RelojSistema(),
        ajustes.mail_destino,
        ajustes.mail_respuestas,
        ajustes.mail_confirmacion,
        lote,
        pausa,
        pausar,
        renderizar_plantilla=renderizar_plantilla,
        enlace_respondida=enlace_respondida(ajustes),
    ).execute(confirmar=True)
    return (1 if resumen.fallidos else 0), _texto(resumen)


def _texto(r: Resumen) -> str:
    if not r.confirmado:
        return (
            f"Modo simulación: {r.pendientes_mail} mails y {r.pendientes_confirmacion} "
            "confirmaciones pendientes. No se envió nada. Repetí con --confirmar para enviar."
        )
    return (
        f"Reenvío: {r.enviados} enviados, {r.fallidos} fallidos, {r.omitidos} omitidos "
        f"(en curso en otro proceso)."
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Reenvía mails pendientes o fallidos.")
    parser.add_argument("--confirmar", action="store_true", help="envía de verdad")
    parser.add_argument("--lote", type=int, default=50, help="máximo por tipo de mail")
    parser.add_argument("--pausa", type=float, default=1.0, help="segundos entre envíos")
    args = parser.parse_args(argv)
    if args.lote < 1:
        print("--lote debe ser >= 1", file=sys.stderr)
        return 2
    if args.pausa < 0:
        print("--pausa debe ser >= 0", file=sys.stderr)
        return 2
    codigo, texto = ejecutar_reenvio(cargar_ajustes(), args.confirmar, args.lote, args.pausa)
    stream = sys.stderr if codigo == 2 else sys.stdout
    print(texto, file=stream)
    return codigo


if __name__ == "__main__":
    raise SystemExit(main())
