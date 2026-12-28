# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/composicion/test_asistente_composicion.py
"""Composición opt-in del clasificador de intenciones en el asistente (#460)."""

from __future__ import annotations

import pytest
from src.adapters.asistente.gateways.faq_yaml import cargar_intenciones
from src.infrastructure.composicion.asistente import (
    _construir_clasificador_ngrams,
    _construir_conversar,
)
from src.infrastructure.settings.config import Ajustes

from tests.unit.application.fakes import RelojFijo
from tests.unit.asistente.test_conversar import CotizadorFijo, RepoEnMemoria
from tests.unit.catalogo.vigente import CATALOGO


def test_composicion_asistente_mantiene_modo_conservador_por_defecto(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ENTORNO", "dev")
    monkeypatch.delenv("ASISTENTE_NGRAMS_HABILITADO", raising=False)
    ajustes = Ajustes(_env_file=None)  # type: ignore[call-arg]
    assert _construir_clasificador_ngrams(ajustes) is None


def test_composicion_asistente_activa_clasificador_si_se_habilita(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ENTORNO", "dev")
    monkeypatch.setenv("ASISTENTE_NGRAMS_HABILITADO", "true")
    ajustes = Ajustes(_env_file=None)  # type: ignore[call-arg]
    clf = _construir_clasificador_ngrams(ajustes)
    assert clf is not None
    assert len(cargar_intenciones()) >= 70
    assert clf.predecir("pasame con un asesor comercial") == "persona"


def test_composicion_asistente_cablea_segmentacion_y_dcg_opt_in(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ENTORNO", "dev")
    monkeypatch.setenv("ASISTENTE_SEGMENTACION_HABILITADA", "true")
    monkeypatch.setenv("ASISTENTE_DCG_HABILITADO", "true")
    ajustes = Ajustes(_env_file=None)  # type: ignore[call-arg]
    conversar = _construir_conversar(
        ajustes,
        RepoEnMemoria(),
        CotizadorFijo(None),
        RelojFijo(),
        CATALOGO,
    )
    assert conversar._usar_segmentacion is True
    assert conversar._usar_dcg is True
