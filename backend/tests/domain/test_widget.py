# SPDX-License-Identifier: AGPL-3.0-or-later
"""Reglas del widget de chat: cuándo se monta y qué se expone."""

from __future__ import annotations

import pytest

from domain.cotizaciones.services import configuracion_publica, widget_del_sitio
from domain.cotizaciones.value_objects import Widget

TOKEN = "tokenDePruebaAbc123"


def test_en_modo_directo_no_hay_widget_ni_aviso() -> None:
    assert widget_del_sitio(False, "https://chat.ejemplo.test", TOKEN) == (None, None)


def test_asistido_con_url_y_token_monta_el_widget() -> None:
    widget, aviso = widget_del_sitio(True, "https://chat.ejemplo.test/", TOKEN)
    assert widget == Widget(url="https://chat.ejemplo.test", token=TOKEN)
    assert aviso is None


@pytest.mark.parametrize(
    ("url", "token", "motivo"),
    [
        ("", TOKEN, "CHATWOOT_URL"),
        ("https://chat.ejemplo.test", "", "CHATWOOT_TOKEN"),
        ("https://chat.ejemplo.test", "con espacios y <script>", "caracteres no válidos"),
        ("https://chat.ejemplo.test", "corto", "caracteres no válidos"),
    ],
)
def test_asistido_con_algo_faltante_no_monta_y_avisa(url: str, token: str, motivo: str) -> None:
    widget, aviso = widget_del_sitio(True, url, token)
    assert widget is None
    assert aviso is not None and motivo in aviso


def test_la_configuracion_publica_solo_lleva_la_url() -> None:
    widget = Widget(url="https://chat.ejemplo.test", token=TOKEN)
    publico = configuracion_publica(widget)
    assert publico == {"widget": {"url": "https://chat.ejemplo.test"}}
    assert TOKEN not in str(publico)


def test_sin_widget_la_configuracion_publica_es_null() -> None:
    assert configuracion_publica(None) == {"widget": None}
