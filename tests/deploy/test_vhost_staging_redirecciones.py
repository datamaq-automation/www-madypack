# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/deploy/test_vhost_staging_redirecciones.py
"""El vhost de staging incluye las redirecciones de WordPress, igual que producción.

Sin el Include, staging responde 503 a los .php y pone la consulta de los anuncios tras el ancla.
Chequeo estático del ejemplo: el archivo real lo instala DevOps en el servidor.
"""

from __future__ import annotations

from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
VHOST_STAGING = RAIZ / "deploy" / "vhost-staging.conf.ejemplo"
VHOST_PRODUCCION = RAIZ / "deploy" / "vhost-produccion.conf.ejemplo"
INCLUDE_STAGING = "Include /opt/apache/conf/redirecciones-staging-madypack.conf"
INCLUDE_PRODUCCION = "Include /opt/apache/conf/redirecciones-madypack.conf"


def _bloque_443(texto: str) -> str:
    inicio = texto.index("<VirtualHost *:443>")
    fin = texto.index("</VirtualHost>", inicio)
    return texto[inicio:fin]


def test_el_bloque_443_incluye_las_redirecciones_de_staging() -> None:
    bloque = _bloque_443(VHOST_STAGING.read_text(encoding="utf-8"))
    assert bloque.count(INCLUDE_STAGING) == 1


def test_la_redireccion_va_antes_del_proxy() -> None:
    bloque = _bloque_443(VHOST_STAGING.read_text(encoding="utf-8"))
    assert bloque.index(INCLUDE_STAGING) < bloque.index("ProxyPass        /api/")


def test_el_include_es_obligatorio_y_no_opcional() -> None:
    # Si el archivo falta, httpd -t tiene que fallar en voz alta, no quedar sin redirecciones.
    directivas = [
        linea.strip()
        for linea in VHOST_STAGING.read_text(encoding="utf-8").splitlines()
        if not linea.strip().startswith("#")
    ]
    assert not any(d.startswith("IncludeOptional") for d in directivas)


def test_staging_usa_su_propio_archivo_y_no_el_de_produccion() -> None:
    texto = VHOST_STAGING.read_text(encoding="utf-8")
    assert INCLUDE_PRODUCCION not in texto
    assert INCLUDE_PRODUCCION in VHOST_PRODUCCION.read_text(encoding="utf-8")


def test_mod_rewrite_figura_entre_los_modulos_requeridos() -> None:
    # El encabezado del ejemplo lista los módulos; el archivo de redirecciones usa RewriteRule.
    encabezado = []
    for linea in VHOST_STAGING.read_text(encoding="utf-8").splitlines():
        if not linea.startswith("#"):
            break
        encabezado.append(linea)
    assert "mod_rewrite" in " ".join(encabezado)
