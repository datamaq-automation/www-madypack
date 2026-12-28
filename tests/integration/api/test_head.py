# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/api/test_head.py
"""HEAD de las rutas GET de la API: mismo status y cabeceras que GET, cuerpo vacío.

Antes, FastAPI registraba solo GET: HEAD daba 404 en /api/health, /api/resenas, /api/medidas y
/api/whatsapp, y un monitor o `curl -I` veía un falso 404. /api/cotizaciones es solo POST.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from src.infrastructure.fastapi.app import crear_app
from src.infrastructure.settings.config import Ajustes

from tests.unit.application.fakes import RelojFijo

RUTAS_GET = ["/api/health", "/api/resenas", "/api/medidas", "/api/whatsapp"]
# La fecha y el request-id cambian entre requests; el resto de las cabeceras tiene que ser idéntico.
CABECERAS_VARIABLES = {"date", "x-request-id"}


def _ajustes(tmp_path: Path, **cambios: Any) -> Ajustes:
    base: dict[str, Any] = {
        "entorno": "dev",
        "ruta_base_datos": tmp_path / "datos" / "test.db",
        "ruta_frontend": tmp_path / "public",
        "secreto_ip": "secreto-de-prueba-de-sesenta-caracteres-aaaaaaaaaaaaaaaaaaaaaa",
        "mail_habilitado": False,
    }
    return Ajustes(_env_file=None, **{**base, **cambios})  # type: ignore[call-arg]


def _cliente(tmp_path: Path) -> TestClient:
    return TestClient(crear_app(_ajustes(tmp_path), reloj=RelojFijo()))


def _cabeceras_estables(respuesta: Any) -> dict[str, str]:
    return {k: v for k, v in respuesta.headers.items() if k not in CABECERAS_VARIABLES}


@pytest.mark.parametrize("ruta", RUTAS_GET)
def test_head_responde_igual_que_get(tmp_path: Path, ruta: str) -> None:
    cliente = _cliente(tmp_path)
    get = cliente.get(ruta, follow_redirects=False)
    head = cliente.head(ruta, follow_redirects=False)
    assert get.status_code in (200, 302)
    assert head.status_code == get.status_code
    assert _cabeceras_estables(head) == _cabeceras_estables(get)


@pytest.mark.parametrize("ruta", RUTAS_GET)
def test_head_no_trae_cuerpo(tmp_path: Path, ruta: str) -> None:
    head = _cliente(tmp_path).head(ruta, follow_redirects=False)
    assert head.content == b""


def test_get_de_salud_sigue_igual(tmp_path: Path) -> None:
    respuesta = _cliente(tmp_path).get("/api/health")
    assert respuesta.status_code == 200
    assert respuesta.json()["estado"] == "ok"


def test_cotizaciones_sigue_solo_con_post(tmp_path: Path) -> None:
    """/api/cotizaciones no cambia: HEAD sigue sin ruta (404 o 405), GET sigue redirigiendo."""
    cliente = _cliente(tmp_path)
    assert cliente.head("/api/cotizaciones", follow_redirects=False).status_code in (404, 405)
    assert cliente.get("/api/cotizaciones", follow_redirects=False).status_code == 303
