# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/deploy/test_vhost_produccion.py
"""La plantilla deploy/vhost-produccion.conf.ejemplo: estructura y sintaxis real si hay Apache.

Las pruebas de estructura leen el archivo sin comentarios y lo atan a lo ya acordado: el puerto y
la raíz salen de instalar.env.produccion.ejemplo, y las cabeceras y la caché son las de staging
menos lo que producción cambia a propósito (Basic Auth y noindex). La prueba de sintaxis ejecuta
`apache2 -t` con un certificado autofirmado y las redirecciones reales incluidas; se salta sola
donde no hay Apache.
"""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest

DEPLOY = Path(__file__).resolve().parents[2] / "deploy"
VHOST = DEPLOY / "vhost-produccion.conf.ejemplo"
VHOST_STAGING = DEPLOY / "vhost-staging.conf.ejemplo"
INSTALAR_ENV = DEPLOY / "instalar.env.produccion.ejemplo"
REDIRECCIONES = DEPLOY / "redirecciones-apache.conf.ejemplo"


def _efectivas(archivo: Path) -> list[str]:
    """Las líneas que cuentan: sin comentarios ni líneas vacías, sin espacios en los extremos."""
    return [
        linea.strip()
        for linea in archivo.read_text(encoding="utf-8").splitlines()
        if linea.strip() and not linea.strip().startswith("#")
    ]


def _virtualhost(archivo: Path, puerto: str) -> list[str]:
    lineas = _efectivas(archivo)
    inicio = lineas.index(f"<VirtualHost *:{puerto}>")
    return lineas[inicio + 1 : lineas.index("</VirtualHost>", inicio)]


def _variable_de_entorno(clave: str) -> str:
    coincidencia = re.search(rf"^{clave}=(\S+)$", INSTALAR_ENV.read_text("utf-8"), re.MULTILINE)
    assert coincidencia, f"{clave} no está en {INSTALAR_ENV.name}"
    return coincidencia.group(1)


def _tokens(linea: str) -> list[str]:
    return linea.split()


def test_el_puerto_80_solo_redirige_a_https() -> None:
    assert _virtualhost(VHOST, "80") == [
        "ServerName madypack.com.ar",
        "ServerAlias www.madypack.com.ar",
        "RedirectPermanent / https://madypack.com.ar/",
    ]


def test_el_443_sirve_el_release_activo_de_produccion() -> None:
    cuerpo = _virtualhost(VHOST, "443")
    raiz = _variable_de_entorno("MADY_RAIZ")
    assert "ServerName madypack.com.ar" in cuerpo
    # El vhost actual sirve también www; el sitio nuevo declara el apex como canónico.
    assert "ServerAlias www.madypack.com.ar" in cuerpo
    assert f"DocumentRoot {raiz}/current/public" in cuerpo
    assert f"<Directory {raiz}/current/public>" in cuerpo
    assert "Options -Indexes" in cuerpo
    assert "AllowOverride None" in cuerpo
    assert "SSLEngine on" in cuerpo


def test_www_redirige_al_apex_antes_de_las_redirecciones_de_wordpress() -> None:
    """La URL canónica es el apex: www da 301 y lo hace primero, para llegar en un solo salto."""
    cuerpo = _virtualhost(VHOST, "443")
    condicion = r"RewriteCond %{HTTP_HOST} ^www\.madypack\.com\.ar(:[0-9]+)?$ [NC]"
    regla = "RewriteRule ^/(.*)$ https://madypack.com.ar/$1 [R=301,L]"
    assert "ServerAlias www.madypack.com.ar" in cuerpo, "www tiene que llegar a este vhost"
    assert condicion in cuerpo
    assert cuerpo.index(regla) == cuerpo.index(condicion) + 1
    assert cuerpo.index(regla) < cuerpo.index(
        "Include /opt/apache/conf/redirecciones-madypack.conf"
    ), "la regla de www tiene que ir antes de las redirecciones de WordPress"


