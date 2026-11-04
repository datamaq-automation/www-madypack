"""Ruta de compatibilidad /enviar.php: mismo comportamiento que /api/cotizaciones (#2)."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr

from cotizaciones.domain.catalogo import MEDIDAS
from cotizaciones.infrastructure.app import crear_app
from cotizaciones.infrastructure.config import Ajustes
from tests.application.fakes import RelojFijo

JSON = {"Accept": "application/json"}
BASE: dict[str, str] = {
    "nombre": "Ana Ficticia",
    "empresa": "Empresa Ficticia SA",
    "email": "ana@ejemplo.test",
    "celular": "+54 11 5555-0000",
    "bolsas[0][cantidad]": "2000",
    "bolsas[0][medida]": MEDIDAS[0],
    "bolsas[0][manija]": "Con manija",
    "bolsas[0][papel]": "Kraft marrón",
    "bolsas[0][logo]": "Sin logo",
    "mensaje": "Entrega en Pilar",
    "novedades": "Sí",
    "web": "",
    "t": "5000",
}


def _app(tmp_path: Path, nombre: str = "db") -> tuple[FastAPI, Ajustes]:
    ajustes = Ajustes(
        _env_file=None,  # type: ignore[call-arg]
        entorno="dev",
        ruta_base_datos=tmp_path / f"{nombre}.db",
        ruta_frontend=tmp_path / "sin-frontend",
        secreto_ip=SecretStr("secreto-de-prueba-de-sesenta-caracteres-aaaaaaaaaaaaaaaaaaaaaa"),
    )
    return crear_app(ajustes, reloj=RelojFijo()), ajustes


def _post(cliente: TestClient, ruta: str, campos: dict[str, str], **extra: Any) -> Any:
    datos = {**BASE, **campos}
    return cliente.post(ruta, files={k: (None, v) for k, v in datos.items()}, **extra)


def _filas(ajustes: Ajustes) -> int:
    with sqlite3.connect(ajustes.ruta_base_datos) as con:
        return int(con.execute("SELECT COUNT(*) FROM cotizaciones").fetchone()[0])


def test_get_enviar_php_redirige_como_api(tmp_path: Path) -> None:
    app, _ = _app(tmp_path)
    cliente = TestClient(app)
    compat = cliente.get("/enviar.php", follow_redirects=False)
    api = cliente.get("/api/cotizaciones", follow_redirects=False)
    assert compat.status_code == api.status_code == 303
    assert compat.headers["location"] == api.headers["location"] == "/index.html#cotizar"


def test_post_enviar_php_responde_igual_que_api(tmp_path: Path) -> None:
    casos: list[dict[str, str]] = [
        {},  # válido
        {"bolsas[0][cantidad]": "0"},  # 422
        {"web": "robot"},  # honeypot: 200 silencioso
        {"t": "400"},  # demasiado rápido: 200 silencioso
        {"email": "mal"},  # 422 por email
    ]
    for i, caso in enumerate(casos):
        app_compat, _ = _app(tmp_path, f"compat{i}")
        app_api, _ = _app(tmp_path, f"api{i}")
        compat = _post(TestClient(app_compat), "/enviar.php", caso, headers=JSON)
        api = _post(TestClient(app_api), "/api/cotizaciones", caso, headers=JSON)
        assert (compat.status_code, compat.json()) == (api.status_code, api.json()), caso


def test_sin_javascript_ambas_rutas_redirigen_igual(tmp_path: Path) -> None:
    for campos in ({}, {"bolsas[0][cantidad]": "0"}):
        app_compat, _ = _app(tmp_path, "c")
        app_api, _ = _app(tmp_path, "a")
        cabeceras = {"Accept": "text/html"}
        compat = _post(
            TestClient(app_compat), "/enviar.php", campos, headers=cabeceras, follow_redirects=False
        )
        api = _post(
            TestClient(app_api),
            "/api/cotizaciones",
            campos,
            headers=cabeceras,
            follow_redirects=False,
        )
        assert compat.status_code == api.status_code == 303
        assert compat.headers["location"] == api.headers["location"]


def test_ambas_rutas_comparten_la_idempotencia(tmp_path: Path) -> None:
    app, ajustes = _app(tmp_path)
    cliente = TestClient(app)
    primero = _post(cliente, "/enviar.php", {}, headers=JSON)
    segundo = _post(cliente, "/api/cotizaciones", {}, headers=JSON)  # mismo contenido
    assert primero.json() == segundo.json() == {"ok": True}
    assert _filas(ajustes) == 1


def test_ambas_rutas_comparten_el_limite_por_hora(tmp_path: Path) -> None:
    app, _ = _app(tmp_path)
    cliente = TestClient(app)
    codigos = []
    for i in range(3):
        codigos.append(
            _post(cliente, "/enviar.php", {"email": f"c{i}@ejemplo.test"}, headers=JSON).status_code
        )
    for i in range(3, 5):
        codigos.append(
            _post(
                cliente, "/api/cotizaciones", {"email": f"c{i}@ejemplo.test"}, headers=JSON
            ).status_code
        )
    assert codigos == [200] * 5
    assert (
        _post(cliente, "/enviar.php", {"email": "sexta@ejemplo.test"}, headers=JSON).status_code
        == 429
    )
    assert (
        _post(
            cliente, "/api/cotizaciones", {"email": "septima@ejemplo.test"}, headers=JSON
        ).status_code
        == 429
    )
