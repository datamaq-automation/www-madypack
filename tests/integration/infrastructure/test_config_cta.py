# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/infrastructure/test_config_cta.py
"""ES_WHATSAPP (booleano) y su traducción a modo_cta / cta_asistido."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError
from src.domain.cotizaciones.services import ModoCta
from src.infrastructure.settings.config import Ajustes


@pytest.fixture(autouse=True)
def _sin_variables_del_cta(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ES_WHATSAPP", raising=False)


def _ajustes(tmp_path: Path, **extra: Any) -> Ajustes:
    base: dict[str, Any] = {
        "entorno": "dev",
        "ruta_base_datos": tmp_path / "datos" / "test.db",
        "ruta_frontend": tmp_path / "public",
        "secreto_ip": "secreto-de-prueba-de-sesenta-caracteres-aaaaaaaaaaaaaaaaaaaaaa",
    }
    base.update(extra)
    return Ajustes(_env_file=None, **base)  # type: ignore[call-arg]


def test_por_defecto_va_a_whatsapp_directo(tmp_path: Path) -> None:
    ajustes = _ajustes(tmp_path)
    assert ajustes.es_whatsapp is None
    assert ajustes.modo_cta is ModoCta.DIRECTO
    assert ajustes.cta_asistido is False


@pytest.mark.parametrize(
    ("texto", "cta_a_chatwoot"),
    [
        ("true", False),
        ("false", True),
        ("", False),
    ],
)
def test_es_whatsapp_se_lee_del_entorno_con_el_significado_invertido(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, texto: str, cta_a_chatwoot: bool
) -> None:
    monkeypatch.setenv("ES_WHATSAPP", texto)
    ajustes = _ajustes(tmp_path)
    assert ajustes.cta_asistido is cta_a_chatwoot


@pytest.mark.parametrize("texto", ["True", "TRUE", "1", "0", "yes", "si", "on", "whatsapp", "x"])
def test_un_valor_invalido_de_es_whatsapp_hace_fallar_el_arranque(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, texto: str
) -> None:
    monkeypatch.setenv("ES_WHATSAPP", texto)
    with pytest.raises(ValidationError, match="ES_WHATSAPP debe ser true o false"):
        _ajustes(tmp_path)
