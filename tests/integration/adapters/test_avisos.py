# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/adapters/test_avisos.py
"""Archivos y red del aviso de fallas. Sin red real: se inyecta `abrir`."""

from __future__ import annotations

import http.client
import io
import os
import urllib.error
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from src.adapters.avisos.gateways.archivos import EstadosArchivoGateway, MarcasJsonGateway
from src.adapters.avisos.gateways.red import (
    MonitorLatidoGateway,
    SitiosHttpGateway,
    TelegramMensajeroGateway,
)
from src.domain.avisos.exceptions import ErrorDeAviso
from src.domain.avisos.value_objects import Marca

URL = "https://monitor.test/secreto"


class Respuesta(io.BytesIO):
    status = 200


def _abre(cuerpo: bytes = b'{"ok": true}', estado: int = 200) -> Any:
    def abrir(pedido: Any, timeout: float) -> Respuesta:
        respuesta = Respuesta(cuerpo)
        respuesta.status = estado
        return respuesta

    return abrir


def _falla(error: Exception) -> Any:
    def abrir(pedido: Any, timeout: float) -> Respuesta:
        raise error

    return abrir


ERRORES = [
    urllib.error.HTTPError(URL, 500, URL, http.client.HTTPMessage(), None),
    TimeoutError(URL),
    http.client.IncompleteRead(b""),
    http.client.InvalidURL(URL),
]


def test_leer_json_devuelve_none_si_falta_esta_roto_o_no_es_objeto(tmp_path: Path) -> None:
    ruta = tmp_path / "estado.json"
    estados = EstadosArchivoGateway()
    assert estados.leer_json(str(ruta)) is None
    profundo = '{"a":' * 100_000
    casos = (("{", None), ("[1]", None), (profundo, None), ('{"a": 1}', {"a": 1}))
    for contenido, esperado in casos:
        ruta.write_text(contenido, encoding="utf-8")
        assert estados.leer_json(str(ruta)) == esperado


def test_ultima_copia_mira_solo_su_patron_e_ignora_las_vacias(tmp_path: Path) -> None:
    archivos = (("pg-1.age", "x", 100), ("pg-2.age", "", 300), ("otro-3.age", "x", 400))
    for nombre, contenido, hora in archivos:
        (tmp_path / nombre).write_text(contenido, encoding="utf-8")
        os.utime(tmp_path / nombre, (hora, hora))
    (tmp_path / "pg-carpeta.age").mkdir()
    (tmp_path / "pg-borrada.age").symlink_to(tmp_path / "ya-no-esta")
    estados = EstadosArchivoGateway()
    assert estados.ultima_copia(f"{tmp_path}/pg-*.age") == datetime.fromtimestamp(100, UTC)
    assert estados.ultima_copia(f"{tmp_path}/mysql-*.age") is None
    assert estados.ultima_copia(f"{tmp_path}/no-existe/pg-*.age") is None


def test_las_marcas_van_y_vuelven_y_un_archivo_roto_es_vacio(tmp_path: Path) -> None:
    ruta = tmp_path / "marcas.json"
    marcas = {"a": Marca(2, "falla", datetime(2026, 12, 28, tzinfo=UTC), "c"), "b": Marca(1)}
    MarcasJsonGateway(ruta).guardar(marcas)
    assert MarcasJsonGateway(ruta).leer() == marcas
    sin_zona = ruta.read_text(encoding="utf-8").replace("+00:00", "")
    ruta.write_text(sin_zona, encoding="utf-8")
    assert MarcasJsonGateway(ruta).leer() == {"b": Marca(1)}
    for roto in ('{"a": 1}', "[1]", "{"):
        ruta.write_text(roto, encoding="utf-8")
        assert MarcasJsonGateway(ruta).leer() == {}
    with pytest.raises(ErrorDeAviso):
        MarcasJsonGateway(tmp_path / "no-existe" / "m.json").guardar(marcas)


def test_un_sitio_responde_solo_con_200() -> None:
    assert SitiosHttpGateway(_abre()).responde("http://sitio.test")
    assert not SitiosHttpGateway(_abre(estado=204)).responde("http://sitio.test")
    assert not any(SitiosHttpGateway(_falla(e)).responde("http://sitio.test") for e in ERRORES)


@pytest.mark.parametrize("error", ERRORES)
def test_los_errores_no_muestran_el_token_ni_la_url(error: Exception) -> None:
    mensajero = TelegramMensajeroGateway("token-ficticio", "1", _falla(error))
    with pytest.raises(ErrorDeAviso) as de_telegram:
        mensajero.enviar("x")
    with pytest.raises(ErrorDeAviso) as del_monitor:
        MonitorLatidoGateway(URL, _falla(error)).latir()
    for capturado in (de_telegram, del_monitor):
        assert "secreto" not in str(capturado.value) and "ficticio" not in str(capturado.value)
        assert capturado.value.__suppress_context__


def test_telegram_tiene_que_decir_ok() -> None:
    TelegramMensajeroGateway("t", "1", _abre()).enviar("x")
    MonitorLatidoGateway(URL, _abre()).latir()
    with pytest.raises(ErrorDeAviso):
        TelegramMensajeroGateway("t", "1", _abre(b'{"ok": false}')).enviar("x")
