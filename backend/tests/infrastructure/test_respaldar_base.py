from __future__ import annotations

import os
import sqlite3
import stat
import threading
from datetime import UTC, datetime
from pathlib import Path

import pytest

import cotizaciones.infrastructure.respaldar_base as cli
from cotizaciones.adapters.persistencia.sqlite import RepositorioSQLite
from cotizaciones.application.registrar_cotizacion import Entrada, Politica, RegistrarCotizacion
from cotizaciones.infrastructure.respaldar_base import respaldar
from tests.application.fakes import RelojFijo, hash_ip_de_prueba

AHORA = datetime(2026, 10, 22, 15, 4, 5, tzinfo=UTC)
EMAIL = "respaldo-ficticio@ejemplo.test"


def _base_con_cotizaciones(ruta: Path, n: int) -> None:
    repo = RepositorioSQLite(ruta)
    politica = Politica(1000, 0, 600, False, True, "d@ejemplo.test", "r@ejemplo.test", "v")
    caso = RegistrarCotizacion(repo, None, RelojFijo(), hash_ip_de_prueba, politica)
    for i in range(n):
        datos = {
            "nombre": "Ana Ficticia",
            "email": f"p{i}@ejemplo.test",
            "bolsas[0][cantidad]": "2000",
            "t": "5000",
        }
        caso.ejecutar(Entrada(datos, "203.0.113.1", 5000))


def test_respaldo_consistente_con_los_mismos_datos(tmp_path: Path) -> None:
    origen = tmp_path / "origen.db"
    _base_con_cotizaciones(origen, 3)
    ruta, cotizaciones = respaldar(origen, tmp_path / "respaldos", AHORA)
    assert cotizaciones == 3
    with sqlite3.connect(ruta) as con:
        assert con.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert con.execute("SELECT COUNT(*) FROM cotizaciones").fetchone()[0] == 3


def test_nombre_con_fecha_y_permisos_600(tmp_path: Path) -> None:
    origen = tmp_path / "origen.db"
    _base_con_cotizaciones(origen, 1)
    ruta, _ = respaldar(origen, tmp_path / "respaldos", AHORA)
    assert ruta.name == "madypack-20261022-150405.db"
    assert stat.S_IMODE(os.stat(ruta).st_mode) == 0o600
    # Sin temporales a medio escribir.
    assert [p.name for p in ruta.parent.iterdir()] == [ruta.name]


def test_no_pisa_un_respaldo_existente(tmp_path: Path) -> None:
    origen = tmp_path / "origen.db"
    _base_con_cotizaciones(origen, 1)
    destino = tmp_path / "respaldos"
    primero, _ = respaldar(origen, destino, AHORA)
    segundo, _ = respaldar(origen, destino, AHORA)
    assert primero != segundo and primero.exists() and segundo.name.endswith("-2.db")


def test_base_inexistente_falla_sin_crear_nada(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        respaldar(tmp_path / "no-existe.db", tmp_path / "respaldos", AHORA)
    assert not (tmp_path / "respaldos").exists()


def test_respaldo_mientras_se_escribe_es_consistente(tmp_path: Path) -> None:
    origen = tmp_path / "origen.db"
    _base_con_cotizaciones(origen, 2)
    repo = RepositorioSQLite(origen)
    politica = Politica(100000, 0, 600, False, True, "d@ejemplo.test", "r@ejemplo.test", "v")
    caso = RegistrarCotizacion(repo, None, RelojFijo(), hash_ip_de_prueba, politica)
    parar = threading.Event()

    def escribir() -> None:
        i = 0
        while not parar.is_set():
            caso.ejecutar(
                Entrada(
                    {
                        "nombre": "X",
                        "email": f"w{i}@ejemplo.test",
                        "bolsas[0][cantidad]": "2000",
                        "t": "5000",
                    },
                    "203.0.113.2",
                    5000,
                )
            )
            i += 1

    hilo = threading.Thread(target=escribir)
    hilo.start()
    try:
        ruta, cotizaciones = respaldar(origen, tmp_path / "respaldos", AHORA)
    finally:
        parar.set()
        hilo.join(timeout=30)
    assert cotizaciones >= 2
    with sqlite3.connect(ruta) as con:
        assert con.execute("PRAGMA integrity_check").fetchone()[0] == "ok"


def test_salida_no_muestra_datos_personales(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    origen = tmp_path / "origen.db"
    _base_con_cotizaciones(origen, 1)

    class _Ajustes:
        ruta_base_datos = origen

    monkeypatch.setattr(cli, "cargar_ajustes", lambda: _Ajustes())
    assert cli.main(["--destino", str(tmp_path / "respaldos")]) == 0
    salida = capsys.readouterr()
    assert "Respaldo listo" in salida.out
    assert "p0@ejemplo.test" not in salida.out and "p0@ejemplo.test" not in salida.err


def test_main_falla_con_mensaje_si_no_hay_base(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    class _Ajustes:
        ruta_base_datos = tmp_path / "no-existe.db"

    monkeypatch.setattr(cli, "cargar_ajustes", lambda: _Ajustes())
    assert cli.main(["--destino", str(tmp_path / "r")]) == 1
    assert "No se pudo respaldar" in capsys.readouterr().err
