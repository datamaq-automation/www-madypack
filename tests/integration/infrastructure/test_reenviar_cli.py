# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/infrastructure/test_reenviar_cli.py
from __future__ import annotations

from pathlib import Path
from typing import Any

from src.adapters.cotizaciones.gateways.correo.smtp import CorreoSmtpGateway
from src.application.cotizaciones.use_cases.registrar_cotizacion import (
    Entrada,
    Politica,
    RegistrarCotizacionUseCase,
)
from src.infrastructure.cli.reenviar_pendientes import ejecutar_reenvio
from src.infrastructure.settings.config import Ajustes
from src.infrastructure.sqlite.repositories.sqlite import RepositorioSQLite

from tests.integration.adapters.test_correo_smtp import ConexionFalsa
from tests.unit.application.fakes import RelojFijo, hash_ip_de_prueba
from tests.unit.catalogo.vigente import CATALOGO

CLAVE = "clave-ficticia-no-real-0123456789"
EMAIL = "ana-ficticia@ejemplo.test"


def _ajustes(tmp_path: Path, habilitado: bool) -> Ajustes:
    cambios: dict[str, Any] = {
        "entorno": "dev",
        "ruta_base_datos": tmp_path / "t.db",
        "mail_habilitado": habilitado,
        "mail_confirmacion": True,
    }
    if habilitado:
        cambios |= {
            "smtp_host": "vps-ejemplo.test",
            "smtp_contrasena": CLAVE,
            "mail_remitente": "cotizacion@ejemplo.test",
            "mail_destino": "contacto@ejemplo.test",
            "mail_respuestas": "cotizacion@ejemplo.test",
        }
    return Ajustes(_env_file=None, **cambios)  # type: ignore[call-arg]


def _pendiente(ajustes: Ajustes) -> None:
    """Crea una cotización con el mail sin enviar (como si el SMTP hubiera estado apagado)."""
    repo = RepositorioSQLite(ajustes.ruta_base_datos)
    politica = Politica(100, 0, 600, False, True, "d@ejemplo.test", "r@ejemplo.test", "v")
    caso = RegistrarCotizacionUseCase(
        repo, None, RelojFijo(), hash_ip_de_prueba, politica, catalogo=CATALOGO
    )
    datos = {"nombre": "Ana Ficticia", "email": EMAIL, "bolsas[0][cantidad]": "2000", "t": "5000"}
    caso.execute(Entrada(datos, "203.0.113.1", 5000))


def _smtp(
    sesion: list[str], falla: Exception | None = None
) -> tuple[CorreoSmtpGateway, ConexionFalsa]:
    conexion = ConexionFalsa(sesion, falla)
    correo = CorreoSmtpGateway(
        host="vps-ejemplo.test",
        puerto=587,
        remitente="cotizacion@ejemplo.test",
        usuario="cotizacion@ejemplo.test",
        contrasena=CLAVE,
        fabrica=lambda *a, **k: conexion,
    )
    return correo, conexion


def test_sin_mail_habilitado_no_envia_y_lo_dice(tmp_path: Path) -> None:
    ajustes = _ajustes(tmp_path, habilitado=False)
    _pendiente(ajustes)
    codigo, texto = ejecutar_reenvio(ajustes, True, 50, 0, pausar=lambda s: None)
    assert codigo == 2
    assert "MAIL_HABILITADO=false" in texto


def test_simulacion_por_defecto_no_envia_aunque_haya_correo(tmp_path: Path) -> None:
    ajustes = _ajustes(tmp_path, habilitado=True)
    _pendiente(ajustes)
    sesion: list[str] = []
    correo, conexion = _smtp(sesion)
    codigo, texto = ejecutar_reenvio(ajustes, False, 50, 0, correo=correo, pausar=lambda s: None)
    assert codigo == 0
    assert "No se envió nada" in texto
    assert conexion.enviados == [] and sesion == []


def test_confirmar_envia_por_smtp_simulado_sin_imprimir_datos(tmp_path: Path) -> None:
    ajustes = _ajustes(tmp_path, habilitado=True)
    _pendiente(ajustes)
    correo, conexion = _smtp([])
    codigo, texto = ejecutar_reenvio(ajustes, True, 50, 0, correo=correo, pausar=lambda s: None)
    assert codigo == 0
    assert "2 enviados" in texto or "enviados" in texto
    assert len(conexion.enviados) == 2
    assert EMAIL not in texto and CLAVE not in texto


def test_fallo_del_smtp_sale_con_1_y_no_muestra_datos(tmp_path: Path) -> None:
    ajustes = _ajustes(tmp_path, habilitado=True)
    _pendiente(ajustes)
    correo, _ = _smtp([], falla=OSError("sin red"))
    codigo, texto = ejecutar_reenvio(ajustes, True, 50, 0, correo=correo, pausar=lambda s: None)
    assert codigo == 1
    assert "fallidos" in texto
    assert EMAIL not in texto and CLAVE not in texto
