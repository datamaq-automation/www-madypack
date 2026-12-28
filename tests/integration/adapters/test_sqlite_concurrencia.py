# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/adapters/test_sqlite_concurrencia.py
from __future__ import annotations

import sqlite3
import threading
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from src.domain.cotizaciones.entities import Registro
from src.domain.cotizaciones.value_objects import Cotizacion, LineaBolsa
from src.infrastructure.sqlite.models.utiles import _con_reintento_si_bloqueada
from src.infrastructure.sqlite.repositories.sqlite import RepositorioSQLite

AHORA = datetime(2026, 10, 23, 12, 0, tzinfo=UTC)


def _registro(clave: str) -> Registro:
    cot = Cotizacion(
        nombre="Ana Ficticia",
        empresa="",
        email="ana@ejemplo.test",
        celular="",
        bolsas=(LineaBolsa("Kraft marrón", "Con manija", "", "", 1000),),
        comentarios="",
        acepta_promociones=False,
    )
    return Registro(
        cotizacion=cot,
        clave=clave,
        creada_en=AHORA,
        consentimiento_at=AHORA,
        consentimiento_version="v1",
        ip_hash="h",
    )


def test_base_en_modo_wal(tmp_path: Path) -> None:
    RepositorioSQLite(tmp_path / "madypack.db")
    con = sqlite3.connect(tmp_path / "madypack.db")
    try:
        assert con.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    finally:
        con.close()


def test_busy_timeout_explicito_en_cada_conexion(tmp_path: Path) -> None:
    repo = RepositorioSQLite(tmp_path / "madypack.db", espera_ms=2500)
    con = repo._conectar()
    try:
        assert con.execute("PRAGMA busy_timeout").fetchone()[0] == 2500
    finally:
        con.close()


def test_escrituras_concurrentes_no_dan_database_locked(tmp_path: Path) -> None:
    repo = RepositorioSQLite(tmp_path / "madypack.db")
    errores: list[BaseException] = []

    def trabajar(hilo: int) -> None:
        try:
            for n in range(25):
                repo.guardar_si_nueva(_registro(f"h{hilo}-{n}"))
                repo.registrar_intento_y_contar(f"ip{hilo}", AHORA, AHORA - timedelta(hours=1))
        except BaseException as exc:
            errores.append(exc)

    hilos = [threading.Thread(target=trabajar, args=(i,)) for i in range(8)]
    for hilo in hilos:
        hilo.start()
    for hilo in hilos:
        hilo.join()
    assert errores == []
    con = sqlite3.connect(tmp_path / "madypack.db")
    try:
        assert con.execute("SELECT COUNT(*) FROM cotizaciones").fetchone()[0] == 200
    finally:
        con.close()


def test_bloqueo_agotado_sube_error_sin_colgar(tmp_path: Path) -> None:
    ruta = tmp_path / "madypack.db"
    repo = RepositorioSQLite(ruta, espera_ms=50)
    bloqueante = sqlite3.connect(ruta, isolation_level=None)
    bloqueante.execute("BEGIN EXCLUSIVE")
    try:
        inicio = time.monotonic()
        with pytest.raises(sqlite3.OperationalError):
            repo.guardar_si_nueva(_registro("bloqueada"))
        assert time.monotonic() - inicio < 3.0
    finally:
        bloqueante.execute("ROLLBACK")
        bloqueante.close()


class _FalloDeBloqueo:
    def __init__(self, fallos: int, mensaje: str) -> None:
        self.llamadas = 0
        self._fallos = fallos
        self._mensaje = mensaje

    @_con_reintento_si_bloqueada
    def operar(self) -> str:
        self.llamadas += 1
        if self.llamadas <= self._fallos:
            raise sqlite3.OperationalError(self._mensaje)
        return "ok"


def test_reintenta_solo_bloqueos_y_hasta_tres_intentos() -> None:
    cliente = _FalloDeBloqueo(fallos=2, mensaje="database is locked")
    assert cliente.operar() == "ok"
    assert cliente.llamadas == 3


def test_agota_los_tres_intentos_y_sube_el_error() -> None:
    cliente = _FalloDeBloqueo(fallos=10, mensaje="database is locked")
    with pytest.raises(sqlite3.OperationalError):
        cliente.operar()
    assert cliente.llamadas == 3


def test_otro_error_no_se_reintenta() -> None:
    cliente = _FalloDeBloqueo(fallos=10, mensaje="no such table: x")
    with pytest.raises(sqlite3.OperationalError):
        cliente.operar()
    assert cliente.llamadas == 1


def _migrar_tras_barrera(
    ruta: Path, barrera: threading.Barrier, errores: list[BaseException]
) -> None:
    try:
        barrera.wait()
        RepositorioSQLite(ruta)
    except BaseException as exc:
        errores.append(exc)


def test_migracion_concurrente_sobre_base_sin_columnas_nuevas(tmp_path: Path) -> None:
    """Bases anteriores a las columnas de origen: varios workers las migran a la vez.
    Ninguno debe caer con "duplicate column name"; al final cada columna existe una sola vez."""
    columnas_nuevas = ("fuente", "medio", "campana", "pagina_entrada", "gclid")
    for n in range(5):
        ruta = tmp_path / f"anterior{n}.db"
        RepositorioSQLite(ruta)
        con = sqlite3.connect(ruta)
        for columna in columnas_nuevas:
            con.execute(f"ALTER TABLE cotizaciones DROP COLUMN {columna}")
        con.commit()
        con.close()
        errores: list[BaseException] = []
        barrera = threading.Barrier(8)
        hilos = [
            threading.Thread(target=_migrar_tras_barrera, args=(ruta, barrera, errores))
            for _ in range(8)
        ]
        for h in hilos:
            h.start()
        for h in hilos:
            h.join()
        assert errores == [], errores
        con = sqlite3.connect(ruta)
        columnas = [fila[1] for fila in con.execute("PRAGMA table_info(cotizaciones)")]
        con.close()
        for columna in columnas_nuevas:
            assert columnas.count(columna) == 1


def test_inicializacion_concurrente_tolera_carrera(tmp_path: Path) -> None:
    ruta = tmp_path / "concurrente.db"
    errores: list[BaseException] = []

    def instanciar() -> None:
        try:
            repo = RepositorioSQLite(ruta)
            assert repo._ruta == ruta
        except BaseException as exc:
            errores.append(exc)

    hilos = [threading.Thread(target=instanciar) for _ in range(8)]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join()
    assert errores == []
