# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/asistente/test_politica_whatsapp.py
"""Política del enlace de WhatsApp de ventas desde MadyBot (T6b): motivos por defecto y enlace."""

from __future__ import annotations

from urllib.parse import parse_qs, urlparse

from src.application.cotizaciones.mappers.mensajes import WHATSAPP_NUMERO
from src.infrastructure.composicion.asistente import _politica_whatsapp
from src.infrastructure.settings.config import Ajustes


def test_motivos_por_defecto_son_los_decididos_por_el_dueno() -> None:
    politica = _politica_whatsapp(Ajustes(_env_file=None, ENTORNO="dev"))  # type: ignore[call-arg]
    assert politica.motivos == frozenset(
        {"precio_con_datos", "fuera_de_catalogo", "sin_precio", "no_entiende", "pedido_cliente"}
    )


def test_motivos_se_configuran_sin_tocar_codigo() -> None:
    ajustes = Ajustes(  # type: ignore[call-arg]
        _env_file=None,
        ENTORNO="dev",
        ASISTENTE_MOTIVOS_WHATSAPP="sin_precio, no_entiende",
    )
    assert _politica_whatsapp(ajustes).motivos == frozenset({"sin_precio", "no_entiende"})


def test_enlace_usa_el_numero_de_ventas_y_lleva_la_referencia() -> None:
    enlace = _politica_whatsapp(Ajustes(_env_file=None, ENTORNO="dev")).enlace(  # type: ignore[call-arg]
        "42", "fuera_de_catalogo"
    )
    partes = urlparse(enlace)
    consulta = parse_qs(partes.query)
    assert partes.netloc == "api.whatsapp.com"
    assert consulta["phone"] == [WHATSAPP_NUMERO]
    assert "ref. MadyBot 42" in consulta["text"][0]
    assert consulta["utm_source"] == ["madybot"]
    assert consulta["utm_content"] == ["fuera_de_catalogo"]
