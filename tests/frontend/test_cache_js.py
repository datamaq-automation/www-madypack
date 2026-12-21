# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/frontend/test_cache_js.py
"""Los scripts del frontend se revalidan en cada carga (frontend/.htaccess).

Los módulos ES importan sin ?v=, así que sin esta regla un módulo viejo podría quedar hasta una hora
después de un despliegue (ExpiresDefault de Apache).
"""

from __future__ import annotations

from pathlib import Path

RAIZ_REPO = Path(__file__).resolve().parents[2]
HTACCESS = (RAIZ_REPO / "public" / ".htaccess").read_text(encoding="utf-8")


def test_los_js_se_revalidan_en_cada_carga() -> None:
    assert '<FilesMatch "\\.js$">' in HTACCESS
    assert 'Header set Cache-Control "no-cache"' in HTACCESS


def test_la_expiracion_de_js_no_contradice_la_regla() -> None:
    assert 'ExpiresByType application/javascript "access plus 0 seconds"' in HTACCESS
