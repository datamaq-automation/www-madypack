"""CTA_MODO y MAIL_WHATSAPP_CONSULTAS (#477): por defecto original y apagado; inválido falla."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from cotizaciones.infrastructure.config import Ajustes


def _ajustes(tmp_path: Path) -> Ajustes:
    base: dict[str, Any] = {
        "entorno": "dev",
        "ruta_base_datos": tmp_path / "datos" / "test.db",
        "ruta_frontend": tmp_path / "frontend",
        "secreto_ip": "secreto-de-prueba-de-sesenta-caracteres-aaaaaaaaaaaaaaaaaaaaaa",
    }
    return Ajustes(_env_file=None, **base)  # type: ignore[call-arg]


def test_por_defecto_es_original_y_sin_entrega_por_correo(tmp_path: Path) -> None:
    ajustes = _ajustes(tmp_path)
    assert ajustes.cta_modo == "original"
    assert ajustes.mail_whatsapp_consultas is False


def test_filtro_se_lee_del_entorno(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CTA_MODO", "filtro")
    monkeypatch.setenv("MAIL_WHATSAPP_CONSULTAS", "true")
    ajustes = _ajustes(tmp_path)
    assert ajustes.cta_modo == "filtro" and ajustes.mail_whatsapp_consultas is True


def test_un_modo_invalido_hace_fallar_el_arranque(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CTA_MODO", "whatsapp")
    with pytest.raises(ValidationError):
        _ajustes(tmp_path)
