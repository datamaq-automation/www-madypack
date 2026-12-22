# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/deploy/test_logformat.py
"""El include del formato de log de madypack (deploy/97-madypack-logformat.conf.ejemplo).

`combined_cip` tiene que ser el `combined` estándar de Apache más la IP de la conexión (`%{c}a`) al
final: así quien lee el access log (mady-hub) sigue encontrando los campos de siempre, en el mismo
orden. La prueba de sintaxis ejecuta `apache2 -t` con un LogFormat real y se salta sola donde no
hay Apache. `-t` no detecta un include faltante (un apodo desconocido se toma como texto), así que
esa prueba solo garantiza que la línea del include es válida.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest

INCLUDE = Path(__file__).resolve().parents[2] / "deploy" / "97-madypack-logformat.conf.ejemplo"

# El LogFormat `combined` estándar de Apache (documentación de mod_log_config).
COMBINED = r"%h %l %u %t \"%r\" %>s %b \"%{Referer}i\" \"%{User-Agent}i\""
IP_DE_LA_CONEXION = "%{c}a"


def _directivas() -> list[str]:
    """Las líneas que cuentan: sin comentarios ni líneas vacías."""
    return [
        linea.strip()
        for linea in INCLUDE.read_text(encoding="utf-8").splitlines()
        if linea.strip() and not linea.strip().startswith("#")
    ]


def _logformat() -> tuple[str, str]:
    """(formato, apodo) del único LogFormat del include."""
    directivas = _directivas()
    assert len(directivas) == 1, f"el include debe definir solo un LogFormat: {directivas}"
    coincidencia = re.fullmatch(r'LogFormat "(?P<formato>.*)" (?P<apodo>\S+)', directivas[0])
    assert coincidencia, f"no es un LogFormat con apodo: {directivas[0]}"
    return coincidencia["formato"], coincidencia["apodo"]


def test_el_include_define_solo_el_apodo_combined_cip() -> None:
    assert _logformat()[1] == "combined_cip"


def test_combined_cip_es_combined_mas_la_ip_de_la_conexion_al_final() -> None:
    formato, _ = _logformat()
    assert formato == f"{COMBINED} {IP_DE_LA_CONEXION}"


def test_la_plantilla_del_vhost_anota_que_los_customlog_usan_combined_cip() -> None:
    """La plantilla no trae los CustomLog (son del vhost real): lo que cambia queda anotado."""
    texto = (INCLUDE.parent / "vhost-produccion.conf.ejemplo").read_text(encoding="utf-8")
    for fragmento in ("combined_cip", INCLUDE.name):
        assert fragmento in texto, f"la plantilla del vhost no menciona {fragmento}"


def test_el_leeme_documenta_el_include_y_el_apodo() -> None:
    """Lo que el servidor tiene instalado tiene que estar escrito donde lo busca DevOps."""
    texto = "\n".join(p.read_text(encoding="utf-8") for p in sorted(INCLUDE.parent.glob("*.md")))
    for fragmento in (
        "/opt/apache/conf.d/97-madypack-logformat.conf",
        INCLUDE.name,
        "combined_cip",
    ):
        assert fragmento in texto, f"el LEEME no menciona {fragmento}"


# --- Sintaxis real con Apache, si está instalado --------------------------------------------------

_APACHE = Path("/usr/sbin/apache2")
_MODULOS = Path("/usr/lib/apache2/modules")
_NECESARIOS = ("mod_mpm_event.so", "mod_authz_core.so")

requiere_apache = pytest.mark.skipif(
    not _APACHE.is_file() or not all((_MODULOS / m).is_file() for m in _NECESARIOS),
    reason="no hay Apache con los módulos necesarios",
)


def _apache_t(tmp: Path, include: Path) -> subprocess.CompletedProcess[str]:
    """`apache2 -t` con el include y un CustomLog que lo usa, todo en una carpeta temporal."""
    conf = tmp / "apache.conf"
    conf.write_text(
        f'ServerRoot "{tmp}"\nPidFile "{tmp}/apache.pid"\nErrorLog "{tmp}/error.log"\n'
        "Listen 127.0.0.1:18080\n"
        f"LoadModule mpm_event_module {_MODULOS / 'mod_mpm_event.so'}\n"
        f"LoadModule authz_core_module {_MODULOS / 'mod_authz_core.so'}\n"
        f"Include {include}\n"
        f'<VirtualHost 127.0.0.1:18080>\n    CustomLog "{tmp}/acceso.log" combined_cip\n'
        "</VirtualHost>\n",
        encoding="utf-8",
    )
    return subprocess.run(
        [str(_APACHE), "-t", "-f", str(conf)],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )


@requiere_apache
def test_apache_acepta_la_linea_del_include(tmp_path: Path) -> None:
    resultado = _apache_t(tmp_path, INCLUDE)
    assert resultado.returncode == 0, resultado.stderr
    assert "Syntax OK" in resultado.stderr


@requiere_apache
def test_el_chequeo_de_apache_detecta_un_formato_roto(tmp_path: Path) -> None:
    """Control negativo: si la prueba de arriba pasara con cualquier cosa, no probaría nada."""
    roto = tmp_path / "roto.conf"
    roto.write_text(
        INCLUDE.read_text(encoding="utf-8").replace(IP_DE_LA_CONEXION, "%{c}Z"), encoding="utf-8"
    )
    resultado = _apache_t(tmp_path, roto)
    assert resultado.returncode != 0
    assert "%Z" in resultado.stderr
