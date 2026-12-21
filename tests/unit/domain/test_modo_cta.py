# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/domain/test_modo_cta.py
"""Pruebas unitarias del enum ModoCta y su traducción desde ES_WHATSAPP."""

import pytest
from src.domain.cotizaciones.services import ModoCta, modo_cta_desde_es_whatsapp


def test_valores_de_modo_cta() -> None:
    assert ModoCta.DIRECTO.value == "directo"
    assert ModoCta.ASISTIDO.value == "asistido"


@pytest.mark.parametrize(
    ("es_whatsapp", "esperado"),
    [
        (True, ModoCta.DIRECTO),
        (None, ModoCta.DIRECTO),
        (False, ModoCta.ASISTIDO),
    ],
)
def test_modo_cta_desde_es_whatsapp(es_whatsapp: bool | None, esperado: ModoCta) -> None:
    assert modo_cta_desde_es_whatsapp(es_whatsapp) is esperado


def test_reglas_puras_de_modo_cta() -> None:
    assert ModoCta.DIRECTO.es_asistido is False
    assert ModoCta.DIRECTO.exige_necesidad is False
    assert ModoCta.ASISTIDO.es_asistido is True
    assert ModoCta.ASISTIDO.exige_necesidad is True
