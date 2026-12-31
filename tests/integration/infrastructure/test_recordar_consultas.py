# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/infrastructure/test_recordar_consultas.py
"""Recordatorio de consultas sin marcar (#556). Datos ficticios."""

from __future__ import annotations

import sqlite3
from contextlib import closing
from datetime import UTC, date, datetime
from pathlib import Path

import pytest
from pydantic import SecretStr, ValidationError
from src.domain.cotizaciones.entities import Mensaje, vence_respuesta
from src.domain.cotizaciones.exceptions import ErrorDeEnvio
from src.infrastructure.cli.recordar_consultas import ejecutar_recordatorios
from src.infrastructure.settings.config import Ajustes
from src.infrastructure.sqlite.repositories.sqlite import RepositorioSQLite

from tests.unit.application.fakes import RelojFijo

# Jueves 22/10/2026 a las 12:00 UTC.
JUEVES = datetime(2026, 10, 22, 12, 0, tzinfo=UTC)


class _Correo:
    def __init__(self, falla: bool = False) -> None:
        self.enviados: list[Mensaje] = []
        self._falla = falla

    def enviar(self, mensaje: Mensaje) -> None:
        if self._falla:
            raise ErrorDeEnvio("conexion")
        self.enviados.append(mensaje)


def _ajustes(ruta: Path, **cambios: object) -> Ajustes:
    datos: dict[str, object] = {
        "entorno": "dev",
        "ruta_base_datos": ruta,
        "asistente_url_sitio": "https://sitio.ejemplo.test",
        "seguimiento_secreto": SecretStr("s" * 40),
        "recordatorio_desde": "2026-10-20",
        "mail_destino": "ventas@ejemplo.test",
    }
    return Ajustes(_env_file=None, **(datos | cambios))  # type: ignore[call-arg, arg-type]


def _base(ruta: Path, *consultas: tuple[int, datetime, str]) -> None:
    RepositorioSQLite(ruta)
    with closing(sqlite3.connect(ruta)) as con, con:
        columnas = con.execute("PRAGMA table_info(cotizaciones)").fetchall()
        obligatorias = {
            c[1]: 1 if "INT" in c[2].upper() else "x" for c in columnas if c[3] and c[4] is None
        }
        for id_, creada, estado in consultas:
            valores = obligatorias | {
                "id": id_,
                "clave": f"c{id_}",
                "creada_en": creada.isoformat(),
                "estado_comercial": estado,
                "estado_mail": "enviado",
                "estado_confirmacion": "no_aplica",
                "nombre": "Persona Ficticia",
            }
            con.execute(
                f"INSERT INTO cotizaciones ({', '.join(valores)}) "
                f"VALUES ({', '.join('?' * len(valores))})",
                tuple(valores.values()),
            )


def _reloj(dias: int) -> RelojFijo:
    reloj = RelojFijo(JUEVES)
    reloj.avanzar(dias * 86_400)
    return reloj


def test_un_solo_correo_con_las_vencidas_y_cada_una_una_vez(tmp_path: Path) -> None:
    ruta, correo = tmp_path / "b.db", _Correo()
    _base(ruta, (1, JUEVES, "nueva"), (2, JUEVES, "contactada"), (3, JUEVES, "nueva"))
    _, texto = ejecutar_recordatorios(_ajustes(ruta), True, correo, _reloj(1))
    ejecutar_recordatorios(_ajustes(ruta), True, correo, _reloj(2))
    assert texto == "Recordatorio: 2 consultas avisadas, 0 sin enviar."
    (mensaje,) = correo.enviados
    assert mensaje.destinatario == "ventas@ejemplo.test" and mensaje.responder_a == ""
    assert mensaje.asunto == "Recordatorio: consultas sin marcar (2)"
    assert "N.º 1 · 22/10/2026" in mensaje.texto and "N.º 3 ·" in mensaje.texto
    assert "N.º 2" not in mensaje.texto and "Si ya respondiste alguna" in mensaje.texto
    assert "https://sitio.ejemplo.test/api/consultas/3/respondida?v=" in mensaje.texto
    assert "Ficticia" not in mensaje.texto + mensaje.asunto


def test_antes_del_plazo_simulando_o_antes_de_la_fecha_no_manda(tmp_path: Path) -> None:
    ruta, correo = tmp_path / "b.db", _Correo()
    _base(ruta, (1, JUEVES, "nueva"), (2, datetime(2026, 10, 19, 12, tzinfo=UTC), "nueva"))
    ejecutar_recordatorios(_ajustes(ruta), True, correo, _reloj(0))
    assert "1 consultas" in ejecutar_recordatorios(_ajustes(ruta), False, None, _reloj(1))[1]
    assert correo.enviados == []


def test_el_tope_limita_los_renglones_y_si_falla_no_se_anota(tmp_path: Path) -> None:
    ruta, correo = tmp_path / "b.db", _Correo()
    _base(ruta, *((i, JUEVES, "nueva") for i in range(1, 6)))
    ajustes = _ajustes(ruta, recordatorio_tope=2)
    assert ejecutar_recordatorios(ajustes, True, _Correo(falla=True), _reloj(1))[0] == 1
    ejecutar_recordatorios(ajustes, True, correo, _reloj(1))
    ejecutar_recordatorios(ajustes, True, correo, _reloj(2))
    primero, segundo = (m.texto for m in correo.enviados)
    assert "N.º 1 ·" in primero and "N.º 3 ·" not in primero and "Hay 3 más" in primero
    assert "N.º 3 ·" in segundo and "N.º 1 ·" not in segundo


@pytest.mark.parametrize(
    "falta", ["seguimiento_secreto", "asistente_url_sitio", "recordatorio_desde"]
)
def test_sin_configuracion_no_hace_nada(tmp_path: Path, falta: str) -> None:
    vacio = SecretStr("") if falta == "seguimiento_secreto" else ""
    ajustes = _ajustes(tmp_path / "b.db", **{falta: vacio})
    assert ejecutar_recordatorios(ajustes, True, _Correo()) == (
        0,
        "Recordatorios apagados: no se hizo nada.",
    )
    assert not (tmp_path / "b.db").exists()


def test_el_plazo_salta_fines_de_semana_y_feriados() -> None:
    viernes = datetime(2026, 10, 23, 9, tzinfo=UTC)
    assert vence_respuesta(viernes, 1, frozenset()).date() == date(2026, 10, 26)
    assert vence_respuesta(viernes, 1, frozenset({date(2026, 10, 26)})).date() == date(2026, 10, 27)
    assert vence_respuesta(viernes, 2, frozenset()).date() == date(2026, 10, 27)


def test_una_fecha_mal_escrita_no_arranca(tmp_path: Path) -> None:
    with pytest.raises(ValidationError):
        _ajustes(tmp_path / "b.db", recordatorio_feriados="26/10/2026")


@pytest.mark.parametrize("desde", [",", "2026-01-01,2026-02-02", "ayer"])
def test_la_fecha_de_activacion_es_una_sola(tmp_path: Path, desde: str) -> None:
    with pytest.raises(ValidationError):
        _ajustes(tmp_path / "b.db", recordatorio_desde=desde)
