# SPDX-License-Identifier: AGPL-3.0-or-later
# src/domain/csp/services.py
"""Qué se conserva de un informe de la CSP (#50): la directiva y el destino bloqueado.

El informe llega de cualquiera y trae la página con parámetros, el navegador y muestras de
código: nada de eso sale de acá. De una dirección queda solo el nombre del sitio; lo que no se
reconoce se cuenta como «otro».
"""

from __future__ import annotations

import re
from urllib.parse import urlsplit

MAX_POR_PEDIDO = 20
DIRECTIVAS = frozenset(
    [
        "default-src",
        "script-src",
        "script-src-elem",
        "script-src-attr",
        "style-src",
        "style-src-elem",
        "style-src-attr",
        "img-src",
        "connect-src",
        "font-src",
        "frame-src",
        "child-src",
        "worker-src",
        "media-src",
        "object-src",
        "manifest-src",
        "base-uri",
        "form-action",
        "frame-ancestors",
    ]
)
_PALABRAS = frozenset({"inline", "eval", "wasm-eval", "data", "blob", "self"})
_EXTENSIONES = frozenset({"chrome-extension", "moz-extension", "safari-web-extension"})
_NOMBRE = re.compile(r"^(?=.{1,100}$)[a-z0-9-]+(\.[a-z0-9-]+)*\.[a-z]{2,24}$")


def destino_de(bloqueado: object) -> str:
    if not isinstance(bloqueado, str):
        return "otro"
    if bloqueado in _PALABRAS:
        return bloqueado
    try:
        partes = urlsplit(bloqueado[:300])
        nombre = partes.hostname or ""
    except ValueError:
        return "otro"
    if partes.scheme in _EXTENSIONES:
        return "extension"
    if partes.scheme in _PALABRAS:
        return partes.scheme
    if partes.scheme not in {"http", "https", "ws", "wss"} or not _NOMBRE.match(nombre):
        return "otro"
    return nombre


def _violacion(directiva: object, bloqueado: object) -> tuple[str, str] | None:
    if not isinstance(directiva, str):
        return None
    nombre = directiva.split(" ", 1)[0]
    return (nombre, destino_de(bloqueado)) if nombre in DIRECTIVAS else None


def _de_report_uri(datos: object) -> list[tuple[object, object]]:
    informe = datos.get("csp-report") if isinstance(datos, dict) else None
    if not isinstance(informe, dict):
        return []
    directiva = informe.get("effective-directive") or informe.get("violated-directive")
    return [(directiva, informe.get("blocked-uri"))]


def _de_reporting_api(datos: object) -> list[tuple[object, object]]:
    crudas: list[tuple[object, object]] = []
    for item in datos[:MAX_POR_PEDIDO] if isinstance(datos, list) else []:
        cuerpo = item.get("body") if isinstance(item, dict) else None
        if isinstance(cuerpo, dict) and item.get("type") == "csp-violation":
            crudas.append((cuerpo.get("effectiveDirective"), cuerpo.get("blockedURL")))
    return crudas


def violaciones_de(datos: object) -> list[tuple[str, str]]:
    """Los dos formatos: `report-uri` (un objeto) y Reporting API (una lista)."""
    crudas = _de_report_uri(datos) + _de_reporting_api(datos)
    return [v for v in (_violacion(d, b) for d, b in crudas) if v is not None]
