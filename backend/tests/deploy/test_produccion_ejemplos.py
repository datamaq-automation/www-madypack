"""Los ejemplos de despliegue de producción no pueden alejarse de los de staging.

authorized_keys y sudoers de producción son los de staging con otros nombres (cuenta, wrapper,
instalador, incoming): se compara línea por línea después de cambiar los nombres, así las pruebas
que ya cubren los de staging (test_sudoers.py, test_authorized_keys.py, test_wrapper.py) valen
también para producción. El instalador.env de producción se carga en el instalador real.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from .comando_forzado import leer_command

DEPLOY = Path(__file__).resolve().parents[3] / "deploy"
INSTALAR = DEPLOY / "instalar.sh"
COMMIT = "a" * 40

AUTHORIZED_KEYS = DEPLOY / "authorized_keys.ejemplo"
AUTHORIZED_KEYS_PRODUCCION = DEPLOY / "authorized_keys.produccion.ejemplo"
SUDOERS = DEPLOY / "sudoers.ejemplo"
SUDOERS_PRODUCCION = DEPLOY / "sudoers.produccion.ejemplo"
INSTALAR_ENV_PRODUCCION = DEPLOY / "instalar.env.produccion.ejemplo"


def _efectivas(archivo: Path) -> list[str]:
    """Las líneas que cuentan: sin comentarios ni líneas vacías."""
    return [
        linea
        for linea in archivo.read_text(encoding="utf-8").splitlines()
        if linea.strip() and not linea.lstrip().startswith("#")
    ]


def _a_produccion(linea: str) -> str:
    """Nombres de staging -> de producción: cuenta, wrapper, instalador, incoming y etiqueta."""
    return linea.replace(
        "github-actions-develop-staging", "github-actions-main-produccion"
    ).replace("-staging", "")


def test_authorized_keys_de_produccion_equivale_al_de_staging() -> None:
    esperado = [_a_produccion(linea) for linea in _efectivas(AUTHORIZED_KEYS)]
    assert esperado, "el ejemplo de staging no tiene líneas efectivas"
    assert _efectivas(AUTHORIZED_KEYS_PRODUCCION) == esperado


def test_sudoers_de_produccion_equivale_al_de_staging() -> None:
    esperado = [_a_produccion(linea) for linea in _efectivas(SUDOERS)]
    assert esperado, "el ejemplo de staging no tiene líneas efectivas"
    assert _efectivas(SUDOERS_PRODUCCION) == esperado


def test_sudoers_de_produccion_no_nombra_nada_de_staging() -> None:
    for archivo in (SUDOERS_PRODUCCION, AUTHORIZED_KEYS_PRODUCCION, INSTALAR_ENV_PRODUCCION):
        efectivo = "\n".join(_efectivas(archivo))
        assert "staging" not in efectivo, f"{archivo.name} nombra algo de staging"


def test_sudoers_de_produccion_sintaxis_valida_con_visudo() -> None:
    visudo = shutil.which("visudo") or "/usr/sbin/visudo"
    if not Path(visudo).is_file():
        pytest.skip("visudo no está instalado")
    res = subprocess.run(
        [visudo, "-cf", str(SUDOERS_PRODUCCION)], capture_output=True, text=True, check=False
    )
    assert res.returncode == 0, f"visudo falló: {res.stderr}"


def _valor_authorized_keys(nombre: str) -> str:
    """Valor de una variable MADY_* dentro del command= de producción."""
    coincidencia = re.search(rf"\b{nombre}=(\S+)", leer_command(AUTHORIZED_KEYS_PRODUCCION))
    assert coincidencia, f"el command= de producción no fija {nombre}"
    return coincidencia.group(1)


def _config(**cambios: str) -> str:
    """El instalar.env de producción, con algunas variables reemplazadas."""
    texto = INSTALAR_ENV_PRODUCCION.read_text(encoding="utf-8")
    for clave, valor in cambios.items():
        texto, n = re.subn(rf"^{clave}=.*$", f"{clave}={valor}", texto, flags=re.MULTILINE)
        assert n == 1, f"{clave} no está exactamente una vez en el ejemplo"
    return texto


def _correr_instalador(config: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", str(INSTALAR), "--revertir", COMMIT],
        env={
            "PATH": os.environ["PATH"],
            "MADY_CONFIG": str(config),
            "MADY_UID_CONFIG": str(os.getuid()),
            "MADY_GID_CONFIG": str(os.getgid()),
        },
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )


def test_incoming_del_env_de_produccion_es_el_del_authorized_keys() -> None:
    """Si difieren, el wrapper deja el paquete en una carpeta y el instalador lo busca en otra."""
    from_env = re.search(r"^MADY_INCOMING=(\S+)$", _config(), flags=re.MULTILINE)
    assert from_env
    assert from_env.group(1) == _valor_authorized_keys("MADY_INCOMING")


def test_el_instalador_de_produccion_lee_la_config_de_etc_madypack() -> None:
    """madypack-install -> /etc/madypack/instalar.env, que es la ruta que documenta el ejemplo."""
    instalador = Path(_valor_authorized_keys("MADY_INSTALADOR"))
    assert instalador.name == "madypack-install"
    assert "/etc/madypack/instalar.env" in INSTALAR_ENV_PRODUCCION.read_text(encoding="utf-8")
    assert re.search(r"^madypack(-[a-z0-9]+)*-install$", instalador.name)


def test_el_ejemplo_trae_el_servicio_y_el_puerto_que_confirmo_devops() -> None:
    """madypack.service escucha en 127.0.0.1:8001 (ExecStart). Si el puerto del ejemplo no coincide
    con el de la unidad, el chequeo de /api/salud del instalador nunca ve el commit nuevo."""
    texto = _config()
    assert re.search(r"^MADY_SERVICIO=madypack\.service$", texto, flags=re.MULTILINE)
    assert re.search(r"^MADY_PUERTO=8001$", texto, flags=re.MULTILINE)


def test_el_ejemplo_completo_pasa_toda_la_validacion_del_instalador(tmp_path: Path) -> None:
    """Con las rutas del servidor reemplazadas por las de la prueba, el resto del ejemplo es válido
    (puerto, formatos, INDEXABLE, rama, consola): el instalador llega hasta pedir el release."""
    systemctl = tmp_path / "systemctl"
    systemctl.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    systemctl.chmod(0o755)
    raiz = tmp_path / "madypack"
    config = tmp_path / "instalar.env"
    config.write_text(
        _config(
            MADY_RAIZ=str(raiz),
            MADY_INCOMING=str(raiz / "incoming"),
            MADY_PYTHON=sys.executable,
            MADY_SYSTEMCTL=str(systemctl),
        ),
        encoding="utf-8",
    )
    config.chmod(0o644)
    resultado = _correr_instalador(config)
    assert resultado.returncode == 1
    assert f"no hay release {COMMIT}" in resultado.stderr, resultado.stderr


def test_medicion_de_produccion_refleja_el_servidor() -> None:
    """La plantilla refleja el servidor: las cinco de medición definidas (con valor de ejemplo), GTM
    apagado y la retención sin definir. Los IDs reales no van en el repo."""
    efectivas = _efectivas(INSTALAR_ENV_PRODUCCION)
    asignadas = {
        linea.split("=", 1)[0]: linea.split("=", 1)[1] for linea in efectivas if "=" in linea
    }
    for variable in (
        "MADY_GA4",
        "MADY_META_PIXEL",
        "MADY_GOOGLE_ADS",
        "MADY_ADS_CONVERSION",
        "MADY_ADS_CONVERSION_FORMULARIO",
    ):
        assert asignadas.get(variable), variable
    for variable in ("MADY_GTM", "MADY_CLARITY", "RETENCION_COTIZACIONES_MESES"):
        assert variable not in asignadas, variable
    texto = INSTALAR_ENV_PRODUCCION.read_text(encoding="utf-8")
    for real in ("G-ZTLJP9L1W3", "323105700566871", "AW-18011221976", "GTM-WGDHKRW8"):
        assert real not in texto, real
