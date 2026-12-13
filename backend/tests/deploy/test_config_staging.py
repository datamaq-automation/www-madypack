# SPDX-License-Identifier: AGPL-3.0-or-later
"""Los archivos de ejemplo de staging tienen que coincidir con la configuración real."""

from __future__ import annotations

from pathlib import Path

from pydantic.fields import FieldInfo

from infrastructure.settings.config import Ajustes

DEPLOY = Path(__file__).resolve().parents[3] / "deploy"
# Variables de Ajustes que no se fijan en el entorno de staging (tienen valor por defecto o las
# resuelve el código): COMMIT sale del archivo VERSION del paquete; RUTA_FRONTEND es fija.
# IS_CTA_ASISTIDO, CTA_ASISTIDO y CTA_FILTRO son nombres viejos que hacen fallar el arranque: el
# ejemplo no los lleva.
NO_EN_ENTORNO = {"COMMIT", "RUTA_FRONTEND", "IS_CTA_ASISTIDO", "CTA_ASISTIDO", "CTA_FILTRO"}


def _nombre_de_entorno(nombre: str, campo: FieldInfo) -> str:
    alias = campo.validation_alias
    return alias if isinstance(alias, str) else nombre.upper()


def _nombres_de_entorno(archivo: Path) -> dict[str, str]:
    valores: dict[str, str] = {}
    for linea in archivo.read_text(encoding="utf-8").splitlines():
        linea = linea.strip()
        if not linea or linea.startswith("#"):
            continue
        clave, _, valor = linea.partition("=")
        valores[clave] = valor
    return valores


def test_staging_env_cubre_todas_las_variables_de_ajustes() -> None:
    esperadas = {
        _nombre_de_entorno(nombre, campo) for nombre, campo in Ajustes.model_fields.items()
    } - NO_EN_ENTORNO
    presentes = set(_nombres_de_entorno(DEPLOY / "staging.env.ejemplo"))
    assert presentes == esperadas, (
        f"faltan: {sorted(esperadas - presentes)}; sobran: {sorted(presentes - esperadas)}"
    )


def test_staging_env_tiene_los_valores_decididos() -> None:
    valores = _nombres_de_entorno(DEPLOY / "staging.env.ejemplo")
    assert valores["ENTORNO"] == "prod"
    assert valores["SERVIR_FRONTEND"] == "false"
    assert valores["CONFIAR_PROXY"] == "true"
    assert valores["MAIL_HABILITADO"] == "false"
    assert valores["RUTA_BASE_DATOS"] == "/var/lib/madypack-staging/madypack.db"
    assert valores["SMTP_HOST"] == "<host-del-servidor>"
    assert valores["SMTP_PUERTO"] == "587"
    assert valores["SMTP_STARTTLS"] == "true"
    # Sin secretos reales en el ejemplo: la contraseña queda vacía.
    assert valores["SMTP_CONTRASENA"] == ""


def test_unidad_arranca_uvicorn_en_loopback_con_dos_workers() -> None:
    lineas = (DEPLOY / "staging-madypack.service").read_text(encoding="utf-8").splitlines()
    exec_start = next(linea for linea in lineas if linea.startswith("ExecStart="))
    assert "--factory" in exec_start
    assert "infrastructure.fastapi.app:crear_app_desde_entorno" in exec_start
    assert "--host 127.0.0.1" in exec_start
    assert "--port 8002" in exec_start
    assert "--workers 2" in exec_start
    assert "StateDirectory=madypack-staging" in lineas
    assert "ProtectSystem=full" in lineas
    assert "NoNewPrivileges=true" in lineas
    assert "ProtectHome=true" in lineas
    assert "EnvironmentFile=/etc/madypack-staging/staging.env" in lineas
