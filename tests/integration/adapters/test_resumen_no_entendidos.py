# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/adapters/test_resumen_no_entendidos.py
"""Pruebas del CLI resumen_no_entendidos y lectura en SQLite."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from src.application.asistente.dtos.no_entendidos import ResumirNoEntendidosRequest
from src.application.asistente.use_cases.resumen_no_entendidos import ResumirNoEntendidosUseCase
from src.infrastructure.cli.resumen_no_entendidos import main
from src.infrastructure.sqlite.repositories.asistente import RepositorioConversacionesSQLite


def test_agrupar_no_entendidos_junta_similares_y_ordena() -> None:
    textos = [
        "hacen envios a mendoza por expreso",
        "envios a mendoza por transporte",
        "hacen envios a mendoza por expreso",
        "venden cajas de carton corrugado",
    ]
    grupos = (
        ResumirNoEntendidosUseCase()
        .execute(ResumirNoEntendidosRequest(textos=tuple(textos), umbral=0.35))
        .grupos
    )
    assert len(grupos) == 2
    assert grupos[0].total == 3
    assert grupos[0].representante == "hacen envios a mendoza por expreso"
    assert grupos[1].total == 1


def test_agrupar_no_entendidos_valido_y_vacio() -> None:
    assert ResumirNoEntendidosUseCase().execute(ResumirNoEntendidosRequest(textos=())).grupos == ()
    with pytest.raises(ValueError):
        ResumirNoEntendidosRequest(textos=("hola",), umbral=1.5)


def test_cli_resumen_no_entendidos_lee_sqlite_y_emite_json(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    ruta = tmp_path / "asistente.db"
    repo = RepositorioConversacionesSQLite(ruta, lambda m: m)
    ahora = datetime(2026, 12, 21, 12, 0, tzinfo=UTC)
    repo.registrar_no_entendido("consulta por bolsas laminadas", ahora)
    repo.registrar_no_entendido("consulta por bolsas laminadas", ahora)
    repo.registrar_no_entendido("necesito cajas de carton", ahora)

    rc = main(["--db", str(ruta), "--umbral", "0.4", "--json"])
    assert rc == 0
    salida = json.loads(capsys.readouterr().out)
    assert salida[0]["total"] == 2
    assert salida[0]["representante"] == "consulta por bolsas laminadas"


def test_cli_resumen_no_entendidos_vacio_y_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    ruta = tmp_path / "vacia.db"
    RepositorioConversacionesSQLite(ruta, lambda m: m)
    assert main(["--db", str(ruta)]) == 0
    assert "Sin mensajes" in capsys.readouterr().out
    assert main(["--db", str(ruta), "--umbral", "2.0"]) == 1


def test_cli_resumen_no_entendidos_metodo_kmeans(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    ruta = tmp_path / "km.db"
    repo = RepositorioConversacionesSQLite(ruta, lambda m: m)
    ahora = datetime(2026, 12, 21, 12, 0, tzinfo=UTC)
    repo.registrar_no_entendido("envios a cordoba", ahora)
    repo.registrar_no_entendido("envios a mendoza", ahora)
    repo.registrar_no_entendido("cajas de carton", ahora)
    assert main(["--db", str(ruta), "--metodo", "kmeans", "--k", "2", "--json"]) == 0
    salida = json.loads(capsys.readouterr().out)
    assert len(salida) == 2
