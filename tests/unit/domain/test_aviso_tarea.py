# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/domain/test_aviso_tarea.py
"""Cuándo una tarea programada es una falla. Datos ficticios."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from src.domain.avisos import services as s
from src.domain.avisos.value_objects import Chequeo, EstadoTarea, Marca, Tipo

AHORA = datetime(2027, 2, 2, 12, 0, tzinfo=UTC)
APAGADA = "la tarea está apagada"
MAL = "la última corrida terminó mal"
ATRASADA = "la tarea dejó de correr"


def _hace(**tiempo: float) -> datetime:
    return AHORA - timedelta(**tiempo)


@pytest.mark.parametrize(
    ("tarea", "esperado"),
    [
        (None, s.SIN_DATO),
        (EstadoTarea(instalada=False), None),
        (EstadoTarea(encendida=False, ultima=_hace(hours=1)), APAGADA),
        (EstadoTarea(termino_bien=False, ultima=_hace(hours=1)), MAL),
        (EstadoTarea(ultima=_hace(hours=25)), None),
        (EstadoTarea(ultima=_hace(hours=27)), ATRASADA),
        (EstadoTarea(solo_ensaya=True, ultima=_hace(days=31, hours=1)), None),
        (EstadoTarea(solo_ensaya=True, ultima=_hace(days=33)), ATRASADA),
        (EstadoTarea(encendida_desde=_hace(hours=2)), None),
        (EstadoTarea(encendida_desde=_hace(hours=27)), ATRASADA),
        (EstadoTarea(ultima=_hace(hours=27), encendida_desde=_hace(hours=1)), ATRASADA),
        (EstadoTarea(ultima=_hace(hours=-1)), s.FORMATO),
        (EstadoTarea(), s.FORMATO),
    ],
)
def test_que_es_una_falla(tarea: EstadoTarea | None, esperado: str | None) -> None:
    assert s.revisar_tarea(tarea, AHORA) == esperado


def test_pasar_de_ensayo_a_trabajo_real_y_volver_no_avisa() -> None:
    """Activarla corre la tarea en el momento; volver al ensayo solo alarga el plazo."""
    ensayo = EstadoTarea(solo_ensaya=True, ultima=_hace(days=27))
    real = EstadoTarea(ultima=_hace(minutes=1))
    vuelta = EstadoTarea(solo_ensaya=True, ultima=real.ultima)
    assert [s.revisar_tarea(t, AHORA) for t in (ensayo, real, vuelta)] == [None] * 3


def test_avisa_en_la_segunda_corrida_seguida_y_cuando_se_normaliza() -> None:
    chequeo = Chequeo("Tarea de prueba", Tipo.TAREA, "x")
    texto, marca = s.decidir(chequeo, APAGADA, None, AHORA)
    assert (texto, marca) == (None, Marca(1))
    texto, marca = s.decidir(chequeo, APAGADA, marca, AHORA)
    assert texto is not None and APAGADA in texto and "No borres nada" in texto
    texto, marca = s.decidir(chequeo, None, marca, AHORA)
    assert (texto, marca) == ("✅ Tarea de prueba: ya no marca fallas.", None)
