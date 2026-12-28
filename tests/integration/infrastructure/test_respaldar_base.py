# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/infrastructure/test_respaldar_base.py
from __future__ import annotations

import hashlib
import os
import shutil
import sqlite3
import stat
import subprocess
import threading
from datetime import UTC, datetime
from pathlib import Path

import pytest
import src.infrastructure.cli.respaldar_base as cli
from src.application.cotizaciones.use_cases.registrar_cotizacion import (
    Entrada,
    Politica,
    RegistrarCotizacionUseCase,
)
from src.infrastructure.cli.respaldar_base import (
    ErrorDeCifrado,
    cifrar,
    conservar_ultimos,
    respaldar,
)
from src.infrastructure.sqlite.repositories.sqlite import RepositorioSQLite

from tests.unit.application.fakes import RelojFijo, hash_ip_de_prueba
from tests.unit.catalogo.vigente import CATALOGO

AHORA = datetime(2026, 10, 22, 15, 4, 5, tzinfo=UTC)
EMAIL = "respaldo-ficticio@ejemplo.test"


def _base_con_cotizaciones(ruta: Path, n: int) -> None:
    repo = RepositorioSQLite(ruta)
    politica = Politica(1000, 0, 600, False, True, "d@ejemplo.test", "r@ejemplo.test", "v")
    caso = RegistrarCotizacionUseCase(
        repo, None, RelojFijo(), hash_ip_de_prueba, politica, catalogo=CATALOGO
    )
    for i in range(n):
        datos = {
            "nombre": "Ana Ficticia",
            "email": f"p{i}@ejemplo.test",
            "bolsas[0][cantidad]": "2000",
            "t": "5000",
        }
        caso.execute(Entrada(datos, "203.0.113.1", 5000))


def test_respaldo_consistente_con_los_mismos_datos(tmp_path: Path) -> None:
    origen = tmp_path / "origen.db"
    _base_con_cotizaciones(origen, 3)
    ruta, cotizaciones = respaldar(origen, tmp_path / "respaldos", AHORA)
    assert cotizaciones == 3
    with sqlite3.connect(ruta) as con:
        assert con.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert con.execute("SELECT COUNT(*) FROM cotizaciones").fetchone()[0] == 3


def test_la_copia_queda_en_modo_delete_aunque_la_base_sea_wal(tmp_path: Path) -> None:
    origen = tmp_path / "origen.db"
    _base_con_cotizaciones(origen, 3)
    assert sqlite3.connect(origen).execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    ruta, _ = respaldar(origen, tmp_path / "respaldos", AHORA)
    # Encabezado de la copia: bytes 18 y 19 en 1 (modo legacy/DELETE), no 2 (WAL).
    assert ruta.read_bytes()[18:20] == b"\x01\x01"
    # Sin archivos laterales: la copia se abre sin crear -wal ni -shm.
    with sqlite3.connect(ruta) as con:
        assert con.execute("PRAGMA journal_mode").fetchone()[0] == "delete"
        assert con.execute("SELECT COUNT(*) FROM cotizaciones").fetchone()[0] == 3
    assert sorted(p.name for p in ruta.parent.iterdir()) == sorted(
        [ruta.name, f"{ruta.name}.sha256"]
    )


