# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/deploy/test_timer_reenviar_pendientes.py
"""Unidades de reenvío de mails pendientes (#179). Son borradores en deploy/: no se instalan acá."""

from __future__ import annotations

from pathlib import Path

DEPLOY = Path(__file__).resolve().parents[2] / "deploy"
SERVICIO = DEPLOY / "madypack-reenviar-pendientes.service"
TIMER = DEPLOY / "madypack-reenviar-pendientes.timer"


def _claves(ruta: Path) -> dict[str, str]:
    pares: dict[str, str] = {}
    for linea in ruta.read_text(encoding="utf-8").splitlines():
        if "=" in linea and not linea.lstrip().startswith("#"):
            clave, _, valor = linea.partition("=")
            pares[clave.strip()] = valor.strip()
    return pares


def test_el_servicio_reenvia_con_confirmar_y_el_modulo_existe() -> None:
    claves = _claves(SERVICIO)
    assert claves["ExecStart"].endswith("-m src.infrastructure.cli.reenviar_pendientes --confirmar")
    assert "EnvironmentFile" in claves
    assert (
        Path(__file__).resolve().parents[2]
        / "src"
        / "infrastructure"
        / "cli"
        / "reenviar_pendientes.py"
    ).exists()


def test_el_timer_cada_quince_minutos_y_apunta_al_servicio() -> None:
    claves = _claves(TIMER)
    assert claves["OnUnitActiveSec"] == "15min"
    assert claves["Unit"] == "madypack-reenviar-pendientes.service"
    assert "WantedBy" in claves


def test_el_nombre_no_choca_con_los_timers_existentes() -> None:
    otros = [p.name for p in DEPLOY.glob("madypack-*.timer") if p != TIMER]
    assert "madypack-reenviar-pendientes.timer" not in otros


def test_el_servicio_tiene_tope_de_arranque_y_endurecimiento() -> None:
    claves = _claves(SERVICIO)
    # Sin tope, un SMTP colgado deja la corrida abierta y el timer no relanza.
    assert claves["TimeoutStartSec"] == "10min"
    for directiva in (
        "NoNewPrivileges=true",
        "ProtectHome=true",
        "ProtectSystem=full",
        "PrivateTmp=true",
        "UMask=0077",
    ):
        assert directiva in SERVICIO.read_text(encoding="utf-8").splitlines()
    assert claves["MemoryMax"] == "256M"
    assert claves["Nice"] == "10"
