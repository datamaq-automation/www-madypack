# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/infrastructure/test_suprimir.py
"""Supresión a pedido: borra por e-mail, deja constancia sin datos personales, datos en tmp_path."""

from __future__ import annotations

import sqlite3
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import pytest
from src.domain.asistente.entities import Conversacion
from src.domain.asistente.value_objects import MensajeOperador
from src.infrastructure.cli import suprimir
from src.infrastructure.sqlite.repositories.asistente import RepositorioConversacionesSQLite
from src.infrastructure.sqlite.repositories.chatwoot import (
    AlmacenEstadosBotSQLite,
    EstadoChatwootSQLite,
)
from src.infrastructure.sqlite.repositories.sqlite import RepositorioSQLite

from tests.integration.adapters.test_sqlite import _registro

AHORA = datetime(2026, 11, 28, 12, 0, tzinfo=UTC)
EMAIL = "ana@ejemplo.test"


def _base(ruta: Path, emails: dict[str, str]) -> None:
    repo = RepositorioSQLite(ruta, plazo_datos_meses=12)
    for clave, email in emails.items():
        base = _registro(clave)
        repo.guardar_si_nueva(replace(base, cotizacion=replace(base.cotizacion, email=email)))


def _claves(ruta: Path) -> list[str]:
    con = sqlite3.connect(ruta)
    try:
        return [f[0] for f in con.execute("SELECT clave FROM cotizaciones ORDER BY id")]
    finally:
        con.close()


def test_borra_todas_las_de_la_persona_sin_distinguir_mayusculas(tmp_path: Path) -> None:
    ruta = tmp_path / "madypack.db"
    _base(ruta, {"a": EMAIL, "b": " ANA@Ejemplo.test ", "c": "otra@ejemplo.test"})

    r = suprimir.suprimir_persona(ruta, EMAIL, AHORA, False, tmp_path / "sin-respaldos")

    assert r.cotizaciones == 2
    assert _claves(ruta) == ["c"]


def test_simular_cuenta_y_no_toca_nada(tmp_path: Path) -> None:
    ruta = tmp_path / "madypack.db"
    _base(ruta, {"a": EMAIL})

    r = suprimir.suprimir_persona(ruta, EMAIL, AHORA, True, tmp_path)

    assert (r.cotizaciones, r.simulado) == (1, True)
    assert _claves(ruta) == ["a"]


def test_la_constancia_no_guarda_datos_personales(tmp_path: Path) -> None:
    ruta = tmp_path / "madypack.db"
    _base(ruta, {"a": EMAIL})
    suprimir.suprimir_persona(ruta, EMAIL, AHORA, False, tmp_path)

    con = sqlite3.connect(ruta)
    filas = con.execute("SELECT suprimida_en, cotizaciones FROM supresiones").fetchall()
    con.close()
    assert filas == [(AHORA.isoformat(), 1)]
    assert EMAIL.encode() not in ruta.read_bytes()