def test_nombre_con_fecha_y_permisos_600(tmp_path: Path) -> None:
    origen = tmp_path / "origen.db"
    _base_con_cotizaciones(origen, 1)
    ruta, _ = respaldar(origen, tmp_path / "respaldos", AHORA)
    assert ruta.name == "madypack-20261022-150405.db"
    assert stat.S_IMODE(os.stat(ruta).st_mode) == 0o600
    # Sin temporales a medio escribir: solo el respaldo y su .sha256.
    assert sorted(p.name for p in ruta.parent.iterdir()) == sorted(
        [ruta.name, f"{ruta.name}.sha256"]
    )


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
    caso = RegistrarCotizacionUseCase(
        repo, None, RelojFijo(), hash_ip_de_prueba, politica, catalogo=CATALOGO
    )
    parar = threading.Event()

    def escribir() -> None:
        i = 0
        while not parar.is_set():
            caso.execute(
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
    quedan = sorted(p.name for p in destino.iterdir() if p.suffix == ".db")
    assert len(quedan) == 3
    assert quedan[:2] == ["madypack-20260104-030000.db", "madypack-20260105-030000.db"]
    assert quedan[2].startswith("madypack-2026") and quedan[2] > "madypack-20260105"
    # Solo el respaldo nuevo trae .sha256; los de prueba no lo tenían y no se crean aquí.
    assert sorted(p.name for p in destino.iterdir()) == sorted([*quedan, f"{quedan[2]}.sha256"])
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


# --- Copia cifrada con age (para sacar del servidor) -------------------------------------------


def _age_falso(carpeta: Path, cuerpo: str) -> str:
    """Programa de mentira que ocupa el lugar de age. Imita `age -R DESTINATARIOS ARCHIVO`."""
    ruta = carpeta / "age-falso"
    ruta.write_text("#!/bin/sh\n" + cuerpo, encoding="utf-8")
    ruta.chmod(0o755)
    return str(ruta)


_AGE_FALSO_OK = '[ "$1" = "-R" ] && [ -f "$2" ] || exit 2\nprintf "CIFRADO-FALSO\\n"\ncat "$3"\n'


def _preparar_cifrado(tmp_path: Path) -> tuple[Path, Path, Path]:
    """Devuelve (respaldo sin cifrar, archivo de destinatarios, carpeta de cifrados)."""
    origen = tmp_path / "origen.db"
    _base_con_cotizaciones(origen, 2)
    respaldo, _ = respaldar(origen, tmp_path / "respaldos", AHORA)
    destinatarios = tmp_path / "destinatarios.pub"
    destinatarios.write_text("age1ficticia\n", encoding="utf-8")
    cifrados = tmp_path / "cifrados"
    cifrados.mkdir()
    return respaldo, destinatarios, cifrados


@pytest.mark.skipif(
    shutil.which("age") is None or shutil.which("age-keygen") is None,
    reason="age no está instalado en esta máquina",
)
def test_cifrado_real_se_descifra_con_la_clave_privada(tmp_path: Path) -> None:
    identidad = tmp_path / "identidad.txt"
    subprocess.run(["age-keygen", "-o", str(identidad)], check=True, capture_output=True)
    publica = subprocess.run(
        ["age-keygen", "-y", str(identidad)], check=True, capture_output=True, text=True
    ).stdout
    destinatarios = tmp_path / "destinatarios.pub"
    destinatarios.write_text(publica, encoding="utf-8")
    origen = tmp_path / "origen.db"
    _base_con_cotizaciones(origen, 3)
    respaldo, _ = respaldar(origen, tmp_path / "respaldos", AHORA)
    cifrados = tmp_path / "cifrados"
    cifrados.mkdir()

    cifrada = cifrar(respaldo, destinatarios, cifrados)

    assert cifrada.name == "madypack-20261022-150405.db.age"
    assert stat.S_IMODE(os.stat(cifrada).st_mode) == 0o640
    assert sorted(p.name for p in cifrados.iterdir()) == sorted(
        [cifrada.name, f"{cifrada.name}.sha256"]
    )
    # Lo que sale del servidor no deja leer ni un dato personal.
    assert b"p0@ejemplo.test" not in cifrada.read_bytes()
    assert b"SQLite format 3" not in cifrada.read_bytes()
    # Y con la clave privada se recupera una base íntegra con los mismos datos.
    restaurada = tmp_path / "restaurada.db"
    subprocess.run(
        ["age", "-d", "-i", str(identidad), "-o", str(restaurada), str(cifrada)],
        check=True,
        capture_output=True,
    )
    with sqlite3.connect(restaurada) as con:
        assert con.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert con.execute("SELECT COUNT(*) FROM cotizaciones").fetchone()[0] == 3


def test_cifrar_publica_con_nombre_y_permisos_y_sin_temporales(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    respaldo, destinatarios, cifrados = _preparar_cifrado(tmp_path)
    monkeypatch.setattr(cli, "COMANDO_AGE", _age_falso(tmp_path, _AGE_FALSO_OK))
    cifrada = cifrar(respaldo, destinatarios, cifrados)
    assert cifrada == cifrados / f"{respaldo.name}.age"
    assert stat.S_IMODE(os.stat(cifrada).st_mode) == 0o640
    assert cifrada.read_bytes().startswith(b"CIFRADO-FALSO\n")
    assert sorted(p.name for p in cifrados.iterdir()) == sorted(
        [cifrada.name, f"{cifrada.name}.sha256"]
    )


def test_cifrar_si_age_falla_no_deja_nada_y_el_mensaje_no_trae_datos(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    respaldo, destinatarios, cifrados = _preparar_cifrado(tmp_path)
    monkeypatch.setattr(
        cli, "COMANDO_AGE", _age_falso(tmp_path, 'echo "age: destinatario invalido" >&2\nexit 1\n')
    )
    with pytest.raises(ErrorDeCifrado, match="código 1: age: destinatario invalido"):
        cifrar(respaldo, destinatarios, cifrados)
    assert list(cifrados.iterdir()) == []


def test_cifrar_si_age_no_produce_salida_falla(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    respaldo, destinatarios, cifrados = _preparar_cifrado(tmp_path)
    monkeypatch.setattr(cli, "COMANDO_AGE", _age_falso(tmp_path, "exit 0\n"))
    with pytest.raises(ErrorDeCifrado, match="no produjo salida"):
        cifrar(respaldo, destinatarios, cifrados)
    assert list(cifrados.iterdir()) == []


def test_cifrar_si_age_no_esta_instalado_avisa(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    respaldo, destinatarios, cifrados = _preparar_cifrado(tmp_path)
    monkeypatch.setattr(cli, "COMANDO_AGE", str(tmp_path / "no-existe"))
    with pytest.raises(ErrorDeCifrado, match="no se encontró el programa age"):
        cifrar(respaldo, destinatarios, cifrados)
    assert list(cifrados.iterdir()) == []


def test_cifrar_si_age_se_cuelga_corta_por_plazo(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    respaldo, destinatarios, cifrados = _preparar_cifrado(tmp_path)
    monkeypatch.setattr(cli, "COMANDO_AGE", _age_falso(tmp_path, "exec sleep 5\n"))
    monkeypatch.setattr(cli, "_PLAZO_CIFRADO_SEGUNDOS", 0.3)
    with pytest.raises(ErrorDeCifrado, match="tardó demasiado"):
        cifrar(respaldo, destinatarios, cifrados)
    assert list(cifrados.iterdir()) == []


def test_cifrar_exige_destinatarios_y_carpeta_existentes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    respaldo, destinatarios, cifrados = _preparar_cifrado(tmp_path)
    monkeypatch.setattr(cli, "COMANDO_AGE", _age_falso(tmp_path, _AGE_FALSO_OK))
    with pytest.raises(ErrorDeCifrado, match="clave pública"):
        cifrar(respaldo, tmp_path / "no-existe.pub", cifrados)
    with pytest.raises(ErrorDeCifrado, match="carpeta de copias cifradas"):
        cifrar(respaldo, destinatarios, tmp_path / "no-existe")
    # No se inventa la carpeta: sus permisos los define quien instala.
    assert not (tmp_path / "no-existe").exists()


def test_cifrar_no_pisa_una_copia_cifrada_existente(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    respaldo, destinatarios, cifrados = _preparar_cifrado(tmp_path)
    monkeypatch.setattr(cli, "COMANDO_AGE", _age_falso(tmp_path, _AGE_FALSO_OK))
    existente = cifrados / f"{respaldo.name}.age"
    existente.write_bytes(b"anterior")
    with pytest.raises(ErrorDeCifrado, match="ya existe"):
        cifrar(respaldo, destinatarios, cifrados)
    assert existente.read_bytes() == b"anterior"
    assert [p.name for p in cifrados.iterdir()] == [existente.name]


def test_conservar_poda_copias_cifradas_con_su_propio_patron(tmp_path: Path) -> None:
    ajenos = ["madypack-20261001-030000.db", "notas.txt", "madypack-20261001-030000.db.age.bak"]
    nombres = [f"madypack-202610{dia:02d}-030000.db.age" for dia in range(2, 8)]
    _crear_respaldos(tmp_path, [*ajenos, *nombres])
    assert conservar_ultimos(tmp_path, 4, cli._NOMBRE_CIFRADO) == 2
    assert sorted(p.name for p in tmp_path.iterdir()) == sorted([*ajenos, *nombres[2:]])


def _ajustes_con_base(monkeypatch: pytest.MonkeyPatch, origen: Path) -> None:
    class _Ajustes:
        ruta_base_datos = origen

    monkeypatch.setattr(cli, "cargar_ajustes", lambda: _Ajustes())


def test_main_con_cifrado_guarda_las_dos_copias_y_poda_ambas_carpetas(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    origen = tmp_path / "origen.db"
    _base_con_cotizaciones(origen, 1)
    _ajustes_con_base(monkeypatch, origen)
    monkeypatch.setattr(cli, "COMANDO_AGE", _age_falso(tmp_path, _AGE_FALSO_OK))
    destino, cifrados = tmp_path / "respaldos", tmp_path / "cifrados"
    cifrados.mkdir()
    _crear_respaldos(destino, [f"madypack-202601{d:02d}-030000.db" for d in range(1, 4)])
    _crear_respaldos(cifrados, [f"madypack-202601{d:02d}-030000.db.age" for d in range(1, 4)])
    destinatarios = tmp_path / "destinatarios.pub"
    destinatarios.write_text("age1ficticia\n", encoding="utf-8")

    argumentos = ["--destino", str(destino), "--cifrar-para", str(destinatarios)]
    argumentos += ["--destino-cifrado", str(cifrados), "--conservar", "2"]
    assert cli.main(argumentos) == 0

    sin_cifrar = sorted(p.name for p in destino.iterdir() if p.suffix == ".db")
    cifradas = sorted(p.name for p in cifrados.iterdir() if p.name.endswith(".db.age"))
    assert len(sin_cifrar) == 2 and len(cifradas) == 2
    # Cada copia cifrada corresponde a un respaldo sin cifrar que sigue existiendo.
    assert [n.removesuffix(".age") for n in cifradas] == sin_cifrar
    nuevo = destino / sin_cifrar[-1]
    assert stat.S_IMODE(os.stat(nuevo).st_mode) == 0o600
    salida = capsys.readouterr()
    assert "Copia cifrada:" in salida.out and "Copias cifradas viejas borradas: 2" in salida.out
    assert "p0@ejemplo.test" not in salida.out + salida.err


def test_main_si_falla_el_cifrado_sale_con_1_conserva_el_respaldo_y_no_poda(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    origen = tmp_path / "origen.db"
    _base_con_cotizaciones(origen, 1)
    _ajustes_con_base(monkeypatch, origen)
    monkeypatch.setattr(cli, "COMANDO_AGE", _age_falso(tmp_path, "exit 1\n"))
    destino, cifrados = tmp_path / "respaldos", tmp_path / "cifrados"
    cifrados.mkdir()
    viejos = [f"madypack-202601{d:02d}-030000.db" for d in range(1, 4)]
    viejos_cifrados = [f"{n}.age" for n in viejos]
    _crear_respaldos(destino, viejos)
    _crear_respaldos(cifrados, viejos_cifrados)
    destinatarios = tmp_path / "destinatarios.pub"
    destinatarios.write_text("age1ficticia\n", encoding="utf-8")

    argumentos = ["--destino", str(destino), "--cifrar-para", str(destinatarios)]
    argumentos += ["--destino-cifrado", str(cifrados), "--conservar", "1"]
    assert cli.main(argumentos) == 1

    # El respaldo sin cifrar nuevo está hecho, no se borró nada y no quedó copia cifrada nueva.
    assert len([p for p in destino.iterdir() if p.suffix == ".db"]) == len(viejos) + 1
    assert sorted(p.name for p in cifrados.iterdir()) == viejos_cifrados
    error = capsys.readouterr().err
    assert "No se pudo cifrar el respaldo" in error and "sí se hizo" in error


def test_main_exige_las_dos_opciones_de_cifrado_juntas(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    origen = tmp_path / "origen.db"
    _base_con_cotizaciones(origen, 1)
    _ajustes_con_base(monkeypatch, origen)
    solo_destinatarios = ["--destino", str(tmp_path / "r"), "--cifrar-para", str(tmp_path / "k")]
    with pytest.raises(SystemExit):
        cli.main(solo_destinatarios)
    solo_carpeta = ["--destino", str(tmp_path / "r"), "--destino-cifrado", str(tmp_path)]
    with pytest.raises(SystemExit):
        cli.main(solo_carpeta)
    # Ninguna de las dos hizo un respaldo a medias.
    assert not (tmp_path / "r").exists()


def test_el_sha256_del_respaldo_coincide_con_el_archivo_y_sirve_para_sha256sum(
    tmp_path: Path,
) -> None:
    origen = tmp_path / "origen.db"
    _base_con_cotizaciones(origen, 2)
    ruta, _ = respaldar(origen, tmp_path / "respaldos", AHORA)
    sha = ruta.with_name(f"{ruta.name}.sha256")
    assert (
        sha.read_text(encoding="utf-8")
        == f"{hashlib.sha256(ruta.read_bytes()).hexdigest()}  {ruta.name}\n"
    )
    assert stat.S_IMODE(os.stat(sha).st_mode) == 0o600


def test_conservar_borra_el_sha256_junto_con_su_respaldo(tmp_path: Path) -> None:
    nombres = [f"madypack-202601{dia:02d}-030000.db" for dia in range(1, 5)]
    _crear_respaldos(tmp_path, nombres)
    for nombre in nombres:
        (tmp_path / f"{nombre}.sha256").write_text("x  y\n", encoding="utf-8")
    assert cli.conservar_ultimos(tmp_path, 2) == 2
    assert sorted(p.name for p in tmp_path.iterdir()) == sorted(
        [*nombres[2:], *(f"{n}.sha256" for n in nombres[2:])]
    )


# --- Solo cifrado: no queda copia en claro (decisión D9, 06/12/2026) ----------------------------


def _clave_de_prueba(tmp_path: Path) -> tuple[Path, Path]:
    """(identidad privada, archivo con la clave pública) de una clave age de prueba."""
    identidad = tmp_path / "identidad.txt"
    subprocess.run(["age-keygen", "-o", str(identidad)], check=True, capture_output=True)
    publica = subprocess.run(
        ["age-keygen", "-y", str(identidad)], check=True, capture_output=True, text=True
    ).stdout
    destinatarios = tmp_path / "destinatarios.pub"
    destinatarios.write_text(publica, encoding="utf-8")
    return identidad, destinatarios


_SIN_AGE = pytest.mark.skipif(
    shutil.which("age") is None or shutil.which("age-keygen") is None,
    reason="age no está instalado en esta máquina",
)


@_SIN_AGE
def test_solo_cifrado_no_deja_db_en_claro_y_descifra_al_mismo_sha256(tmp_path: Path) -> None:
    identidad, destinatarios = _clave_de_prueba(tmp_path)
    origen = tmp_path / "origen.db"
    _base_con_cotizaciones(origen, 3)
    destino = tmp_path / "respaldos"

    cifradas, cotizaciones, sha_claro = cli.respaldar_solo_cifrado(
        origen, destinatarios, [destino], AHORA
    )

    assert cotizaciones == 3
    assert [p.name for p in cifradas] == ["madypack-20261022-150405.db.age"]
    # En --destino solo hay el .age y su .sha256: ningún .db en claro ni temporales.
    assert sorted(p.name for p in destino.iterdir()) == [
        "madypack-20261022-150405.db.age",
        "madypack-20261022-150405.db.age.sha256",
    ]
    assert b"SQLite format 3" not in cifradas[0].read_bytes()
    restaurada = tmp_path / "restaurada.db"
    subprocess.run(
        ["age", "-d", "-i", str(identidad), "-o", str(restaurada), str(cifradas[0])],
        check=True,
        capture_output=True,
    )
    assert hashlib.sha256(restaurada.read_bytes()).hexdigest() == sha_claro
    with sqlite3.connect(restaurada) as con:
        assert con.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert con.execute("SELECT COUNT(*) FROM cotizaciones").fetchone()[0] == 3


@_SIN_AGE
def test_solo_cifrado_el_programa_deja_solo_age_poda_y_no_toca_el_comportamiento_por_defecto(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _, destinatarios = _clave_de_prueba(tmp_path)
    origen = tmp_path / "origen.db"
    _base_con_cotizaciones(origen, 1)
    monkeypatch.setattr(cli, "cargar_ajustes", lambda: type("A", (), {"ruta_base_datos": origen})())
    destino, copias = tmp_path / "respaldos", tmp_path / "copias"
    copias.mkdir()
    for dia in ("20261001", "20261002"):  # copias viejas: --conservar 1 las poda
        for carpeta in (destino, copias):
            carpeta.mkdir(exist_ok=True)
            (carpeta / f"madypack-{dia}-010101.db.age").write_bytes(b"x")
    argumentos = [
        "--destino", str(destino), "--conservar", "1", "--cifrar-para", str(destinatarios),
        "--destino-cifrado", str(copias), "--solo-cifrado",
    ]  # fmt: skip
    assert cli.main(argumentos) == 0
    salida = capsys.readouterr().out
    assert "sin copia en claro" in salida and "SHA-256 del claro: " in salida
    for carpeta in (destino, copias):
        nombres = sorted(p.name for p in carpeta.iterdir())
        assert not [n for n in nombres if n.endswith(".db")], nombres
        assert [n for n in nombres if n.endswith(".db.age")] == [
            n for n in nombres if n.endswith(".db.age")
        ][-1:]
        assert len([n for n in nombres if n.endswith(".db.age")]) == 1


def test_solo_cifrado_sin_clave_publica_falla_antes_de_respaldar(tmp_path: Path) -> None:
    origen = tmp_path / "origen.db"
    _base_con_cotizaciones(origen, 1)
    with pytest.raises(ErrorDeCifrado, match="clave pública"):
        cli.respaldar_solo_cifrado(origen, tmp_path / "no-existe.pub", [tmp_path / "r"], AHORA)
    assert not (tmp_path / "r").exists()


def test_solo_cifrado_si_age_falla_no_queda_ningun_respaldo_en_claro(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    origen = tmp_path / "origen.db"
    _base_con_cotizaciones(origen, 1)
    destinatarios = tmp_path / "destinatarios.pub"
    destinatarios.write_text("age1ficticia\n", encoding="utf-8")
    monkeypatch.setattr(cli, "COMANDO_AGE", _age_falso(tmp_path, "echo falla >&2\nexit 1\n"))
    destino = tmp_path / "respaldos"
    monkeypatch.setattr(cli, "cargar_ajustes", lambda: type("A", (), {"ruta_base_datos": origen})())
    codigo = cli.main(
        ["--destino", str(destino), "--cifrar-para", str(destinatarios), "--solo-cifrado"]
    )
    assert codigo == 1
    assert list(destino.iterdir()) == []


def test_solo_cifrado_necesita_la_clave_y_sin_el_flag_todo_sigue_igual(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit):
        cli.main(["--solo-cifrado"])
    origen = tmp_path / "origen.db"
    _base_con_cotizaciones(origen, 1)
    monkeypatch.setattr(cli, "cargar_ajustes", lambda: type("A", (), {"ruta_base_datos": origen})())
    assert cli.main(["--destino", str(tmp_path / "r")]) == 0
    assert [p.suffix for p in (tmp_path / "r").iterdir() if p.suffix == ".db"] == [".db"]
    assert "SHA-256" not in capsys.readouterr().out


@_SIN_AGE
def test_lo_que_deja_solo_cifrado_se_restaura_con_verificar_respaldo(tmp_path: Path) -> None:
    from src.infrastructure.cli.verificar_respaldo import verificar

    identidad, destinatarios = _clave_de_prueba(tmp_path)
    origen = tmp_path / "origen.db"
    _base_con_cotizaciones(origen, 2)
    cifradas, _, _ = cli.respaldar_solo_cifrado(origen, destinatarios, [tmp_path / "r"], AHORA)
    informe = verificar(cifradas[0], identidad, None, None, AHORA)
    assert informe.correcto and informe.filas == 2 and informe.integridad == "ok"
