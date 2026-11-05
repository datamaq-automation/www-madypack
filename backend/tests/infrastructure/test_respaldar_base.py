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
from cotizaciones.infrastructure.respaldar_base import conservar_ultimos, respaldar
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


def _crear_respaldos(carpeta: Path, nombres: list[str]) -> None:
    carpeta.mkdir(parents=True, exist_ok=True)
    for nombre in nombres:
        (carpeta / nombre).write_bytes(b"x")


def test_conservar_deja_solo_los_mas_recientes(tmp_path: Path) -> None:
    nombres = [f"madypack-202610{dia:02d}-030000.db" for dia in range(1, 21)]
    _crear_respaldos(tmp_path, nombres)
    assert conservar_ultimos(tmp_path, 14) == 6
    assert sorted(p.name for p in tmp_path.iterdir()) == nombres[6:]


def test_conservar_ordena_por_fecha_del_nombre_y_no_por_mtime(tmp_path: Path) -> None:
    # Dos respaldos del mismo segundo (-2) y un archivo viejo con mtime nuevo: manda el nombre.
    _crear_respaldos(
        tmp_path,
        [
            "madypack-20261001-030000.db",
            "madypack-20261002-030000.db",
            "madypack-20261002-030000-2.db",
        ],
    )
    os.utime(tmp_path / "madypack-20261001-030000.db", (9_999_999_999, 9_999_999_999))
    assert conservar_ultimos(tmp_path, 2) == 1
    assert sorted(p.name for p in tmp_path.iterdir()) == [
        "madypack-20261002-030000-2.db",
        "madypack-20261002-030000.db",
    ]


def test_conservar_no_toca_archivos_con_otro_nombre(tmp_path: Path) -> None:
    ajenos = [
        "notas.txt",
        "madypack.db",
        "madypack-viejo.db",
        ".madypack-abc.tmp",
        "madypack-20261001-030000.db.bak",
    ]
    _crear_respaldos(
        tmp_path, [*ajenos, "madypack-20261001-030000.db", "madypack-20261002-030000.db"]
    )
    (tmp_path / "subcarpeta").mkdir()
    assert conservar_ultimos(tmp_path, 1) == 1
    assert sorted(p.name for p in tmp_path.iterdir()) == sorted(
        [*ajenos, "madypack-20261002-030000.db", "subcarpeta"]
    )


def test_conservar_no_borra_si_hay_menos_que_el_limite(tmp_path: Path) -> None:
    _crear_respaldos(tmp_path, ["madypack-20261001-030000.db"])
    assert conservar_ultimos(tmp_path, 14) == 0
    assert len(list(tmp_path.iterdir())) == 1


def test_conservar_rechaza_cantidad_menor_a_uno(tmp_path: Path) -> None:
    _crear_respaldos(tmp_path, ["madypack-20261001-030000.db"])
    with pytest.raises(ValueError):
        conservar_ultimos(tmp_path, 0)
    assert len(list(tmp_path.iterdir())) == 1


def test_main_con_conservar_hace_el_respaldo_y_poda(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    origen = tmp_path / "origen.db"
    _base_con_cotizaciones(origen, 1)
    destino = tmp_path / "respaldos"
    _crear_respaldos(destino, [f"madypack-202601{dia:02d}-030000.db" for dia in range(1, 6)])

    class _Ajustes:
        ruta_base_datos = origen

    monkeypatch.setattr(cli, "cargar_ajustes", lambda: _Ajustes())
    assert cli.main(["--destino", str(destino), "--conservar", "3"]) == 0
    quedan = sorted(p.name for p in destino.iterdir())
    assert len(quedan) == 3
    assert quedan[:2] == ["madypack-20260104-030000.db", "madypack-20260105-030000.db"]
    assert quedan[2].startswith("madypack-2026") and quedan[2] > "madypack-20260105"
    salida = capsys.readouterr().out
    assert "Respaldo listo" in salida and "borrados: 3" in salida


def test_main_no_poda_si_el_respaldo_falla(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    destino = tmp_path / "respaldos"
    nombres = [f"madypack-202601{dia:02d}-030000.db" for dia in range(1, 6)]
    _crear_respaldos(destino, nombres)

    class _Ajustes:
        ruta_base_datos = tmp_path / "no-existe.db"

    monkeypatch.setattr(cli, "cargar_ajustes", lambda: _Ajustes())
    assert cli.main(["--destino", str(destino), "--conservar", "1"]) == 1
    assert sorted(p.name for p in destino.iterdir()) == nombres


def test_conservar_cero_es_un_error_de_argumentos(tmp_path: Path) -> None:
    with pytest.raises(SystemExit):
        cli.main(["--destino", str(tmp_path), "--conservar", "0"])
