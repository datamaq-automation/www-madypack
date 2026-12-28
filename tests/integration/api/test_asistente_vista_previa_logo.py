# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/api/test_asistente_vista_previa_logo.py
"""Pruebas de integración para la vista previa flexográfica de logos en memoria."""

from __future__ import annotations

import base64
import io
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from src.infrastructure.fastapi.app import crear_app
from src.infrastructure.settings.config import Ajustes


def _ajustes(tmp_path: Path, *, habilitada: bool) -> Ajustes:
    return Ajustes(
        entorno="dev",
        ruta_base_datos=tmp_path / "app.db",
        asistente_vista_previa_logo_habilitada=habilitada,
        es_whatsapp=False,
    )


def _png_logo() -> bytes:
    img = Image.new("RGBA", (24, 24), (255, 255, 255, 0))
    for y in range(4, 20):
        for x in range(4, 20):
            img.putpixel((x, y), (20, 20, 20, 255))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_vista_previa_logo_deshabilitada_por_defecto(tmp_path: Path) -> None:
    app = crear_app(_ajustes(tmp_path, habilitada=False))
    cliente = TestClient(app)
    cfg = cliente.get("/api/configuracion").json()
    assert cfg["vista_previa_logo_habilitada"] is False
    assert cliente.get("/api/asistente/flexografia").status_code == 404
    res = cliente.post(
        "/api/asistente/vista-previa-logo",
        files={"archivo": ("logo.png", _png_logo(), "image/png")},
    )
    assert res.status_code in (404, 405)


def test_vista_previa_logo_habilitada_procesa_en_memoria(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ENTORNO", "dev")
    app = crear_app(_ajustes(tmp_path, habilitada=True))
    cliente = TestClient(app)

    cfg = cliente.get("/api/configuracion").json()
    assert cfg["vista_previa_logo_habilitada"] is True

    presets = cliente.get("/api/asistente/flexografia")
    assert presets.status_code == 200
    assert presets.json()["lpi_defecto"] == 65

    res = cliente.post(
        "/api/asistente/vista-previa-logo",
        data={"colores": "2", "lpi": "55", "tintas": "negro,rojo", "papel": "Kraft marrón"},
        files={"archivo": ("logo.png", _png_logo(), "image/png")},
    )
    assert res.status_code == 200
    cuerpo = res.json()
    assert cuerpo["ok"] is True
    assert cuerpo["cobertura_tinta_pct"] > 0
    png_out = base64.b64decode(cuerpo["png_base64"])
    assert png_out.startswith(b"\x89PNG\r\n\x1a\n")

    invalido = cliente.post(
        "/api/asistente/vista-previa-logo",
        data={"colores": "1", "lpi": "999", "tintas": "negro", "papel": "Kraft marrón"},
        files={"archivo": ("logo.png", _png_logo(), "image/png")},
    )
    assert invalido.status_code == 422
