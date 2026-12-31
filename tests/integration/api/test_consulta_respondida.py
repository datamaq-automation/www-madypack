# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/api/test_consulta_respondida.py
"""Marcar «Ya respondí» con el enlace firmado del correo a ventas (#556). Datos ficticios."""

from __future__ import annotations

import logging
import re
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr
from src.application.cotizaciones.mappers.mensajes import mensaje_madypack
from src.domain.cotizaciones.entities import PLAZO_ENLACE, FirmaRespondida
from src.infrastructure.fastapi.app import crear_app
from src.infrastructure.fastapi.routers.seguimiento import enlace_respondida, montar_seguimiento
from src.infrastructure.settings.config import Ajustes
from src.infrastructure.sqlite.repositories.sqlite import RepositorioSQLite

from tests.unit.application.fakes import RelojFijo
from tests.unit.application.test_mensajes_confirmacion import _registro

SECRETO = "s" * 40
SITIO = "https://sitio.ejemplo.test"


def _ajustes(ruta: Path, secreto: str = SECRETO) -> Ajustes:
    return Ajustes(  # type: ignore[call-arg]
        _env_file=None,
        entorno="dev",
        ruta_base_datos=ruta,
        asistente_url_sitio=SITIO,
        seguimiento_secreto=SecretStr(secreto),
    )


class _Caso:
    def __init__(self, tmp_path: Path, secreto: str = SECRETO) -> None:
        self.ruta, self.reloj = tmp_path / "base.db", RelojFijo()
        RepositorioSQLite(self.ruta)
        with closing(sqlite3.connect(self.ruta)) as con, con:
            columnas = con.execute("PRAGMA table_info(cotizaciones)").fetchall()
            valores = {
                c[1]: 1 if "INT" in c[2].upper() else "x" for c in columnas if c[3] and c[4] is None
            }
            valores |= {
                "id": 7,
                "estado_comercial": "nueva",
                "estado_mail": "pendiente",
                "estado_confirmacion": "pendiente",
            }
            con.execute(
                f"INSERT INTO cotizaciones ({', '.join(valores)}) "
                f"VALUES ({', '.join('?' * len(valores))})",
                tuple(valores.values()),
            )
        self.ajustes = _ajustes(self.ruta, secreto)
        app = FastAPI()
        montar_seguimiento(app, self.ajustes, self.reloj)
        self.cliente = TestClient(app)

    def enlace(self, id_: int = 7) -> str:
        enlace = enlace_respondida(self.ajustes)
        assert enlace is not None
        partes = urlsplit(enlace(id_, self.reloj.ahora()))
        return f"{partes.path}?{partes.query}"

    def estado(self) -> tuple[Any, ...]:
        with closing(sqlite3.connect(self.ruta)) as con:
            fila = con.execute(
                "SELECT estado_comercial, primera_respuesta_en FROM cotizaciones WHERE id = 7"
            ).fetchone()
        return tuple(fila)


def test_abrir_no_marca_y_el_boton_marca_una_sola_vez(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caso = _Caso(tmp_path)
    pagina = caso.cliente.get(caso.enlace())
    assert pagina.status_code == 200 and '<form method="post">' in pagina.text
    assert caso.estado() == ("nueva", None)
    with caplog.at_level(logging.INFO, logger="cotizaciones"):
        assert "quedó marcada" in caso.cliente.post(caso.enlace()).text
        primera = caso.estado()
        caso.reloj.avanzar(86_400)
        assert "quedó marcada" in caso.cliente.post(caso.enlace()).text
    assert primera[0] == "contactada" and primera[1] and caso.estado() == primera
    marcas = [r.getMessage() for r in caplog.records if "marcada" in r.getMessage()]
    assert marcas == ["consulta marcada como respondida por enlace id=7"]


def test_la_pagina_no_se_indexa_ni_carga_nada_de_terceros(tmp_path: Path) -> None:
    caso = _Caso(tmp_path)
    pagina = caso.cliente.get(caso.enlace())
    assert pagina.headers["x-robots-tag"].startswith("noindex")
    assert pagina.headers["referrer-policy"] == "no-referrer"
    assert '<meta name="referrer" content="no-referrer">' in pagina.text
    assert not re.search(r"<script|<link|<img|src=|https?://", pagina.text)


@pytest.mark.parametrize("caso_", ["vencido", "firma", "otra", "inexistente", "vacio", "letras"])
@pytest.mark.parametrize("metodo", ["get", "post"])
def test_lo_que_no_vale_da_la_misma_pagina_y_no_marca(
    tmp_path: Path, caso_: str, metodo: str
) -> None:
    caso = _Caso(tmp_path)
    url = caso.enlace()
    if caso_ == "vencido":
        caso.reloj.avanzar(int(PLAZO_ENLACE.total_seconds()) + 1)
    elif caso_ == "firma":
        url = url[:-1] + ("0" if url[-1] != "0" else "1")
    elif caso_ == "otra":
        url = url.replace("/7/", "/8/")
    elif caso_ == "inexistente":
        url = caso.enlace(99)
    elif caso_ == "vacio":
        url = "/api/consultas/7/respondida"
    else:
        url = "/api/consultas/siete/respondida?v=x&f=ñ"
    pagina = getattr(caso.cliente, metodo)(url)
    assert pagina.status_code == 200 and "no está disponible" in pagina.text
    assert "<form" not in pagina.text and caso.estado() == ("nueva", None)


@pytest.mark.parametrize("secreto", ["", "corto"])
def test_sin_secreto_suficiente_no_hay_ruta_ni_enlace(tmp_path: Path, secreto: str) -> None:
    caso = _Caso(tmp_path, secreto)
    assert enlace_respondida(caso.ajustes) is None
    assert caso.cliente.get("/api/consultas/7/respondida").status_code == 404


def test_la_firma_vale_solo_para_su_consulta_y_su_vencimiento() -> None:
    firma, ahora = FirmaRespondida(SECRETO), RelojFijo().ahora()
    ruta = firma.ruta(7, ahora)
    vence, sello = re.findall(r"=([^&]+)", ruta)
    assert firma.consulta("7", vence, sello, ahora) == 7
    assert firma.consulta("7", str(int(vence) + 1), sello, ahora) is None
    assert FirmaRespondida("o" * 40).consulta("7", vence, sello, ahora) is None
    assert SECRETO not in repr(firma)


def test_en_la_app_completa_la_pagina_no_se_guarda_y_el_correo_lleva_el_enlace(
    tmp_path: Path,
) -> None:
    ajustes = _ajustes(tmp_path / "app.db").model_copy(update={"mail_habilitado": True})
    app = crear_app(ajustes)
    with TestClient(app) as cliente:
        pagina = cliente.get("/api/consultas/1/respondida?v=1&f=x")
    assert pagina.headers["cache-control"] == "no-store"
    assert "no está disponible" in pagina.text
    mensaje = mensaje_madypack(
        _registro(), "ventas@ejemplo.test", enlace_respondida="https://x.test/e"
    )
    assert "Marcar como respondida: https://x.test/e" in mensaje.texto
    sin = mensaje_madypack(_registro(), "ventas@ejemplo.test")
    assert "respondida" not in sin.texto