def test_el_proxy_va_al_puerto_de_madypack_service_y_nada_a_staging() -> None:
    cuerpo = _virtualhost(VHOST, "443")
    puerto = _variable_de_entorno("MADY_PUERTO")
    destino = f"http://127.0.0.1:{puerto}"
    directivas = [" ".join(_tokens(x)) for x in cuerpo]
    assert f"ProxyPass /api/ {destino}/api/" in directivas
    assert f"ProxyPassReverse /api/ {destino}/api/" in directivas
    assert "ProxyRequests Off" in cuerpo
    assert 'RequestHeader set X-Forwarded-Proto "https"' in cuerpo
    assert not [x for x in cuerpo if ":8002" in x], "quedó el puerto de staging"


@pytest.mark.parametrize("plantilla", [VHOST, VHOST_STAGING], ids=lambda p: p.name)
def test_ninguna_plantilla_enruta_el_formulario_php_anterior(plantilla: Path) -> None:
    """El formulario es /api/cotizaciones: el nombre del PHP anterior no se proxea ni se protege."""
    restos = [x for x in _efectivas(plantilla) if re.search(r"enviar.{0,2}php", x)]
    assert not restos, f"quedó la ruta del formulario PHP anterior en {plantilla.name}: {restos}"


def test_el_404_usa_la_pagina_de_error_propia_del_frontend() -> None:
    cuerpo = _virtualhost(VHOST, "443")
    assert cuerpo.count("ErrorDocument 404 /404.html") == 1
    assert (DEPLOY.parent / "public" / "404.html").is_file()
    assert not [x for x in cuerpo if x.startswith("ErrorDocument") and "404" not in x]
    assert "ErrorDocument 404 /404.html" not in _virtualhost(VHOST, "80")


def test_es_publico_y_se_indexa() -> None:
    texto = "\n".join(_efectivas(VHOST))
    for prohibido in (
        "AuthType",
        "AuthName",
        "AuthUserFile",
        "valid-user",
        "X-Robots-Tag",
        "staging",
    ):
        assert prohibido not in texto, f"producción no debería tener '{prohibido}'"


def test_las_cabeceras_de_seguridad_son_las_de_staging_menos_noindex() -> None:
    def cabeceras(archivo: Path) -> set[str]:
        return {x for x in _efectivas(archivo) if x.startswith("Header always set")}

    esperadas = {x for x in cabeceras(VHOST_STAGING) if "X-Robots-Tag" not in x}
    propias = {x for x in cabeceras(VHOST) if "Content-Security-Policy" not in x}
    assert propias == esperadas
    assert len(esperadas) == 4


def test_la_csp_va_solo_en_modo_report_only_y_sin_bloquear() -> None:
    csp = [x for x in _efectivas(VHOST) if "Content-Security-Policy" in x]
    assert len(csp) == 2
    assert all("always set Content-Security-Policy-Report-Only " in x for x in csp)
    # La primera es la de respaldo: sirve para cualquier versión.
    assert "'unsafe-inline'" in csp[0] and "sha256-" not in csp[0]
    # La política la trae la versión activa: así cambia junto con la página y con --revertir (#50).
    assert '"expr=%{file:/opt/apache/madypack/current/csp-politica.txt}"' in csp[1]


def test_la_cache_es_la_misma_que_en_staging() -> None:
    def expira(archivo: Path) -> list[str]:
        return [
            x
            for x in _efectivas(archivo)
            if x.startswith(("ExpiresActive", "ExpiresDefault", "ExpiresByType"))
        ]

    assert expira(VHOST) == expira(VHOST_STAGING)
    assert len(expira(VHOST)) > 5


def test_no_trae_los_certificados_que_se_conservan_del_vhost_real() -> None:
    texto = "\n".join(_efectivas(VHOST))
    assert "SSLCertificateFile" not in texto
    assert "SSLCertificateKeyFile" not in texto


