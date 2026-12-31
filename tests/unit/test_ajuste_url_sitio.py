# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/test_ajuste_url_sitio.py
"""ASISTENTE_URL_SITIO se le muestra al público: o es una dirección https completa, o no arranca."""

from __future__ import annotations

import pytest
from pydantic import ValidationError
from src.infrastructure.settings.config import Ajustes


def _ajustes(url: str) -> Ajustes:
    return Ajustes(_env_file=None, entorno="dev", asistente_url_sitio=url)  # type: ignore[call-arg]


@pytest.mark.parametrize(
    "url",
    [
        "https://<dominio-de-staging>",
        "https://dominio-de-staging",
        "http://madypack.com.ar",
        "http://127.0.0.1:8000",
        "madypack.com.ar",
        "https://",
        "https://madypack.com.ar ",
        "https://mady pack.com.ar",
        "https://usuario:clave@madypack.com.ar",
        "https://madypack.com.ar:puerto",
        "https://madypack.com.ar/?a=1",
        "https://madypack.com.ar/#cotizar",
        "https://.com.ar",
    ],
)
def test_lo_que_no_es_una_direccion_https_completa_no_arranca(url: str) -> None:
    with pytest.raises(ValidationError, match="ASISTENTE_URL_SITIO debe ser una dirección https"):
        _ajustes(url)


@pytest.mark.parametrize(
    "url",
    [
        "",
        "https://madypack.com.ar",
        "https://madypack.com.ar/",
        "https://prueba.ejemplo.test:8443",
    ],
)
def test_una_direccion_https_completa_o_vacia_se_acepta(url: str) -> None:
    assert _ajustes(url).asistente_url_sitio == url