def test_sin_coincidencias_no_crea_constancia(tmp_path: Path) -> None:
    ruta = tmp_path / "madypack.db"
    _base(ruta, {"a": "otra@ejemplo.test"})
    r = suprimir.suprimir_persona(ruta, EMAIL, AHORA, False, tmp_path)
    assert r.cotizaciones == 0
    con = sqlite3.connect(ruta)
    tablas = {f[0] for f in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    con.close()
    assert "supresiones" not in tablas


def test_cuenta_los_respaldos_que_pueden_conservar_la_fila(tmp_path: Path) -> None:
    ruta = tmp_path / "madypack.db"
    _base(ruta, {"a": EMAIL})
    respaldos = tmp_path / "respaldos"
    respaldos.mkdir()
    (respaldos / "madypack-20260101-030000.db").write_bytes(b"x")
    (respaldos / "otro.txt").write_bytes(b"x")
    r = suprimir.suprimir_persona(ruta, EMAIL, AHORA, True, respaldos)
    assert r.respaldos_con_copia == 1


def test_main_no_imprime_el_email(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    ruta = tmp_path / "madypack.db"
    _base(ruta, {"a": EMAIL})
    codigo = suprimir.main(
        ["--email", EMAIL, "--db", str(ruta), "--respaldos", str(tmp_path), "--confirmar"]
    )
    salida = capsys.readouterr().out
    assert codigo == 0
    assert "borradas: 1" in salida
    assert EMAIL not in salida


def test_main_con_base_inexistente_falla(tmp_path: Path) -> None:
    assert suprimir.main(["--email", EMAIL, "--db", str(tmp_path / "no.db")]) == 1


def _conversacion(ruta: Path, sesion: str, remota: str) -> None:
    """Una conversación ficticia completa: asistente, vínculo, mensaje de operador y bot."""
    RepositorioConversacionesSQLite(ruta, lambda momento: momento).guardar(
        sesion, Conversacion(), AHORA
    )
    estado = EstadoChatwootSQLite(ruta)
    estado.vincular(sesion, remota, f"fuente-{remota}")
    estado.encolar(sesion, MensajeOperador(f"m-{remota}", sesion, "Hola"))
    AlmacenEstadosBotSQLite(ruta).guardar(remota, {"estado": "inicio"})


def _filas(ruta: Path) -> dict[str, int]:
    con = sqlite3.connect(ruta)
    try:
        return {
            tabla: con.execute(f"SELECT COUNT(*) FROM {tabla}").fetchone()[0]
            for tabla in (
                "asistente_conversaciones",
                "asistente_chatwoot_vinculos",
                "asistente_chatwoot_entrantes",
                "asistente_bot_estados",
            )
        }
    finally:
        con.close()


def test_borra_la_copia_vinculada_a_la_cotizacion_y_no_la_ajena(tmp_path: Path) -> None:
    ruta = tmp_path / "madypack.db"
    _base(ruta, {"a": EMAIL, "b": "otra@ejemplo.test"})
    _conversacion(ruta, "form-1", "501")
    _conversacion(ruta, "form-2", "502")

    r = suprimir.suprimir_persona(ruta, EMAIL, AHORA, False, tmp_path)

    assert (r.cotizaciones, r.asistente, r.conversaciones_chatwoot) == (1, 4, ("501",))
    assert set(_filas(ruta).values()) == {1}
    assert EstadoChatwootSQLite(ruta).remota_de("form-2") == "502"


@pytest.mark.parametrize("clave", ["sesion-ficticia", "601"])
def test_borra_la_conversacion_indicada_por_cualquiera_de_sus_ids(
    tmp_path: Path, clave: str
) -> None:
    ruta = tmp_path / "madypack.db"
    _base(ruta, {"a": "otra@ejemplo.test"})
    _conversacion(ruta, "sesion-ficticia", "601")
    _conversacion(ruta, "sesion-ajena", "602")

    r = suprimir.suprimir_persona(ruta, EMAIL, AHORA, False, tmp_path, [clave])

    assert (r.cotizaciones, r.asistente) == (0, 4)
    assert set(_filas(ruta).values()) == {1}
    con = sqlite3.connect(ruta)
    assert con.execute("SELECT cotizaciones, asistente FROM supresiones").fetchall() == [(0, 4)]
    con.close()


def test_agrega_la_columna_a_una_constancia_anterior(tmp_path: Path) -> None:
    ruta = tmp_path / "madypack.db"
    _base(ruta, {"a": EMAIL})
    con = sqlite3.connect(ruta)
    with con:
        con.execute(
            "CREATE TABLE supresiones (id INTEGER PRIMARY KEY AUTOINCREMENT, "
            "suprimida_en TEXT NOT NULL, cotizaciones INTEGER NOT NULL)"
        )
        con.execute("INSERT INTO supresiones (suprimida_en, cotizaciones) VALUES ('antes', 3)")

    suprimir.suprimir_persona(ruta, EMAIL, AHORA, False, tmp_path)

    filas = con.execute("SELECT cotizaciones, asistente FROM supresiones ORDER BY id").fetchall()
    con.close()
    assert filas == [(3, 0), (1, 0)]


@pytest.mark.parametrize("modo", [[], ["--simular"]])
def test_main_sin_confirmar_no_borra_y_avisa_de_chatwoot(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], modo: list[str]
) -> None:
    ruta = tmp_path / "madypack.db"
    _base(ruta, {"a": EMAIL})
    _conversacion(ruta, "form-1", "501")

    assert suprimir.main(["--email", EMAIL, "--db", str(ruta), *modo]) == 0

    salida = capsys.readouterr().out
    assert "filas del asistente se borrarían: 4" in salida
    assert "falta a mano: en Chatwoot" in salida
    assert "vinculadas: 501" in salida
    assert "--confirmar" in salida
    assert EMAIL not in salida
    assert _claves(ruta) == ["a"]
    assert set(_filas(ruta).values()) == {1}


def test_main_rechaza_simular_y_confirmar_juntos(tmp_path: Path) -> None:
    with pytest.raises(SystemExit):
        suprimir.main(["--email", EMAIL, "--simular", "--confirmar"])


def _con_datos(ruta: Path, **filas: tuple[str, str, str]) -> None:
    """Cotizaciones con (e-mail, celular, comentarios), numeradas desde 1."""
    repo = RepositorioSQLite(ruta, plazo_datos_meses=12)
    for clave, (email, celular, comentarios) in filas.items():
        base = _registro(clave)
        cot = replace(base.cotizacion, email=email, celular=celular, comentarios=comentarios)
        repo.guardar_si_nueva(replace(base, cotizacion=cot))


@pytest.mark.parametrize(
    "datos",
    [
        [],
        ["--email", ""],
        ["--email", "  "],
        ["--email", "@"],
        ["--celular", ""],
        ["--celular", "15-1234"],
        ["--conversacion", " "],
    ],
)
def test_un_dato_vacio_o_incompleto_se_rechaza_y_no_borra_las_que_no_tienen_email(
    tmp_path: Path, datos: list[str]
) -> None:
    ruta = tmp_path / "madypack.db"
    _con_datos(ruta, a=("", "", ""), b=("", "", ""))
    with pytest.raises(SystemExit) as salida:
        suprimir.main([*datos, "--confirmar", "--db", str(ruta)])
    assert salida.value.code == 2
    assert _claves(ruta) == ["a", "b"]


def test_la_funcion_tampoco_acepta_todo_vacio_ni_toma_vacio_como_email(tmp_path: Path) -> None:
    ruta = tmp_path / "madypack.db"
    _con_datos(ruta, a=("", "", ""), b=("", "", ""))
    with pytest.raises(ValueError, match="falta un dato"):
        suprimir.suprimir_persona(ruta, " ", AHORA, False, tmp_path)
    r = suprimir.suprimir_persona(ruta, "", AHORA, False, tmp_path, cotizaciones=[1])
    assert (r.cotizaciones, _claves(ruta)) == (1, ["b"])


def test_borra_por_numero_y_avisa_los_que_no_existen(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    ruta = tmp_path / "madypack.db"
    _con_datos(ruta, a=("", "", ""), b=("", "", ""), c=(EMAIL, "", ""))
    numeros = ["--cotizacion", "2", "--cotizacion", "99"]
    assert suprimir.main([*numeros, "--confirmar", "--db", str(ruta)]) == 0
    assert _claves(ruta) == ["a", "c"]
    salida = capsys.readouterr().out
    assert "cotizaciones borradas: 1" in salida and "no existen: cotizaciones 99" in salida


def test_por_celular_solo_muestra_los_numeros(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    ruta = tmp_path / "madypack.db"
    _con_datos(
        ruta,
        a=("", "+54 9 11 5555-0123", ""),
        b=("", "011 15 5555 0123", ""),
        c=("", "11 5555-0124", ""),
        d=("", "", ""),
    )
    assert suprimir.main(["--celular", "1155550123", "--confirmar", "--db", str(ruta)]) == 0
    assert _claves(ruta) == ["a", "b", "c", "d"]
    salida = capsys.readouterr().out
    assert "no se tocan: cotizaciones 1, 2\n" in salida
    assert "5555" not in salida


def test_avisa_si_el_email_figura_en_el_texto_de_otra(tmp_path: Path) -> None:
    ruta = tmp_path / "madypack.db"
    _con_datos(
        ruta,
        a=(EMAIL, "", ""),
        b=("trabajo@ejemplo.test", "", "Otro e-mail: Ana@ejemplo.test."),
        c=("", "", "juana@ejemplo.test y ana@ejemplo.testigo"),
    )
    r = suprimir.suprimir_persona(ruta, EMAIL, AHORA, False, tmp_path)
    assert (r.cotizaciones, r.a_revisar, _claves(ruta)) == (1, (2,), ["b", "c"])
