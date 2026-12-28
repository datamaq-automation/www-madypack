# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/tools/test_datos_sinteticos_generador.py
"""Generador de cotizaciones sintéticas: ficticias, esquema previo y migración verificada."""

import sqlite3
from pathlib import Path

import pytest
from tools.datos_sinteticos import VERSION_DE_PRUEBA, main


def _filas(ruta: Path) -> list[sqlite3.Row]:
    con = sqlite3.connect(ruta)
    con.row_factory = sqlite3.Row
    try:
        return con.execute("SELECT * FROM cotizaciones ORDER BY id").fetchall()
    finally:
        con.close()


def _columnas(ruta: Path) -> set[str]:
    with sqlite3.connect(ruta) as con:
        return {fila[1] for fila in con.execute("PRAGMA table_info(cotizaciones)")}


def test_genera_n_cotizaciones_ficticias(tmp_path: Path) -> None:
    ruta = tmp_path / "staging.db"
    assert main(["generar", "--ruta", str(ruta), "--n", "30", "--semilla", "7"]) == 0
    filas = _filas(ruta)
    assert len(filas) == 30
    assert all(f["email"].endswith("@ejemplo.test") for f in filas)
    assert all(f["nombre"].startswith("Persona Ficticia ") for f in filas)
    assert all(f["celular"].startswith("+54 11 0000-") for f in filas)


def test_las_cotizaciones_son_reproducibles_con_la_misma_semilla(tmp_path: Path) -> None:
    a, b = tmp_path / "a.db", tmp_path / "b.db"
    main(["generar", "--ruta", str(a), "--n", "12", "--semilla", "3"])
    main(["generar", "--ruta", str(b), "--n", "12", "--semilla", "3"])
    assert [f["email"] for f in _filas(a)] == [f["email"] for f in _filas(b)]
    assert [f["valor_estimado"] for f in _filas(a)] == [f["valor_estimado"] for f in _filas(b)]


def test_hay_cotizaciones_vencidas_para_la_retencion(tmp_path: Path) -> None:
    ruta = tmp_path / "staging.db"
    main(["generar", "--ruta", str(ruta), "--n", "40", "--meses", "18"])
    vencidas = [
        f for f in _filas(ruta) if f["retencion_hasta"] and f["retencion_hasta"] < "2026-11-30"
    ]
    assert vencidas, "tiene que haber cotizaciones ya vencidas para probar la retención"


def test_el_esquema_previo_no_tiene_la_columna_version(tmp_path: Path) -> None:
    ruta = tmp_path / "previo.db"
    assert main(["generar", "--ruta", str(ruta), "--n", "5", "--esquema-previo"]) == 0
    assert "version_precios" not in _columnas(ruta)


def test_la_migracion_deja_las_filas_viejas_sin_version_y_las_nuevas_la_guardan(
    tmp_path: Path,
) -> None:
    ruta = tmp_path / "previo.db"
    main(["generar", "--ruta", str(ruta), "--n", "6", "--esquema-previo"])
    assert main(["verificar", "--ruta", str(ruta), "--con-version", "4"]) == 0
    assert "version_precios" in _columnas(ruta)
    filas = _filas(ruta)
    viejas, nuevas = filas[:6], filas[6:]
    assert all(f["version_precios"] == "" for f in viejas)
    assert all(f["version_precios"] == VERSION_DE_PRUEBA for f in nuevas)
    assert len(nuevas) == 4


def test_no_sobrescribe_una_base_existente(tmp_path: Path) -> None:
    ruta = tmp_path / "x.db"
    ruta.write_bytes(b"")
    with pytest.raises(SystemExit):
        main(["generar", "--ruta", str(ruta), "--n", "2"])


def test_verificar_sin_base_falla(tmp_path: Path) -> None:
    with pytest.raises(SystemExit):
        main(["verificar", "--ruta", str(tmp_path / "no.db")])
