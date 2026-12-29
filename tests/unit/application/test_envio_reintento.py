# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/application/test_envio_reintento.py
"""Reintento del mail a MadyPack (#179): dos intentos en el mismo hilo; si fallan, la cotización
queda pendiente y el error se registra con su id."""

from __future__ import annotations

import logging

import pytest
from src.application.cotizaciones.use_cases.envio_mails import INTENTOS_MAIL
from src.application.cotizaciones.use_cases.registrar_cotizacion import RegistrarCotizacionUseCase
from src.domain.cotizaciones.exceptions import ErrorDeEnvio

from tests.unit.application.fakes import RelojFijo, RepositorioEnMemoria, hash_ip_de_prueba
from tests.unit.application.test_registrar import _entrada, _politica
from tests.unit.catalogo.vigente import CATALOGO


class CorreoQueFallaUnaVez:
    def __init__(self) -> None:
        self.intentos = 0
        self.enviados: list[object] = []

    def enviar(self, mensaje: object) -> None:
        self.intentos += 1
        if self.intentos == 1:
            raise ErrorDeEnvio("simulado")
        self.enviados.append(mensaje)


class CorreoQueFallaSiempre:
    def __init__(self) -> None:
        self.intentos = 0

    def enviar(self, mensaje: object) -> None:
        self.intentos += 1
        raise ErrorDeEnvio("simulado")


def test_reintenta_el_mail_a_madypack_y_se_envia() -> None:
    repo = RepositorioEnMemoria()
    correo = CorreoQueFallaUnaVez()
    caso = RegistrarCotizacionUseCase(
        repo, correo, RelojFijo(), hash_ip_de_prueba, _politica(), catalogo=CATALOGO
    )
    resultado = caso.execute(_entrada())
    assert resultado.ok and resultado.codigo == 200
    registro = next(iter(repo.registros.values()))
    assert registro.estado_mail == "enviado"
    assert len(correo.enviados) == 2  # MadyPack en el segundo intento y la confirmación


def test_tras_los_intentos_queda_pendiente_y_se_registra_con_el_id(
    caplog: object,
) -> None:
    assert isinstance(caplog, pytest.LogCaptureFixture)
    repo = RepositorioEnMemoria()
    correo = CorreoQueFallaSiempre()
    caso = RegistrarCotizacionUseCase(
        repo, correo, RelojFijo(), hash_ip_de_prueba, _politica(), catalogo=CATALOGO
    )
    with caplog.at_level(logging.ERROR, logger="cotizaciones"):
        resultado = caso.execute(_entrada())
    assert resultado.ok and resultado.codigo == 200
    registro = next(iter(repo.registros.values()))
    assert registro.estado_mail == "pendiente"
    assert correo.intentos == INTENTOS_MAIL == 2
    assert f"id={registro.id}" in caplog.text
    assert "falló el envío del mail a MadyPack tras 2 intentos" in caplog.text


class CorreoConErrorInesperado:
    def enviar(self, mensaje: object) -> None:
        raise AttributeError("dato de la persona")


def test_un_error_inesperado_cierra_el_reclamo_y_no_muestra_el_dato(
    caplog: pytest.LogCaptureFixture,
) -> None:
    repo, reloj = RepositorioEnMemoria(), RelojFijo()
    caso = RegistrarCotizacionUseCase(
        repo,
        CorreoConErrorInesperado(),
        reloj,
        hash_ip_de_prueba,
        _politica(),
        catalogo=CATALOGO,
    )
    assert caso.execute(_entrada()).ok
    registro = next(iter(repo.registros.values()))
    assert registro.id is not None and registro.estado_mail == "pendiente"
    assert "AttributeError" in caplog.text and "dato de la persona" not in caplog.text
    ahora = reloj.ahora()
    assert repo.reclamar(registro.id, "mail", ahora, ahora)
