# SPDX-License-Identifier: AGPL-3.0-or-later
"""CTA_ASISTIDO (booleano), su alias viejo CTA_FILTRO y MAIL_WHATSAPP_CONSULTAS (#477).

Por defecto false; un valor inválido falla. CTA_FILTRO se acepta mientras se migran los .env: si
falta CTA_ASISTIDO se usa con un aviso, y si están las dos con valores distintos el arranque falla.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from cotizaciones.infrastructure.config import Ajustes


@pytest.fixture(autouse=True)
def _sin_variables_del_cta(monkeypatch: pytest.MonkeyPatch) -> None:
    for nombre in ("CTA_ASISTIDO", "CTA_FILTRO", "MAIL_WHATSAPP_CONSULTAS"):
        monkeypatch.delenv(nombre, raising=False)


def _ajustes(tmp_path: Path) -> Ajustes:
    base: dict[str, Any] = {
        "entorno": "dev",
        "ruta_base_datos": tmp_path / "datos" / "test.db",
        "ruta_frontend": tmp_path / "frontend",
        "secreto_ip": "secreto-de-prueba-de-sesenta-caracteres-aaaaaaaaaaaaaaaaaaaaaa",
    }
    return Ajustes(_env_file=None, **base)  # type: ignore[call-arg]


def test_por_defecto_es_false_y_sin_entrega_por_correo(tmp_path: Path) -> None:
    ajustes = _ajustes(tmp_path)
    assert ajustes.cta_asistido is False
    assert ajustes.mail_whatsapp_consultas is False


@pytest.mark.parametrize(("texto", "esperado"), [("true", True), ("false", False), ("", False)])
def test_cta_asistido_se_lee_del_entorno(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, texto: str, esperado: bool
) -> None:
    monkeypatch.setenv("CTA_ASISTIDO", texto)
    monkeypatch.setenv("MAIL_WHATSAPP_CONSULTAS", "true")
    ajustes = _ajustes(tmp_path)
    assert ajustes.cta_asistido is esperado and ajustes.mail_whatsapp_consultas is True


@pytest.mark.parametrize("variable", ["CTA_ASISTIDO", "CTA_FILTRO"])
@pytest.mark.parametrize("texto", ["True", "TRUE", "1", "0", "yes", "si", "on", "filtro", "x"])
def test_un_valor_invalido_hace_fallar_el_arranque(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, variable: str, texto: str
) -> None:
    monkeypatch.setenv(variable, texto)
    with pytest.raises(ValidationError):
        _ajustes(tmp_path)


@pytest.mark.parametrize(("texto", "esperado"), [("true", True), ("false", False)])
def test_el_nombre_viejo_solo_se_usa_con_aviso(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    texto: str,
    esperado: bool,
) -> None:
    monkeypatch.setenv("CTA_FILTRO", texto)
    with caplog.at_level(logging.WARNING):
        ajustes = _ajustes(tmp_path)
    assert ajustes.cta_asistido is esperado
    assert "CTA_FILTRO es el nombre viejo de CTA_ASISTIDO" in caplog.text


def test_sin_el_nombre_viejo_no_hay_aviso(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.setenv("CTA_ASISTIDO", "true")
    with caplog.at_level(logging.WARNING):
        assert _ajustes(tmp_path).cta_asistido is True
    assert "CTA_FILTRO" not in caplog.text


@pytest.mark.parametrize("valor", ["true", "false"])
def test_los_dos_nombres_con_el_mismo_valor_arrancan(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, valor: str
) -> None:
    monkeypatch.setenv("CTA_ASISTIDO", valor)
    monkeypatch.setenv("CTA_FILTRO", valor)
    assert _ajustes(tmp_path).cta_asistido is (valor == "true")


@pytest.mark.parametrize(("nuevo", "viejo"), [("true", "false"), ("false", "true"), ("", "true")])
def test_los_dos_nombres_con_valores_distintos_hacen_fallar_el_arranque(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, nuevo: str, viejo: str
) -> None:
    monkeypatch.setenv("CTA_ASISTIDO", nuevo)
    monkeypatch.setenv("CTA_FILTRO", viejo)
    with pytest.raises(ValidationError, match="valores distintos"):
        _ajustes(tmp_path)
