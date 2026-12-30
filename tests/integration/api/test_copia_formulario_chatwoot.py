# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/api/test_copia_formulario_chatwoot.py
"""La cotización del formulario se copia a Chatwoot solo con CHATWOOT_COPIAR_FORMULARIO=true."""

from __future__ import annotations

import json
import urllib.request
from functools import partial
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError
from src.adapters.asistente.gateways.chatwoot_http import ChatwootHttpGateway
from src.infrastructure.composicion import asistente
from src.infrastructure.settings.config import Ajustes

from tests.integration.api.test_rutas import JSON, _ajustes, _cliente, _envio, _filas
from tests.unit.application.fakes import CorreoEnMemoria


@pytest.fixture
def llamadas(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Las llamadas que saldrían hacia Chatwoot: la URL y el cuerpo de cada una."""
    salidas: list[str] = []

    def transporte(req: urllib.request.Request, timeout: float) -> tuple[int, bytes]:
        cuerpo = req.data if isinstance(req.data, bytes) else b""
        salidas.append(f"{req.full_url} {cuerpo.decode('utf-8', 'replace')}")
        return 200, json.dumps({"source_id": "contacto-1", "id": 7}).encode("utf-8")

    monkeypatch.setattr(
        asistente, "ChatwootHttpGateway", partial(ChatwootHttpGateway, transporte=transporte)
    )
    return salidas


def _con_chatwoot(tmp_path: Path, **cambios: Any) -> Ajustes:
    return _ajustes(
        tmp_path,
        chatwoot_url="https://chat.ejemplo.test",
        chatwoot_inbox_id="bandeja-1",
        mail_habilitado=True,
        mail_remitente="web@ejemplo.test",
        mail_destino="ventas@ejemplo.test",
        mail_respuestas="ventas@ejemplo.test",
        smtp_host="smtp.ejemplo.test",
        **cambios,
    )


@pytest.mark.parametrize("es_whatsapp", ["true", "false"])
@pytest.mark.parametrize("ajuste", [{}, {"CHATWOOT_COPIAR_FORMULARIO": "false"}])
def test_apagado_no_sale_nada_y_la_cotizacion_se_registra_y_se_avisa(
    tmp_path: Path, llamadas: list[str], es_whatsapp: str, ajuste: dict[str, str]
) -> None:
    correo = CorreoEnMemoria()
    ajustes = _con_chatwoot(tmp_path, ES_WHATSAPP=es_whatsapp, **ajuste)
    cliente, _, _ = _cliente(tmp_path, ajustes=ajustes, correo=correo)

    assert _envio(cliente, headers=JSON).status_code == 200

    assert llamadas == []
    assert len(_filas(ajustes)) == 1
    assert [m.destinatario for m in correo.enviados] == ["ventas@ejemplo.test"]


@pytest.mark.parametrize("es_whatsapp", ["true", "false"])
def test_encendido_copia_el_formulario(
    tmp_path: Path, llamadas: list[str], es_whatsapp: str
) -> None:
    ajustes = _con_chatwoot(tmp_path, ES_WHATSAPP=es_whatsapp, CHATWOOT_COPIAR_FORMULARIO="true")
    cliente, _, _ = _cliente(tmp_path, ajustes=ajustes, correo=CorreoEnMemoria())

    assert _envio(cliente, headers=JSON).status_code == 200

    assert any("ana@ejemplo.test" in llamada for llamada in llamadas)
    assert any("Nueva cotizaci" in llamada for llamada in llamadas)


@pytest.mark.parametrize("valor", ["1", "yes", "True", "si"])
def test_un_valor_invalido_no_deja_arrancar(tmp_path: Path, valor: str) -> None:
    with pytest.raises(ValidationError, match="CHATWOOT_COPIAR_FORMULARIO debe ser true o false"):
        _ajustes(tmp_path, CHATWOOT_COPIAR_FORMULARIO=valor)


def test_vacio_es_apagado(tmp_path: Path) -> None:
    assert _ajustes(tmp_path, CHATWOOT_COPIAR_FORMULARIO="").chatwoot_copiar_formulario is False
