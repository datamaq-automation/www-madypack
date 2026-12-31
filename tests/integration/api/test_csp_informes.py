# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/api/test_csp_informes.py
"""La ruta de informes de la CSP cuenta sin guardar nada personal y con topes (#50)."""

from __future__ import annotations

import json
import sqlite3
from datetime import date
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient
from src.application.csp.use_cases.registrar_informes import (
    PEDIDOS_POR_MINUTO,
    RegistrarInformesUseCase,
)
from src.domain.csp.services import destino_de
from src.infrastructure.fastapi.app import crear_app
from src.infrastructure.fastapi.routers.csp import RUTA, crear_router_csp
from src.infrastructure.settings.config import Ajustes
from src.infrastructure.sqlite.repositories.csp import MAX_DESTINOS_POR_DIA, ConteosCspSQLite

from tests.unit.application.fakes import RelojFijo

VIEJO = {"content-type": "application/csp-report"}
NUEVO = {"content-type": "application/reports+json"}


def _cliente(tmp_path: Path) -> tuple[TestClient, ConteosCspSQLite]:
    conteos = ConteosCspSQLite(tmp_path / "csp.db")
    app = FastAPI()
    app.include_router(crear_router_csp(RegistrarInformesUseCase(conteos, RelojFijo())))
    return TestClient(app), conteos


def _informe(bloqueado: str, directiva: str = "img-src") -> str:
    return json.dumps(
        {
            "csp-report": {
                "effective-directive": directiva,
                "blocked-uri": bloqueado,
                "document-uri": "https://sitio.test/?correo=persona@ejemplo.test",
                "script-sample": "secreto-de-muestra",
                "source-file": "https://sitio.test/privado.js",
            }
        }
    )


def test_cuenta_los_dos_formatos_y_no_guarda_nada_personal(tmp_path: Path) -> None:
    cliente, conteos = _cliente(tmp_path)
    viejo = _informe("https://usuario:clave@malo.test/ruta?correo=persona@ejemplo.test")
    nuevo = json.dumps(
        [
            {
                "type": "csp-violation",
                "url": "https://sitio.test/?correo=persona@ejemplo.test",
                "user_agent": "navegador-x",
                "body": {"effectiveDirective": "script-src-elem", "blockedURL": "inline"},
            }
        ]
    )
    assert cliente.post(RUTA, content=viejo, headers=VIEJO).status_code == 204
    assert cliente.post(RUTA, content=viejo, headers=VIEJO).status_code == 204
    assert cliente.post(RUTA, content=nuevo, headers=NUEVO).status_code == 204
    assert {fila[1:] for fila in conteos.resumen()} == {
        ("img-src", "malo.test", 2),
        ("script-src-elem", "inline", 1),
    }
    guardado = "\n".join(sqlite3.connect(tmp_path / "csp.db").iterdump())
    for dato in ("persona", "clave", "ruta", "navegador-x", "secreto", "privado", "sitio.test"):
        assert dato not in guardado, dato


def test_descarta_basura_y_cuerpos_grandes(tmp_path: Path) -> None:
    cliente, conteos = _cliente(tmp_path)
    for cuerpo in ("no es json", "[" * 5000, _informe("https://a.test", "inventada"), "{}"):
        assert cliente.post(RUTA, content=cuerpo, headers=VIEJO).status_code == 204
    assert cliente.post(RUTA, content="x" * 20_000, headers=VIEJO).status_code == 413
    assert cliente.post(RUTA, content="{}").status_code == 415
    assert conteos.resumen() == []


def test_tope_de_pedidos_por_minuto(tmp_path: Path) -> None:
    cliente, conteos = _cliente(tmp_path)
    for _ in range(PEDIDOS_POR_MINUTO + 5):
        cliente.post(RUTA, content=_informe("https://a.test"), headers=VIEJO)
    assert conteos.resumen()[0][3] == PEDIDOS_POR_MINUTO


def test_tope_de_destinos_y_borrado_a_los_90_dias(tmp_path: Path) -> None:
    conteos = ConteosCspSQLite(tmp_path / "csp.db")
    hoy = date(2026, 1, 1)
    conteos.sumar(hoy, [("img-src", f"d{i}.test") for i in range(MAX_DESTINOS_POR_DIA + 50)])
    destinos = {fila[2] for fila in conteos.resumen()}
    assert len(destinos) == MAX_DESTINOS_POR_DIA + 1 and "otro" in destinos
    assert conteos.purgar(date(2026, 4, 1)) == 0
    assert conteos.purgar(date(2026, 4, 2)) == MAX_DESTINOS_POR_DIA + 1


def test_destinos_que_no_son_un_nombre_de_sitio() -> None:
    assert destino_de("chrome-extension://abcdef/x.js") == "extension"
    assert destino_de("data:image/png;base64,AAAA") == "data"
    for raro in ("https://192.0.2.7/x", "https://[", "correo@ejemplo.test", None):
        assert destino_de(raro) == "otro"


def test_la_app_solo_monta_la_ruta_encendida(tmp_path: Path) -> None:
    # Apagada, el POST cae en el frontend estático, que solo admite GET.
    for encendida, esperado in ((False, 405), (True, 204)):
        ajustes = Ajustes(
            _env_file=None,  # type: ignore[call-arg]
            entorno="dev",
            ruta_base_datos=tmp_path / "base.db",
            csp_informes_habilitado=encendida,
        )
        respuesta = TestClient(crear_app(ajustes)).post(RUTA, content="{}", headers=VIEJO)
        assert respuesta.status_code == esperado
