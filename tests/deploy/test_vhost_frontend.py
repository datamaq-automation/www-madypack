# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/deploy/test_vhost_frontend.py
"""Plantillas de VirtualHost: el frontend revalida los scripts JS y el .htaccess no se lee.

El VirtualHost es la fuente de verdad (AllowOverride None, por diseño): las reglas del frontend
tienen que estar en las plantillas, no solo en frontend/.htaccess (que se ignora en ese servidor).
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

RAIZ_REPO = Path(__file__).resolve().parents[2]
PLANTILLAS = [
    RAIZ_REPO / "deploy" / "vhost-produccion.conf.ejemplo",
    RAIZ_REPO / "deploy" / "vhost-staging.conf.ejemplo",
]


@pytest.mark.parametrize("plantilla", PLANTILLAS, ids=lambda p: p.name)
def test_los_js_se_revalidan_en_cada_carga(plantilla: Path) -> None:
    texto = plantilla.read_text(encoding="utf-8")
    assert 'ExpiresByType application/javascript "access plus 0 seconds"' in texto
    assert '<FilesMatch "\\.js$">' in texto
    assert 'Header set Cache-Control "no-cache"' in texto


@pytest.mark.parametrize("plantilla", PLANTILLAS, ids=lambda p: p.name)
def test_los_js_tambien_se_sirven_como_text_javascript(plantilla: Path) -> None:
    """Apache manda text/javascript: sin esa línea no aplica la caché de los .js (#180)."""
    texto = plantilla.read_text(encoding="utf-8")
    assert 'ExpiresByType text/javascript "access plus 0 seconds"' in texto


@pytest.mark.parametrize("plantilla", PLANTILLAS, ids=lambda p: p.name)
def test_el_htaccess_sigue_ignorado_por_diseno(plantilla: Path) -> None:
    assert "AllowOverride None" in plantilla.read_text(encoding="utf-8")


def test_produccion_deja_salud_solo_local() -> None:
    """/api/health revela el commit desplegado: en producción solo responde a loopback."""
    texto = PLANTILLAS[0].read_text(encoding="utf-8")
    assert re.search(
        r'<Location "/api/health">\s*Require ip 127\.0\.0\.1 ::1\s*</Location>', texto
    ), "falta el bloque de /api/health solo local en la plantilla de producción"