def test_las_redirecciones_van_por_include_y_antes_del_proxy() -> None:
    cuerpo = _virtualhost(VHOST, "443")
    incluye = [i for i, x in enumerate(cuerpo) if x.startswith("Include")]
    assert len(incluye) == 1
    # Include y no IncludeOptional: si falta el archivo, httpd -t tiene que fallar en voz alta.
    assert cuerpo[incluye[0]].startswith("Include /")
    assert not cuerpo[incluye[0]].startswith("IncludeOptional")
    primer_proxy = next(i for i, x in enumerate(cuerpo) if x.startswith("ProxyPass "))
    assert incluye[0] < primer_proxy


# --- Sintaxis real con Apache, si está instalado --------------------------------------------------

_MODULOS = (
    ("mpm_event_module", "mod_mpm_event.so"),
    ("authz_core_module", "mod_authz_core.so"),
    ("authz_host_module", "mod_authz_host.so"),  # Require ip de /api/health
    ("alias_module", "mod_alias.so"),
    ("mime_module", "mod_mime.so"),
    ("filter_module", "mod_filter.so"),
    ("deflate_module", "mod_deflate.so"),
    ("expires_module", "mod_expires.so"),
    ("headers_module", "mod_headers.so"),
    ("rewrite_module", "mod_rewrite.so"),
    ("proxy_module", "mod_proxy.so"),
    ("proxy_http_module", "mod_proxy_http.so"),
    ("ssl_module", "mod_ssl.so"),
    ("setenvif_module", "mod_setenvif.so"),  # access log sin el token del webhook
    ("proxy_wstunnel_module", "mod_proxy_wstunnel.so"),  # WebSocket del asistente
)
_DIR_MODULOS = Path("/usr/lib/apache2/modules")
# En Debian mod_unixd viene compilado dentro del binario (no hay .so); en otras distribuciones sí.
_UNIXD = ("unixd_module", "mod_unixd.so")


def _apache() -> str | None:
    encontrado = shutil.which("apache2") or shutil.which("httpd")
    if encontrado:
        return encontrado
    return "/usr/sbin/apache2" if Path("/usr/sbin/apache2").is_file() else None


def _hay_apache_completo() -> bool:
    return (
        _apache() is not None
        and shutil.which("openssl") is not None
        and all((_DIR_MODULOS / archivo).is_file() for _, archivo in _MODULOS)
    )


requiere_apache = pytest.mark.skipif(
    not _hay_apache_completo(), reason="no hay Apache con los módulos necesarios (o falta openssl)"
)


def _apache_t(tmp: Path, vhost: str) -> subprocess.CompletedProcess[str]:
    """Ejecuta `apache2 -t` con el vhost dado, adaptando solo rutas y puertos a los de la prueba."""
    frontend = tmp / "public"
    frontend.mkdir(exist_ok=True)
    redirecciones = tmp / "redirecciones.conf"
    redirecciones.write_text(REDIRECCIONES.read_text(encoding="utf-8"), encoding="utf-8")
    crt, llave = tmp / "prueba.crt", tmp / "prueba.key"
    subprocess.run(
        [
            "openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
            "-subj", "/CN=madypack.test", "-keyout", str(llave), "-out", str(crt),
        ],
        capture_output=True,
        check=True,
        timeout=60,
    )  # fmt: skip
    adaptado = (
        vhost.replace("<VirtualHost *:80>", "<VirtualHost 127.0.0.1:18080>")
        .replace("<VirtualHost *:443>", "<VirtualHost 127.0.0.1:18443>")
        .replace("/opt/apache/madypack/current/public", str(frontend))
        .replace("/opt/apache/conf/redirecciones-madypack.conf", str(redirecciones))
        .replace(
            "SSLEngine on",
            f"SSLEngine on\n    SSLCertificateFile {crt}\n    SSLCertificateKeyFile {llave}",
        )
    )
    modulos = _MODULOS + ((_UNIXD,) if (_DIR_MODULOS / _UNIXD[1]).is_file() else ())
    cargas = "\n".join(f"LoadModule {m} {_DIR_MODULOS / f}" for m, f in modulos)
    conf = tmp / "apache.conf"
    conf.write_text(
        f'ServerRoot "{tmp}"\nPidFile "{tmp}/apache.pid"\nErrorLog "{tmp}/error.log"\n'
        f"Listen 127.0.0.1:18080\nListen 127.0.0.1:18443\n{cargas}\n{adaptado}\n",
        encoding="utf-8",
    )
    apache = _apache()
    assert apache is not None
    return subprocess.run(
        [apache, "-t", "-f", str(conf)], capture_output=True, text=True, timeout=60, check=False
    )


