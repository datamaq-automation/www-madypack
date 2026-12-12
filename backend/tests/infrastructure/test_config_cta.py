# SPDX-License-Identifier: AGPL-3.0-or-later
"""ES_WHATSAPP (booleano) y el arranque con los nombres viejos (#474, #580; dueño, 12/12/2026).

ES_WHATSAPP=true (por defecto) = el CTA va a WhatsApp directo; false = el CTA va a Chatwoot. El
backend expone `cta_asistido` (Chatwoot) como el inverso. Los nombres viejos IS_CTA_ASISTIDO,
CTA_ASISTIDO y CTA_FILTRO no se traducen: si están en el entorno, el arranque falla y nombra
ES_WHATSAPP, porque traducirlos invertiría el valor sin aviso.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from infrastructure.settings.config import Ajustes

VARIABLES = (
    "ES_WHATSAPP",
    "IS_CTA_ASISTIDO",
    "CTA_ASISTIDO",
    "CTA_FILTRO",
    "MAIL_WHATSAPP_CONSULTAS",
)


@pytest.fixture(autouse=True)
def _sin_variables_del_cta(monkeypatch: pytest.MonkeyPatch) -> None:
    for nombre in VARIABLES:
        monkeypatch.delenv(nombre, raising=False)


def _ajustes(tmp_path: Path, **extra: Any) -> Ajustes:
    base: dict[str, Any] = {
        "entorno": "dev",
        "ruta_base_datos": tmp_path / "datos" / "test.db",
        "ruta_frontend": tmp_path / "frontend",
        "secreto_ip": "secreto-de-prueba-de-sesenta-caracteres-aaaaaaaaaaaaaaaaaaaaaa",
    }
    base.update(extra)
    return Ajustes(_env_file=None, **base)  # type: ignore[call-arg]


def test_por_defecto_va_a_whatsapp_directo_y_sin_entrega_por_correo(tmp_path: Path) -> None:
    ajustes = _ajustes(tmp_path)
    assert ajustes.es_whatsapp is None
    assert ajustes.cta_asistido is False
    assert ajustes.mail_whatsapp_consultas is False


@pytest.mark.parametrize(
    ("texto", "cta_a_chatwoot"),
    [
        ("true", False),  # ES_WHATSAPP=true: WhatsApp directo
        ("false", True),  # ES_WHATSAPP=false: Chatwoot
        ("", False),  # vacío = ausente = true
    ],
)
def test_es_whatsapp_se_lee_del_entorno_con_el_significado_invertido(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, texto: str, cta_a_chatwoot: bool
) -> None:
    monkeypatch.setenv("ES_WHATSAPP", texto)
    monkeypatch.setenv("MAIL_WHATSAPP_CONSULTAS", "true")
    ajustes = _ajustes(tmp_path)
    assert ajustes.cta_asistido is cta_a_chatwoot
    assert ajustes.mail_whatsapp_consultas is True


@pytest.mark.parametrize("texto", ["True", "TRUE", "1", "0", "yes", "si", "on", "whatsapp", "x"])
def test_un_valor_invalido_de_es_whatsapp_hace_fallar_el_arranque(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, texto: str
) -> None:
    monkeypatch.setenv("ES_WHATSAPP", texto)
    with pytest.raises(ValidationError, match="ES_WHATSAPP debe ser true o false"):
        _ajustes(tmp_path)


@pytest.mark.parametrize("variable", ["IS_CTA_ASISTIDO", "CTA_ASISTIDO"])
@pytest.mark.parametrize("texto", ["true", "false", ""])
def test_el_nombre_viejo_hace_fallar_el_arranque_y_nombra_el_nuevo(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, variable: str, texto: str
) -> None:
    monkeypatch.setenv(variable, texto)
    with pytest.raises(ValidationError, match=f"{variable} es el nombre viejo.*ES_WHATSAPP"):
        _ajustes(tmp_path)


@pytest.mark.parametrize("variable", ["IS_CTA_ASISTIDO", "CTA_ASISTIDO"])
def test_el_nombre_viejo_no_se_traduce_ni_con_es_whatsapp_presente(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, variable: str
) -> None:
    # Con ES_WHATSAPP presente el arranque igual falla: el nombre viejo no se deja pasar.
    monkeypatch.setenv("ES_WHATSAPP", "true")
    monkeypatch.setenv(variable, "true")
    with pytest.raises(ValidationError, match=f"{variable} es el nombre viejo"):
        _ajustes(tmp_path)


def test_el_nombre_viejo_true_no_se_invierte_en_silencio(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # IS_CTA_ASISTIDO=true (chat, por el significado viejo) no puede terminar como WhatsApp
    # directo sin error: el arranque falla en lugar de traducir el valor.
    monkeypatch.setenv("IS_CTA_ASISTIDO", "true")
    with pytest.raises(ValidationError):
        _ajustes(tmp_path)


def test_cta_filtro_retirado_hace_fallar_el_arranque_con_el_nombre_nuevo(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CTA_FILTRO", "true")
    with pytest.raises(ValidationError, match="renombrala a ES_WHATSAPP"):
        _ajustes(tmp_path)
