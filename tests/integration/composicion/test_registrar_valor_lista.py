# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/composicion/test_registrar_valor_lista.py
"""Alta de valores de la lista v2 (#289): en seco, --aplicar, claves y límites. Ficticios."""

import io
import sqlite3
from datetime import date, datetime

import pytest
from src.application.precios.use_cases.valores_de_lista import (
    CLAVE_MANIJAS,
    CLAVE_MARGEN,
    CLAVE_MARGEN_PISO,
    CLAVE_MARGEN_TECHO,
    MARGEN_TOPE,
    bases_del_catalogo,
    clave_base,
    claves_de_lista,
)
from src.domain.precios.value_objects import MARGEN_MAXIMO
from src.infrastructure.cli.registrar_valor_lista import main
from src.infrastructure.mysql.repositories.repositorio_valores_memoria import (
    RepositorioDeValoresEnMemoria,
)
from src.infrastructure.mysql.repositories.repositorio_valores_sql import (
    RepositorioDeValoresSQL,
    esquema_valores,
)

from tests.unit.catalogo.vigente import CATALOGO

DESDE = "2026-12-01"


def _main(repositorio: object, clave: str, valor: str, *extra: str, desde: str = DESDE) -> int:
    argv = ["--clave", clave, "--desde", desde, "--por", "prueba", *extra]
    return main(argv, repositorio=repositorio, entrada=io.StringIO(valor + "\n"))  # type: ignore[arg-type]


def test_las_claves_son_las_que_lee_la_lista() -> None:
    assert len(claves_de_lista(CATALOGO)) == len(list(bases_del_catalogo(CATALOGO))) + 5
    assert clave_base(*next(bases_del_catalogo(CATALOGO))) in claves_de_lista(CATALOGO)


def test_el_tope_del_margen_es_el_mismo_que_usa_el_calculo() -> None:
    assert MARGEN_TOPE == MARGEN_MAXIMO


def test_en_seco_no_escribe_y_no_muestra_el_valor(capsys: pytest.CaptureFixture[str]) -> None:
    repositorio = RepositorioDeValoresEnMemoria()
    assert _main(repositorio, CLAVE_MANIJAS, "3.75") == 0
    assert repositorio.historial(CLAVE_MANIJAS) == []
    salida = capsys.readouterr().out
    assert "en seco" in salida and CLAVE_MANIJAS in salida and "3.75" not in salida


def test_con_aplicar_registra_con_auditoria_y_cierra_el_anterior() -> None:
    repositorio = RepositorioDeValoresEnMemoria()
    assert _main(repositorio, CLAVE_MANIJAS, "3", "--aplicar") == 0
    assert _main(repositorio, CLAVE_MANIJAS, "4", "--aplicar", desde="2027-01-01") == 0
    anterior, nuevo = repositorio.historial(CLAVE_MANIJAS)
    assert anterior.hasta == date(2027, 1, 1) and nuevo.hasta is None
    assert nuevo.contenido == "4" and nuevo.registrado_por == "prueba"


def test_registra_en_la_base_sql() -> None:
    con = sqlite3.connect(":memory:")

    def ejecutar(sql: str) -> None:
        con.execute(sql)

    esquema_valores(ejecutar)
    repositorio = RepositorioDeValoresSQL(con, marcador="?")
    assert _main(repositorio, CLAVE_MANIJAS, "3", "--aplicar") == 0
    assert repositorio.vigente(CLAVE_MANIJAS, date(2026, 12, 2)) is not None


@pytest.mark.parametrize(
    ("clave", "valor", "motivo"),
    [
        ("lista/otra", "1", "no es una clave"),
        (CLAVE_MANIJAS, "tres", "no es un número"),
        (CLAVE_MANIJAS, "-1", "no negativo"),
        (CLAVE_MARGEN, "0.31", "entre 0 y 0.30"),
    ],
)
def test_rechaza_sin_mostrar_el_valor(
    clave: str, valor: str, motivo: str, capsys: pytest.CaptureFixture[str]
) -> None:
    repositorio = RepositorioDeValoresEnMemoria()
    assert _main(repositorio, clave, valor, "--aplicar") == 1
    error = capsys.readouterr().err
    assert motivo in error and f"'{clave}'" in error and valor not in error.split("'")[2]
    assert repositorio.historial(clave) == []


def test_no_cambia_el_pasado() -> None:
    repositorio = RepositorioDeValoresEnMemoria()
    assert _main(repositorio, CLAVE_MANIJAS, "3", "--aplicar") == 0
    assert _main(repositorio, CLAVE_MANIJAS, "4", "--aplicar", desde="2026-11-01") == 1


def test_el_piso_no_puede_superar_al_techo() -> None:
    repositorio = RepositorioDeValoresEnMemoria()
    repositorio.registrar(
        CLAVE_MARGEN_TECHO, "0.2", date(2026, 11, 1), "prueba", datetime(2026, 11, 1)
    )
    assert _main(repositorio, CLAVE_MARGEN_PISO, "0.25", "--aplicar") == 1
    assert _main(repositorio, CLAVE_MARGEN_PISO, "0.1", "--aplicar") == 0


def test_sin_quien_registra_corta() -> None:
    argv = ["--clave", CLAVE_MANIJAS, "--desde", DESDE, "--por", " "]
    assert main(argv, repositorio=RepositorioDeValoresEnMemoria(), entrada=io.StringIO("3")) == 2


def test_sin_configuracion_de_mysql_corta_con_codigo_2(monkeypatch: pytest.MonkeyPatch) -> None:
    for variable in ("MADY_MYSQL_OPCIONES", "MADY_MYSQL_HOST", "MADY_MYSQL_CLAVE"):
        monkeypatch.delenv(variable, raising=False)
    argv = ["--clave", CLAVE_MANIJAS, "--desde", DESDE, "--por", "prueba"]
    assert main(argv, entrada=io.StringIO("3")) == 2
