# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/adapters/test_avisos_tareas.py
"""Lectura de una tarea programada con la salida real de `systemctl show`, sin llamar a systemd."""

from __future__ import annotations

import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from src.adapters.avisos.gateways.tareas import TareasSystemdGateway
from src.domain.avisos.value_objects import EstadoTarea

SALIDA = datetime(2026, 12, 29, 7, 15, 3, tzinfo=UTC)
DISPARO = datetime(2026, 12, 29, 7, 15, 0, tzinfo=UTC)
DESDE = datetime(2026, 12, 28, 0, 25, 20, tzinfo=UTC)
COMANDO = "{ path=/x/python ; argv[]=/x/python -m tarea --opcion y ; ignore_errors=no ; pid=0 }"
ENSAYO = COMANDO.replace("--opcion", "--simular --opcion")
SERVICIO = {
    "LoadState": "loaded",
    "ActiveState": "inactive",
    "Result": "success",
    "ExecMainStatus": "0",
    "ExecMainExitTimestamp": "Tue 2026-12-29 07:15:03 UTC",
    "ExecStart": COMANDO,
}
TIMER = {
    "LoadState": "loaded",
    "ActiveState": "active",
    "ActiveEnterTimestamp": "Mon 2026-12-28 00:25:20 UTC",
    "LastTriggerUSec": "Tue 2026-12-29 07:15:00 UTC",
}
# systemd no muestra ExecStart si la unidad no existe.
AUSENTE = {"LoadState": "not-found", "ActiveState": "inactive"}
BIEN = EstadoTarea(ultima=SALIDA, encendida_desde=DESDE)


def _leer(tmp_path: Path, servicio: dict[str, str], timer: dict[str, str]) -> EstadoTarea | None:
    bloques = ("\n".join(f"{k}={v}" for k, v in b.items()) for b in (servicio, timer))
    texto = "\n\n".join(bloques) + "\n"

    def ejecutar(orden: list[str], **opciones: Any) -> Any:
        assert orden[:2] == ["systemctl", "show"] and orden[-2:] == ["t.service", "t.timer"]
        assert opciones["env"]["TZ"] == "UTC" and opciones["check"] and opciones["timeout"]
        return subprocess.CompletedProcess(orden, 0, texto, "")

    return TareasSystemdGateway(ejecutar, tmp_path).tarea("t")


@pytest.mark.parametrize(
    ("servicio", "timer", "esperado"),
    [
        ({}, {}, BIEN),
        ({"ExecStart": ENSAYO}, {}, EstadoTarea(True, True, True, True, SALIDA, DESDE)),
        ({"Result": "exit-code"}, {}, EstadoTarea(True, True, False, False, SALIDA, DESDE)),
        ({"ExecMainStatus": "1"}, {}, EstadoTarea(True, True, False, False, SALIDA, DESDE)),
        # Recién reiniciado: se pierde la última salida y queda el último disparo.
        ({"ExecMainExitTimestamp": ""}, {}, EstadoTarea(ultima=DISPARO, encendida_desde=DESDE)),
        (
            {"ExecMainExitTimestamp": ""},
            {"LastTriggerUSec": "n/a"},
            EstadoTarea(encendida_desde=DESDE),
        ),
        ({}, {"ActiveState": "inactive"}, EstadoTarea(encendida=False)),
        (AUSENTE, AUSENTE, EstadoTarea(instalada=False)),
        ({}, AUSENTE, EstadoTarea(encendida=False)),
        # Lo que no se entiende no cuenta como bien. Un timer sin su servicio, tampoco.
        ({**AUSENTE, "ExecStart": ""}, {}, None),
        ({"ExecStart": ""}, {}, None),
        ({"ExecStart": COMANDO + ENSAYO}, {}, None),
        ({"ExecMainExitTimestamp": "mar 29 dic 2026"}, {}, None),
        ({"ExecMainExitTimestamp": "ayer"}, {}, None),
    ],
)
def test_traduce_lo_que_dice_systemd(
    tmp_path: Path, servicio: dict[str, str], timer: dict[str, str], esperado: EstadoTarea | None
) -> None:
    assert _leer(tmp_path, {**SERVICIO, **servicio}, {**TIMER, **timer}) == esperado


@pytest.mark.parametrize(
    "error",
    [
        FileNotFoundError(),
        subprocess.TimeoutExpired("systemctl", 10),
        subprocess.CalledProcessError(1, "systemctl"),
    ],
)
def test_un_error_de_systemd_es_no_se_sabe(tmp_path: Path, error: Exception) -> None:
    def ejecutar(*_: Any, **__: Any) -> Any:
        raise error

    assert TareasSystemdGateway(ejecutar, tmp_path).tarea("t") is None
    salida_rara = subprocess.CompletedProcess([], 0, "otra cosa", "")
    assert TareasSystemdGateway(lambda *_, **__: salida_rara, tmp_path).tarea("t") is None


def test_un_equipo_sin_systemd_no_tiene_la_tarea(tmp_path: Path) -> None:
    def ejecutar(*_: Any, **__: Any) -> Any:
        raise AssertionError("no tiene que llamar a systemctl")

    assert TareasSystemdGateway(ejecutar, tmp_path / "no").tarea("t") == EstadoTarea(
        instalada=False
    )
