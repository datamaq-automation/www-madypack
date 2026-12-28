# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/application/asistente/test_conversar_nlp.py
"""Pruebas del cableado opcional de segmentación y DCG en Conversar (#298)."""

from __future__ import annotations

from decimal import Decimal

from src.application.asistente.use_cases.conversar import Conversar
from tests.unit.application.fakes import RelojFijo
from tests.unit.asistente.test_conversar import CotizadorFijo, RepoEnMemoria
from tests.unit.catalogo.vigente import CATALOGO


def _caso(
    *, usar_segmentacion: bool = False, usar_dcg: bool = False
) -> tuple[Conversar, RepoEnMemoria]:
    repo = RepoEnMemoria()
    ids = iter(f"conv-{i}" for i in range(10))
    caso = Conversar(
        repo,
        CotizadorFijo(Decimal("50000.00")),
        RelojFijo(),
        nuevo_id=lambda: next(ids),
        usar_segmentacion=usar_segmentacion,
        usar_dcg=usar_dcg,
        catalogo=CATALOGO,
    )
    return caso, repo


def test_por_defecto_mantiene_retrocompatibilidad() -> None:
    caso, _ = _caso()
    id_ = caso.iniciar().id
    turno = caso.mensaje(id_, "2000 bolsas blancas 22x30 con manija sin logo")
    assert turno is not None
    assert (turno.estado, turno.respuesta.clave) == ("confirmacion", "confirmar")


def test_con_segmentacion_extrae_slots_en_clausulas_multiples() -> None:
    caso, repo = _caso(usar_segmentacion=True)
    id_ = caso.iniciar().id
    turno = caso.mensaje(
        id_,
        "Hola, quiero 2000 bolsas blancas. También medida 22x30; con manija. Pero sin logo",
    )
    assert turno is not None
    assert (turno.estado, turno.respuesta.clave) == ("confirmacion", "confirmar")
    slots = repo.conversaciones[id_].slots
    assert (slots.cantidad, slots.papel, slots.manija, slots.logo) == (
        2000,
        "Kraft blanco",
        "Con manija",
        "Sin logo",
    )


def test_con_dcg_y_segmentacion_completa_pedido_gramatical() -> None:
    caso, repo = _caso(usar_segmentacion=True, usar_dcg=True)
    id_ = caso.iniciar().id
    turno = caso.mensaje(id_, "quiero 3000 bolsas blancas 22x10x30 sin manija con 2 colores")
    assert turno is not None
    assert (turno.estado, turno.respuesta.clave) == ("confirmacion", "confirmar")
    slots = repo.conversaciones[id_].slots
    assert slots.cantidad == 3000
    assert slots.colores == 2
    assert slots.logo == "Con logo"


def test_con_dcg_sin_segmentacion_extrae_pedido() -> None:
    caso, repo = _caso(usar_dcg=True)
    id_ = caso.iniciar().id
    turno = caso.mensaje(id_, "3000 bolsas blancas de 22x30 con manija sin logo")
    assert turno is not None
    assert (turno.estado, turno.respuesta.clave) == ("confirmacion", "confirmar")
    assert repo.conversaciones[id_].slots.cantidad == 3000
