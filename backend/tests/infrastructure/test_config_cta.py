"""CTA_FILTRO (booleano) y MAIL_WHATSAPP_CONSULTAS (#477): por defecto false; inválido falla."""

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


def test_por_defecto_es_false_y_sin_entrega_por_correo(tmp_path: Path) -> None:
    ajustes = _ajustes(tmp_path)
    assert ajustes.cta_filtro is False
    assert ajustes.mail_whatsapp_consultas is False


@pytest.mark.parametrize(("texto", "esperado"), [("true", True), ("false", False), ("", False)])
def test_cta_filtro_se_lee_del_entorno(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, texto: str, esperado: bool
) -> None:
    monkeypatch.setenv("CTA_FILTRO", texto)
    monkeypatch.setenv("MAIL_WHATSAPP_CONSULTAS", "true")
    ajustes = _ajustes(tmp_path)
    assert ajustes.cta_filtro is esperado and ajustes.mail_whatsapp_consultas is True


@pytest.mark.parametrize("texto", ["True", "TRUE", "1", "0", "yes", "si", "on", "filtro", "x"])
def test_un_valor_invalido_hace_fallar_el_arranque(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, texto: str
) -> None:
    monkeypatch.setenv("CTA_FILTRO", texto)
    with pytest.raises(ValidationError):
        _ajustes(tmp_path)
