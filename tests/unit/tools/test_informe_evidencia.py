# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/tools/test_informe_evidencia.py
"""Informe de evidencia: solo lectura, sin datos personales, datos en tmp_path."""

from __future__ import annotations

import json
import os
import shutil
from datetime import UTC, datetime
from pathlib import Path

import pytest
from src.infrastructure.settings.config import RAIZ_REPO
from src.infrastructure.sqlite.repositories.sqlite import RepositorioSQLite
from tools import informe_evidencia as ie

from tests.integration.adapters.test_sqlite import _registro

AHORA = datetime(2026, 11, 28, 12, 0, tzinfo=UTC)
RAIZ = RAIZ_REPO


def test_las_cabeceras_de_la_plantilla_real_estan_declaradas() -> None:
    texto = "\n".join(ie.seccion_cabeceras(RAIZ))
    assert "AUSENTE" not in texto
    assert texto.count("declarada") == len(ie.CABECERAS)


def test_una_cabecera_que_falta_se_marca_ausente(tmp_path: Path) -> None:
    (tmp_path / "deploy").mkdir()
    (tmp_path / ie.VHOST).write_text('Header always set X-Frame-Options "SAMEORIGIN"\n')
    texto = "\n".join(ie.seccion_cabeceras(tmp_path))
    assert "X-Frame-Options: declarada" in texto
    assert "Referrer-Policy: AUSENTE" in texto


def test_dependencias_dan_la_huella_y_no_corren_pip_audit_sin_pedirlo() -> None:
    texto = "\n".join(ie.seccion_dependencias(RAIZ, False))
    assert "requirements.txt: sha256 `" in texto
    assert "no solicitado" in texto


def test_base_informa_permisos_y_retencion_sin_datos_personales(tmp_path: Path) -> None:
    ruta = tmp_path / "datos" / "madypack.db"
    RepositorioSQLite(ruta).guardar_si_nueva(_registro("fp:1"))
    texto = "\n".join(ie.seccion_base(ruta, 12, AHORA))
    assert "permisos de la base: 600" in texto
    assert "0 cotizaciones vencidas" in texto
    assert "ejemplo.test" not in texto


def test_base_con_permisos_abiertos_se_ve(tmp_path: Path) -> None:
    ruta = tmp_path / "datos" / "madypack.db"
    RepositorioSQLite(ruta)
    os.chmod(ruta, 0o644)
    assert "permisos de la base: 644" in "\n".join(ie.seccion_base(ruta, 12, AHORA))


def test_respaldo_al_dia_y_vencido(tmp_path: Path) -> None:
    archivo = tmp_path / "ultimo-respaldo.json"
    archivo.write_text(json.dumps({"version": 1, "respaldo_utc": "2026-11-28T03:30:00Z"}))
    assert "al día" in "\n".join(ie.seccion_respaldo(archivo, AHORA))
    archivo.write_text(json.dumps({"version": 1, "respaldo_utc": "2026-11-26T03:30:00Z"}))
    assert "VENCIDO" in "\n".join(ie.seccion_respaldo(archivo, AHORA))


def test_respaldo_ausente_o_roto_es_sin_dato(tmp_path: Path) -> None:
    assert "sin dato" in "\n".join(ie.seccion_respaldo(tmp_path / "no.json", AHORA))
    roto = tmp_path / "roto.json"
    roto.write_text("{")
    assert "sin dato" in "\n".join(ie.seccion_respaldo(roto, AHORA))


def test_main_escribe_el_informe(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    # Sin .env ni variables: el informe no puede depender de la configuración de la app.
    monkeypatch.setenv("ENTORNO", "prod")
    monkeypatch.delenv("SECRETO_IP", raising=False)
    salida = tmp_path / "informe.md"
    assert ie.main(["--salida", str(salida), "--ahora", AHORA.isoformat()]) == 0
    texto = salida.read_text()
    assert texto.startswith("# Informe de evidencia técnica")
    assert "## 1. Versión" in texto
    assert "informe escrito" in capsys.readouterr().out


def test_sin_pip_audit_no_inventa_resultado(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(shutil, "which", lambda _nombre: None)
    assert ie.auditar().startswith("no ejecutado")


def test_main_con_base_usa_el_plazo_indicado_sin_leer_la_configuracion(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ENTORNO", "prod")
    monkeypatch.delenv("SECRETO_IP", raising=False)
    ruta = tmp_path / "datos" / "madypack.db"
    RepositorioSQLite(ruta).guardar_si_nueva(_registro("fp:1"))
    salida = tmp_path / "informe.md"
    args = ["--db", str(ruta), "--plazo-meses", "6", "--salida", str(salida)]
    assert ie.main([*args, "--ahora", AHORA.isoformat()]) == 0
    assert "retención simulada (6 meses)" in salida.read_text()


def test_el_informe_no_se_guarda_dentro_del_repo(capsys: pytest.CaptureFixture[str]) -> None:
    dentro = RAIZ_REPO / "informe-de-prueba.md"
    assert ie.main(["--salida", str(dentro), "--ahora", AHORA.isoformat()]) == 2
    assert not dentro.exists()
    assert "fuera de git" in capsys.readouterr().err
