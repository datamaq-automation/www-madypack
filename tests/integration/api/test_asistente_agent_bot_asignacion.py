# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/api/test_asistente_agent_bot_asignacion.py
"""Con una persona asignada el Agent Bot calla, aunque no haya escrito (#587)."""

from __future__ import annotations

from typing import Any

import pytest
from src.infrastructure.fastapi.routers.asistente.agent_bot import procesar_evento

from tests.integration.api.test_asistente_agent_bot_decisiones import (
    TEXTOS,
    _estado,
    _Mundo,
    _publica,
    _Turno,
    _visitante,
)

CALLA = (False, "atiende_agente")


class _ConAsignacion(_Mundo):
    """`ahora` es lo que dice Chatwoot justo antes de publicar."""

    ahora: bool | None = False

    limites: list[float] | None = None

    def tiene_persona(self, _remota: str, limite: float) -> bool | None:
        self.limites = [*(self.limites or []), limite]
        return self.ahora


def _asignada(estado: str = "open", tipo: str = "User") -> dict[str, Any]:
    conversacion = {"id": 77, "status": estado, "meta": {"assignee_type": tipo}}
    return _visitante(conversation=conversacion)


@pytest.mark.parametrize("estado", ["open", "snoozed"])
def test_asignada_sin_escribir_no_contesta_ni_avanza_el_pedido(estado: str) -> None:
    mundo = _ConAsignacion()
    assert mundo.recibir(_asignada(estado)) == (*CALLA, [])
    assert mundo.guardado() is None


@pytest.mark.parametrize("motivos", [frozenset({"sin_precio"}), None])
def test_si_la_asignan_durante_el_turno_no_publica(motivos: frozenset[str] | None) -> None:
    mundo = _ConAsignacion(_Turno("derivar_sin_precio", "pedido"))
    mundo.ahora = True
    respondio, motivo, diario = mundo.recibir(_visitante(), motivos)
    assert (respondio, motivo) == CALLA
    assert [paso[0] for paso in diario if paso[0] != "leer_etiquetas"] == ["motor"]
    if motivos is not None:  # el enlace no salió: no queda como derivada
        assert mundo.guardado() == _estado()


def test_al_desasignarla_vuelve_a_contestar() -> None:
    mundo = _ConAsignacion(_Turno("pregunta"))
    mundo.recibir(_asignada())
    sin_nadie = _visitante(conversation={"id": 77, "status": "open", "meta": {"assignee": None}})
    assert mundo.recibir(sin_nadie)[:2] == (True, "respondio")


@pytest.mark.parametrize(("estado", "tipo"), [("pending", "User"), ("pending", "AgentBot")])
def test_devuelta_al_bot_contesta_aunque_siga_un_asignado(estado: str, tipo: str) -> None:
    mundo = _ConAsignacion(_Turno("pregunta"))
    assert mundo.recibir(_asignada(estado, tipo))[2][-3:] == _publica("¿Qué medida?")


def test_si_no_se_puede_volver_a_mirar_la_respuesta_sale() -> None:
    mundo = _ConAsignacion(_Turno("pregunta"))
    mundo.ahora = None
    assert mundo.recibir(_visitante())[:2] == (True, "respondio")


@pytest.mark.parametrize(
    ("resta", "limites"), [(None, [1.0]), (30.0, [1.0]), (0.5, [0.5]), (-0.1, [])]
)
def test_la_segunda_lectura_no_pasa_del_plazo_del_turno(
    resta: float | None, limites: list[float]
) -> None:
    mundo = _ConAsignacion(_Turno("pregunta"))
    queda = None if resta is None else (lambda: resta)
    doble: Any = mundo
    decision = procesar_evento(_visitante(), doble, doble, doble, TEXTOS, doble, queda=queda)
    assert (mundo.limites or []) == limites
    assert decision.motivo == "respondio"  # sin tiempo para leer, la respuesta sale igual