@requiere_apache
def test_apache_acepta_la_sintaxis_de_la_plantilla(tmp_path: Path) -> None:
    resultado = _apache_t(tmp_path, VHOST.read_text(encoding="utf-8"))
    assert resultado.returncode == 0, resultado.stderr
    assert "Syntax OK" in resultado.stderr


@requiere_apache
def test_el_chequeo_de_apache_detecta_un_error_de_verdad(tmp_path: Path) -> None:
    """Control negativo: si la prueba de arriba pasara con cualquier cosa, no probaría nada."""
    roto = VHOST.read_text(encoding="utf-8").replace(
        "ProxyPassReverse /api/", "ProxyPasaReverso /api/"
    )
    resultado = _apache_t(tmp_path, roto)
    assert resultado.returncode != 0
    assert "ProxyPasaReverso" in resultado.stderr


@requiere_apache
def test_con_el_archivo_de_redirecciones_ausente_apache_falla(tmp_path: Path) -> None:
    """Por eso es Include y no IncludeOptional: no puede quedar sin redirecciones en silencio."""
    texto = VHOST.read_text(encoding="utf-8")
    resultado = _apache_t(tmp_path, texto)
    assert resultado.returncode == 0, resultado.stderr
    (tmp_path / "redirecciones.conf").unlink()
    conf = tmp_path / "apache.conf"
    apache = _apache()
    assert apache is not None
    de_nuevo = subprocess.run(
        [apache, "-t", "-f", str(conf)], capture_output=True, text=True, timeout=60, check=False
    )
    assert de_nuevo.returncode != 0


@pytest.mark.parametrize(("archivo", "puerto"), [(VHOST, "8001"), (VHOST_STAGING, "8002")])
def test_websocket_del_asistente_va_antes_del_proxy_http(archivo: Path, puerto: str) -> None:
    """El WebSocket del asistente sale por wstunnel al mismo backend, antes de ProxyPass /api/."""
    lineas = _efectivas(archivo)
    ws = [i for i, linea in enumerate(lineas) if linea.startswith("ProxyPassMatch ")]
    http = [i for i, linea in enumerate(lineas) if linea.startswith("ProxyPass        /api/")]
    assert len(ws) == 1 and len(http) == 1, "debe haber una regla de WebSocket y una de HTTP"
    assert ws[0] < http[0], "ProxyPassMatch tiene que ir antes que ProxyPass /api/"
    assert lineas[ws[0]] == (
        f'ProxyPassMatch "^(/api/asistente/conversaciones/[^/]+/ws)$" "ws://127.0.0.1:{puerto}$1"'
    )


@pytest.mark.parametrize("archivo", [VHOST, VHOST_STAGING])
def test_access_log_no_registra_la_ruta_del_webhook(archivo: Path) -> None:
    """El token del webhook va en la ruta: el vhost lo excluye del access log."""
    lineas = _efectivas(archivo)
    assert 'SetEnvIf Request_URI "^/api/asistente/webhook/" webhook_chatwoot' in lineas
    texto = archivo.read_text(encoding="utf-8")
    assert "env=!webhook_chatwoot" in texto
    assert "mod_setenvif" in texto
    assert "mod_proxy_wstunnel" in texto
