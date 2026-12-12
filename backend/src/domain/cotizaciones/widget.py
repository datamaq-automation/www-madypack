# SPDX-License-Identifier: AGPL-3.0-or-later
"""Widget de chat del sitio (Chatwoot): cuándo se monta y qué puede ver el frontend.

Reglas puras, sin FastAPI ni variables de entorno:
- Solo se monta en modo asistido (IS_CTA_ASISTIDO=true), con URL y token del sitio.
- Si falta algo, no se monta y se devuelve el motivo para registrar un aviso.
- El frontend solo recibe la URL. El token nunca sale del backend en una respuesta.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

PATRON_TOKEN = re.compile(r"^[A-Za-z0-9_-]{8,128}$")


@dataclass(frozen=True, slots=True)
class Widget:
    url: str
    token: str


def widget_del_sitio(asistido: bool, url: str, token: str) -> tuple[Widget | None, str | None]:
    """El widget a montar, o (None, motivo) si no se monta. En modo directo: (None, None)."""
    if not asistido:
        return None, None
    if not url:
        return None, "CHATWOOT_URL está vacío: el widget no se monta"
    if not token:
        return None, "CHATWOOT_TOKEN está vacío: el widget no se monta"
    if not PATRON_TOKEN.match(token):
        return None, "CHATWOOT_TOKEN tiene caracteres no válidos: el widget no se monta"
    return Widget(url=url.rstrip("/"), token=token), None


def configuracion_publica(widget: Widget | None) -> dict[str, object]:
    """Lo que devuelve /api/configuracion: solo la URL del widget, nunca el token."""
    return {"widget": None if widget is None else {"url": widget.url}}
