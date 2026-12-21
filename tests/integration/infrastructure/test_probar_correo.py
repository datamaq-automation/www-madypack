# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/infrastructure/test_probar_correo.py
from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from src.adapters.cotizaciones.gateways.correo.smtp import CorreoSmtpGateway
from src.infrastructure.cli.probar_correo import ejecutar_prueba, mensaje_de_prueba
from src.infrastructure.settings.config import Ajustes

from tests.integration.adapters.test_correo_smtp import ConexionFalsa
from tests.unit.application.fakes import CorreoEnMemoria

CLAVE = "clave-ficticia-no-real-0123456789"


def _ajustes(tmp_path: Path, habilitado: bool) -> Ajustes:
    cambios: dict[str, Any] = {
        "entorno": "dev",
        "ruta_base_datos": tmp_path / "t.db",
        "mail_habilitado": habilitado,
    }
    if habilitado:
        cambios |= {
            "smtp_host": "vps-ejemplo.test",
            "smtp_puerto": 587,
            "smtp_usuario": "cotizacion@ejemplo.test",
            "smtp_contrasena": CLAVE,
            "mail_remitente": "cotizacion@ejemplo.test",
            "mail_destino": "contacto@ejemplo.test",
            "mail_respuestas": "cotizacion@ejemplo.test",
        }
    return Ajustes(_env_file=None, **cambios)  # type: ignore[call-arg]


def test_sin_mail_habilitado_no_envia_nada(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    correo = CorreoEnMemoria()
    codigo = ejecutar_prueba(_ajustes(tmp_path, False), "persona@ejemplo.test", correo)
    assert codigo == 2
    assert correo.enviados == []
    assert "MAIL_HABILITADO=false" in capsys.readouterr().err


def test_destino_invalido_no_envia(tmp_path: Path) -> None:
    correo = CorreoEnMemoria()
    assert ejecutar_prueba(_ajustes(tmp_path, True), "no-es-correo", correo) == 2
    assert correo.enviados == []


def test_envio_de_prueba_con_datos_ficticios(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    correo = CorreoEnMemoria()
    codigo = ejecutar_prueba(_ajustes(tmp_path, True), "persona@ejemplo.test", correo)
    assert codigo == 0
    assert len(correo.enviados) == 1
    enviado = correo.enviados[0]
    assert enviado.destinatario == "persona@ejemplo.test"
    assert enviado.asunto == "Prueba de correo · MadyPack"
    assert enviado.responder_a == "cotizacion@ejemplo.test"
    salida = capsys.readouterr()
    assert CLAVE not in salida.out and CLAVE not in salida.err
    assert "vps-ejemplo.test:587" in salida.out


def test_envio_real_del_adaptador_con_smtp_simulado(tmp_path: Path) -> None:
    sesion: list[str] = []
    conexion = ConexionFalsa(sesion)
    correo = CorreoSmtpGateway(
        host="vps-ejemplo.test",
        puerto=587,
        remitente="cotizacion@ejemplo.test",
        usuario="cotizacion@ejemplo.test",
        contrasena=CLAVE,
        fabrica=lambda *a, **k: conexion,
    )
    codigo = ejecutar_prueba(_ajustes(tmp_path, True), "persona@ejemplo.test", correo)
    assert codigo == 0
    assert sesion == [
        "conectar",
        "ehlo",
        "starttls",
        "ehlo",
        "login:cotizacion@ejemplo.test",
        "cerrar",
    ]
    assert len(conexion.enviados) == 1
    assert conexion.enviados[0]["To"] == "persona@ejemplo.test"


def test_falla_el_envio_responde_1_sin_mostrar_credenciales(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    correo = CorreoEnMemoria({"madypack"})
    codigo = ejecutar_prueba(_ajustes(tmp_path, True), "persona@ejemplo.test", correo)
    assert codigo == 1
    salida = capsys.readouterr()
    assert CLAVE not in salida.err and "persona@ejemplo.test" not in salida.err


def test_mensaje_de_prueba_no_contiene_datos_reales() -> None:
    mensaje = mensaje_de_prueba("persona@ejemplo.test", "cotizacion@ejemplo.test")
    assert "ana@ejemplo.test" in mensaje.texto
    assert CLAVE not in mensaje.texto + mensaje.html
