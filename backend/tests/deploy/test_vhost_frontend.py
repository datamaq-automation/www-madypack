"""Plantillas de VirtualHost: el frontend revalida los scripts JS y el .htaccess no se lee.

El VirtualHost es la fuente de verdad (AllowOverride None, por diseño): las reglas del frontend
tienen que estar en las plantillas, no solo en frontend/.htaccess (que se ignora en ese servidor).
"""

from __future__ import annotations

from pathlib import Path

import pytest

RAIZ_REPO = Path(__file__).resolve().parents[3]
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
def test_el_htaccess_sigue_ignorado_por_diseno(plantilla: Path) -> None:
    assert "AllowOverride None" in plantilla.read_text(encoding="utf-8")
