# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/domain/test_canales.py
"""Regla de canal (cotizacion.domain.canales).

Los casos de docs/referencia/canales-ejemplos.json son los mismos que usa mady-hub: si una regla
cambia en un lado, estas pruebas lo avisan."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from src.domain.cotizaciones.services import canal_de
from src.domain.cotizaciones.value_objects import CANALES

EJEMPLOS = Path(__file__).resolve().parents[3] / "docs" / "referencia" / "canales-ejemplos.json"


def _ejemplos() -> list[dict[str, str]]:
    casos: list[dict[str, str]] = json.loads(EJEMPLOS.read_text(encoding="utf-8"))
    return casos


def test_los_ejemplos_compartidos_dan_el_canal_esperado() -> None:
    casos = _ejemplos()
    assert len(casos) == 21
    for caso in casos:
        assert canal_de(caso["fuente"], caso["medio"], caso["gclid"]) == caso["canal"], caso


@pytest.mark.parametrize(
    ("fuente", "medio", "gclid", "esperado"),
    [
        ("facebook", "cpc", "", "meta"),  # Meta con medio de pago: gana Meta por fuente
        ("facebook", "cpc", "Cj0KCQ", "google_ads"),  # gclid antes que cualquier otra regla
        ("google", "organic", "Cj0KCQ", "google_ads"),  # gclid gana sobre organico
        ("google.com", "cpc", "", "google_ads"),
        ("www.google.com", "ppc", "", "google_ads"),
        ("google", "organic", "", "organico"),
        ("google", "referral", "", "organico"),  # buscador sin medio de pago
        ("google", "(none)", "", "organico"),
        ("bing", "cpc", "", "otro"),  # anuncio de pago de otro buscador
        ("tiktok", "cpc", "", "otro"),
        ("blog.ejemplo.test", "referral", "", "otro"),
        ("chatgpt.com", "referral", "", "ia"),
        ("CHATGPT.COM", "", "", "ia"),  # mayúsculas
        ("", "", "", "directo"),
        ("(direct)", "(none)", "", "directo"),
        ("directo", "", "", "directo"),
        ("l.instagram.com", "referral", "", "meta"),
        ("Facebook", "paid_social", "", "meta"),
    ],
)
def test_prioridad_entre_reglas(fuente: str, medio: str, gclid: str, esperado: str) -> None:
    assert canal_de(fuente, medio, gclid) == esperado


def test_todo_resultado_pertenece_a_los_canales_conocidos() -> None:
    for caso in _ejemplos():
        assert caso["canal"] in CANALES
