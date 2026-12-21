# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/infrastructure/test_reenviar_main.py
"""Pruebas de main() y de los errores de argumentos de reenviar_pendientes (CLI)."""

from __future__ import annotations

from pathlib import Path

import pytest
import src.infrastructure.cli.reenviar_pendientes as cli
from src.infrastructure.settings.config import Ajustes

from tests.integration.infrastructure.test_reenviar_cli import _ajustes, _pendiente, _smtp


def _con_ajustes(monkeypatch: pytest.MonkeyPatch, ajustes: Ajustes) -> None:
    monkeypatch.setattr(cli, "cargar_ajustes", lambda: ajustes)


def test_lote_cero_es_uso_incorrecto(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["--lote", "0"]) == 2
    assert "--lote debe ser >= 1" in capsys.readouterr().err


def test_pausa_negativa_es_uso_incorrecto(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["--pausa", "-1"]) == 2
    assert "--pausa debe ser >= 0" in capsys.readouterr().err


def test_argumento_no_numerico_lo_rechaza_argparse() -> None:
    with pytest.raises(SystemExit) as info:
        cli.main(["--lote", "muchos"])
    assert info.value.code == 2


def test_opcion_desconocida_la_rechaza_argparse() -> None:
    with pytest.raises(SystemExit) as info:
        cli.main(["--no-existe"])
    assert info.value.code == 2


def test_simulacion_por_defecto_sale_0_y_no_envia(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    ajustes = _ajustes(tmp_path, habilitado=True)
    _pendiente(ajustes)
    _con_ajustes(monkeypatch, ajustes)
    assert cli.main([]) == 0
    salida = capsys.readouterr().out
    assert "Modo simulación" in salida and "No se envió nada" in salida


def test_confirmar_sin_mail_habilitado_sale_2(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    ajustes = _ajustes(tmp_path, habilitado=False)
    _pendiente(ajustes)
    _con_ajustes(monkeypatch, ajustes)
    assert cli.main(["--confirmar"]) == 2
    assert "MAIL_HABILITADO=false" in capsys.readouterr().err


def test_confirmar_envia_y_sale_0(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    ajustes = _ajustes(tmp_path, habilitado=True)
    _pendiente(ajustes)
    _con_ajustes(monkeypatch, ajustes)
    correo, conexion = _smtp([])
    monkeypatch.setattr(cli, "construir_correo", lambda _ajustes: correo)
    assert cli.main(["--confirmar", "--pausa", "0", "--lote", "5"]) == 0
    assert len(conexion.enviados) == 2
    assert "enviados" in capsys.readouterr().out


def test_fallo_del_smtp_sale_1(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    ajustes = _ajustes(tmp_path, habilitado=True)
    _pendiente(ajustes)
    _con_ajustes(monkeypatch, ajustes)
    correo, _ = _smtp([], falla=OSError("sin red"))
    monkeypatch.setattr(cli, "construir_correo", lambda _ajustes: correo)
    assert cli.main(["--confirmar", "--pausa", "0"]) == 1
    assert "fallidos" in capsys.readouterr().out


def test_sin_correo_configurado_sale_2(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    ajustes = _ajustes(tmp_path, habilitado=True)
    _pendiente(ajustes)
    monkeypatch.setattr(cli, "construir_correo", lambda _ajustes: None)
    codigo, texto = cli.ejecutar_reenvio(ajustes, True, 50, 0, pausar=lambda s: None)
    assert codigo == 2
    assert texto == "No hay correo configurado."
