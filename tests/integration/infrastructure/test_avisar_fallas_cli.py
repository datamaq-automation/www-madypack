# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/infrastructure/test_avisar_fallas_cli.py
"""El comando del aviso de fallas, sin red ni secretos."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from src.adapters.avisos.gateways.red import (
    MonitorLatidoGateway,
    SitiosHttpGateway,
    TelegramMensajeroGateway,
)
from src.domain.avisos.value_objects import Chequeo, Tipo
from src.infrastructure.cli import avisar_fallas


def test_sin_configuracion_sale_con_2_y_nombra_lo_que_falta(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    for variable in (
        "TELEGRAM_TOKEN",
        "TELEGRAM_CHAT_ID",
        "AVISO_PING_URL",
        "AVISO_CARPETA",
        "AVISO_DOMINIOS",
    ):
        monkeypatch.delenv(variable, raising=False)
    assert avisar_fallas.main([]) == 2
    error = capsys.readouterr().err
    assert "AVISO_PING_URL" in error and "AVISO_DOMINIOS" in error
    assert avisar_fallas.main(["--probar"]) == 2


def test_probar_manda_un_solo_mensaje_y_simular_no_manda(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    enviados: list[str] = []
    monkeypatch.setattr(TelegramMensajeroGateway, "enviar", lambda self, t: enviados.append(t))
    monkeypatch.setattr(SitiosHttpGateway, "responde", lambda self, url: True)
    monkeypatch.setenv("TELEGRAM_TOKEN", "t")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "1")
    assert avisar_fallas.main(["--simular"]) == 0
    assert "✅ madypack.com.ar: bien" in capsys.readouterr().out and enviados == []
    assert avisar_fallas.main(["--probar"]) == 0
    assert len(enviados) == 1 and "prueba" in enviados[0]


def test_una_corrida_completa_avisa_guarda_y_late(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    pasos: list[str] = []
    monkeypatch.setattr(TelegramMensajeroGateway, "enviar", lambda self, t: pasos.append("envío"))
    monkeypatch.setattr(MonitorLatidoGateway, "latir", lambda self: pasos.append("latido"))
    monkeypatch.setattr(SitiosHttpGateway, "responde", lambda self, url: True)
    monkeypatch.setattr(avisar_fallas, "CHEQUEOS", avisar_fallas.CHEQUEOS[-1:])
    for variable in ("TELEGRAM_TOKEN", "TELEGRAM_CHAT_ID", "AVISO_PING_URL", "AVISO_DOMINIOS"):
        monkeypatch.setenv(variable, "x")
    monkeypatch.setenv("AVISO_CARPETA", str(tmp_path))
    assert avisar_fallas.main([]) == 0
    assert pasos == ["latido"] and (tmp_path / "marcas.json").exists()
    monkeypatch.setenv("AVISO_CARPETA", str(tmp_path / "no-existe"))
    assert avisar_fallas.main([]) == 1


def test_los_dominios_esperados_llegan_solo_al_chequeo_de_certificados(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    estado = tmp_path / "estado.json"
    ahora = datetime.now(UTC).isoformat()
    datos = {"ultimo_chequeo": ahora, "dominios": {"a.test": {"dias": 90}}}
    estado.write_text(json.dumps(datos), encoding="utf-8")
    chequeo = Chequeo("Certificados", Tipo.CERTIFICADOS, str(estado))
    monkeypatch.setattr(avisar_fallas, "CHEQUEOS", (chequeo,))
    monkeypatch.setenv("AVISO_DOMINIOS", "a.test, b.test")
    assert avisar_fallas.main(["--simular"]) == 0
    assert "b.test: sin dato" in capsys.readouterr().out


def test_una_lista_de_dominios_sin_nombres_es_como_si_faltara(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    for variable in ("TELEGRAM_TOKEN", "TELEGRAM_CHAT_ID", "AVISO_PING_URL", "AVISO_CARPETA"):
        monkeypatch.setenv(variable, "x")
    monkeypatch.setenv("AVISO_DOMINIOS", " , ")
    assert avisar_fallas.main([]) == 2
    assert capsys.readouterr().err.strip().endswith("falta configurar AVISO_DOMINIOS")


def test_el_borrado_de_datos_vencidos_esta_entre_los_chequeos() -> None:
    tareas = [c.origen for c in avisar_fallas.CHEQUEOS if c.tipo is Tipo.TAREA]
    assert tareas == ["madypack-retencion"]
