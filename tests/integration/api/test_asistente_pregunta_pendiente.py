# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/api/test_asistente_pregunta_pendiente.py
"""La pregunta pendiente llega al widget y al Agent Bot; con una persona, silencio (#595)."""

from __future__ import annotations

from pathlib import Path

from src.domain.asistente.value_objects import Respuesta

from tests.integration.api.test_asistente import _con_asistente, _decir, _iniciar
from tests.integration.api.test_asistente_agent_bot_asignacion import (
    CALLA,
    _asignada,
    _ConAsignacion,
)
from tests.integration.api.test_asistente_agent_bot_decisiones import _Turno, _visitante


def test_el_widget_recibe_la_respuesta_la_pregunta_y_sus_opciones(tmp_path: Path) -> None:
    cliente = _con_asistente(tmp_path)
    id_ = _iniciar(cliente)
    confirmar = _decir(cliente, id_, "2000 bolsas blancas 22x30 con manija sin logo").json()
    otra = _decir(cliente, id_, "¿hacen envíos?").json()
    assert (otra["estado"], otra["respuesta"]["clave"]) == ("confirmacion", "faq_envios")
    assert otra["respuesta"]["opciones"] == ["si", "no"]
    assert otra["respuesta"]["texto"].endswith("\n" + confirmar["respuesta"]["texto"])


def _turno_con_pendiente() -> _Turno:
    turno = _Turno("pregunta")
    turno.respuesta = Respuesta("pregunta", pendiente=Respuesta("derivar_sin_precio"))
    return turno


def test_el_agent_bot_publica_las_dos_en_un_solo_mensaje() -> None:
    mundo = _ConAsignacion(_turno_con_pendiente())
    respondio, _, diario = mundo.recibir(_visitante())
    (publicado,) = [paso[2] for paso in diario if paso[0] == "responder"]
    assert respondio and publicado.endswith("\nNo tengo el precio.")
    assert len(publicado.splitlines()) == 2


def test_con_una_persona_a_cargo_sigue_callado() -> None:
    mundo = _ConAsignacion(_turno_con_pendiente())
    assert mundo.recibir(_asignada()) == (*CALLA, [])
