# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/api/test_asistente_agent_bot_orden.py
"""Cuántas veces se atiende un mensaje después de otro enviado más tarde (#538)."""

from __future__ import annotations

from pathlib import Path

import pytest
from src.adapters.asistente.controllers.estados_bot import TurnosBotMemoriaController
from src.application.asistente.dtos.conversacion import DecisionBotResponse
from src.application.asistente.use_cases.agent_bot import _contar_orden
from src.domain.asistente.ports import TurnosBotRepository
from src.infrastructure.sqlite.repositories.turnos_bot import TurnosBotSQLite


def _almacen(clase: str, tmp_path: Path) -> TurnosBotRepository:
    return TurnosBotSQLite(tmp_path / "b.db") if clase == "sqlite" else TurnosBotMemoriaController()


@pytest.mark.parametrize("clase", ["sqlite", "memoria"])
def test_solo_cuenta_un_posterior_ya_atendido_de_la_misma_conversacion(
    tmp_path: Path, clase: str
) -> None:
    turnos = _almacen(clase, tmp_path)
    turnos.tomar("7", "101", "a")
    turnos.tomar("8", "200", "b")
    turnos.terminar("200", "b")
    assert not turnos.hay_posterior("7", "100")
    turnos.terminar("101", "a")
    assert turnos.hay_posterior("7", "100")
    assert not turnos.hay_posterior("7", "102")
    assert not turnos.hay_posterior("7", "")


def test_el_conteo_no_lleva_ids_y_no_suma_si_se_va_a_reintentar(
    caplog: pytest.LogCaptureFixture,
) -> None:
    contestado = DecisionBotResponse(True, "respondido", pasos=("saludo",))
    assert _contar_orden(contestado, False) == contestado
    reintento = DecisionBotResponse(False, "error_chatwoot", reintentar=True)
    assert _contar_orden(reintento, True) == reintento
    assert _contar_orden(contestado, True).pasos == ("saludo", "orden_invertido")
    assert [r.getMessage() for r in caplog.records] == ["agent bot: orden caso=invertido"]
