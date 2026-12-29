# SPDX-License-Identifier: AGPL-3.0-or-later
# src/adapters/avisos/gateways/tareas.py
"""Tareas programadas del servidor, leídas de systemd. Solo consulta: no inicia ni cambia nada."""

from __future__ import annotations

import subprocess
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Final

from src.domain.avisos.value_objects import EstadoTarea

_ESPERA_S: Final = 10
_PROPIEDADES: Final = (
    "LoadState,ActiveState,ActiveEnterTimestamp,Result,ExecMainStatus,ExecMainExitTimestamp,"
    "ExecStart,LastTriggerUSec"
)
# TZ=UTC: systemctl escribe las fechas en la zona de quien pregunta.
_ENTORNO: Final = {"PATH": "/usr/bin:/bin", "LC_ALL": "C", "TZ": "UTC"}

Ejecutar = Callable[..., Any]


class TareasSystemdGateway:
    def __init__(
        self, ejecutar: Ejecutar = subprocess.run, systemd: Path = Path("/run/systemd/system")
    ) -> None:
        self._ejecutar = ejecutar
        self._systemd = systemd  # existe solo si el equipo arrancó con systemd

    def tarea(self, nombre: str) -> EstadoTarea | None:
        try:
            if not self._systemd.is_dir():
                return EstadoTarea(instalada=False)
            orden = [
                "systemctl",
                "show",
                "-p",
                _PROPIEDADES,
                f"{nombre}.service",
                f"{nombre}.timer",
            ]
            salida = self._ejecutar(
                orden, env=_ENTORNO, capture_output=True, text=True, timeout=_ESPERA_S, check=True
            ).stdout
            servicio, timer = (_campos(bloque) for bloque in salida.strip().split("\n\n"))
            return _estado(servicio, timer)
        except (OSError, ValueError, LookupError, subprocess.SubprocessError):
            return None


def _campos(bloque: str) -> dict[str, str]:
    return dict(linea.split("=", 1) for linea in bloque.splitlines())


def _fecha(texto: str) -> datetime | None:
    """«Tue 2026-12-29 07:15:01 UTC». Vacía si nunca pasó; ValueError si no se entiende."""
    if texto in ("", "n/a"):
        return None
    return datetime.strptime(texto.split(" ", 1)[1], "%Y-%m-%d %H:%M:%S UTC").replace(tzinfo=UTC)


def _estado(servicio: dict[str, str], timer: dict[str, str]) -> EstadoTarea:
    if servicio["LoadState"] == timer["LoadState"] == "not-found":
        return EstadoTarea(instalada=False)
    if timer["ActiveState"] != "active":
        return EstadoTarea(encendida=False)
    # Con más de un comando no se puede saber si la tarea solo ensaya.
    _, comando = servicio["ExecStart"].split("argv[]=")
    corridas = (_fecha(servicio["ExecMainExitTimestamp"]), _fecha(timer["LastTriggerUSec"]))
    return EstadoTarea(
        termino_bien=(servicio["Result"], servicio["ExecMainStatus"]) == ("success", "0"),
        solo_ensaya="--simular" in comando.split(" ; ")[0].split(),
        # El último disparo se conserva al reiniciar el servidor; la última salida, no.
        ultima=max((f for f in corridas if f is not None), default=None),
        encendida_desde=_fecha(timer["ActiveEnterTimestamp"]),
    )
