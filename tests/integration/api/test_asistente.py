# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/api/test_asistente.py
"""API del asistente (SPEC 20, PR 10b): apagada por defecto, Turnstile, límite por IP y tope."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

import pytest
from fastapi.testclient import TestClient
from src.application.asistente.use_cases.conversar import MAXIMO_MENSAJES

from tests.integration.api.test_rutas import _ajustes, _cliente
from tests.unit.catalogo.vigente import CATALOGO

URL = "/api/asistente/conversaciones"


def _con_asistente(tmp_path: Path, **cambios: Any) -> TestClient:
    ajustes = _ajustes(tmp_path, es_whatsapp=False, **cambios)
    return _cliente(tmp_path, ajustes=ajustes)[0]


def _iniciar(cliente: TestClient) -> str:
    respuesta = cliente.post(URL, json={})
    assert respuesta.status_code == 200
    return str(respuesta.json()["id"])


def _decir(cliente: TestClient, id_: str, texto: str) -> Any:
    return cliente.post(f"{URL}/{id_}/mensajes", json={"texto": texto})


def test_apagado_por_defecto_no_hay_rutas(tmp_path: Path) -> None:
    cliente, _, _ = _cliente(tmp_path)
    assert cliente.post(URL, json={}).status_code == 404


def test_una_conversacion_de_punta_a_punta_sin_precio_deriva(tmp_path: Path) -> None:
    cliente = _con_asistente(tmp_path)
    inicio = cliente.post(URL, json={}).json()
    assert inicio["ok"] is True
    assert inicio["respuesta"]["clave"] == "bienvenida"
    assert inicio["respuesta"]["opciones"] == []
    assert inicio["respuesta"]["dato"] is None
    assert isinstance(inicio["respuesta"]["texto"], str)
    assert inicio["respuesta"]["texto"] != ""
    id_ = inicio["id"]
    pedido = _decir(cliente, id_, "2000 bolsas blancas 22x30 con manija sin logo").json()
    assert (pedido["estado"], pedido["respuesta"]["clave"]) == ("confirmacion", "confirmar")
    assert pedido["respuesta"]["opciones"] == ["si", "no"]
    # Primero pide contacto; luego intenta calcular el precio y deriva si no hay fuente.
    contacto = _decir(cliente, id_, "si").json()
    assert (contacto["estado"], contacto["respuesta"]["clave"]) == ("contacto", "estado_contacto")
    cierre = _decir(cliente, id_, "Ana 11 5555-0000").json()
    assert (cierre["estado"], cierre["respuesta"]["clave"]) == ("derivada", "derivar_sin_precio")


def test_la_respuesta_nunca_repite_el_texto_del_cliente(tmp_path: Path) -> None:
    cliente = _con_asistente(tmp_path)
    id_ = _iniciar(cliente)
    respuesta = _decir(cliente, id_, "<script>alert(1)</script> ana@ejemplo.test")
    assert "script" not in respuesta.text and "ejemplo" not in respuesta.text


@pytest.mark.parametrize(
    "texto",
    ["   ", "\x00hola", "hola\x1b[31m", "\u202ehola", "ana\u200b@ejemplo.test", "hola\x07"],
)
def test_un_mensaje_con_caracteres_de_control_o_solo_espacios_da_422(
    tmp_path: Path, texto: str
) -> None:
    # R12: el texto del cliente se valida antes de llegar a la conversación.
    cliente = _con_asistente(tmp_path)
    assert _decir(cliente, _iniciar(cliente), texto).status_code == 422


def test_un_texto_con_saltos_y_tabulaciones_se_acepta(tmp_path: Path) -> None:
    cliente = _con_asistente(tmp_path)
    assert _decir(cliente, _iniciar(cliente), "2000 bolsas\n\tblancas").status_code == 200


def test_una_inyeccion_sql_no_afecta_la_base(tmp_path: Path) -> None:
    # R12: consultas parametrizadas; el texto del cliente nunca se ejecuta.
    cliente = _con_asistente(tmp_path)
    id_ = _iniciar(cliente)
    ataque = "'); DROP TABLE asistente_conversaciones; --"
    assert _decir(cliente, id_, ataque).status_code == 200
    assert _decir(cliente, id_, "2000 bolsas blancas 22x30 con manija sin logo").status_code == 200


def test_un_id_desconocido_da_404(tmp_path: Path) -> None:
    assert _decir(_con_asistente(tmp_path), "no-existe", "hola").status_code == 404


@pytest.mark.parametrize("texto", ["", "x" * 501])
def test_un_mensaje_vacio_o_largo_da_422(tmp_path: Path, texto: str) -> None:
    cliente = _con_asistente(tmp_path)
    assert _decir(cliente, _iniciar(cliente), texto).status_code == 422


def test_limite_de_conversaciones_por_hora(tmp_path: Path) -> None:
    cliente = _con_asistente(tmp_path, limite_conversaciones_hora=2)
    codigos = [cliente.post(URL, json={}).status_code for _ in range(3)]
    assert codigos == [200, 200, 429]


def test_el_limite_del_asistente_no_consume_el_del_formulario(tmp_path: Path) -> None:
    cliente = _con_asistente(tmp_path, limite_conversaciones_hora=1, limite_envios_hora=1)
    cliente.post(URL, json={})
    from tests.integration.api.test_rutas import JSON, _envio

    assert _envio(cliente, headers=JSON).status_code == 200


def test_tope_de_mensajes_por_conversacion(tmp_path: Path) -> None:
    cliente = _con_asistente(tmp_path)
    id_ = _iniciar(cliente)
    for _ in range(MAXIMO_MENSAJES):
        _decir(cliente, id_, "hola")
    ultimo = _decir(cliente, id_, "2000 bolsas").json()
    assert ultimo["respuesta"]["clave"] == "limite_mensajes"


class _Turnstile:
    def __init__(self, veredicto: Literal["valido", "invalido", "no_disponible"]) -> None:
        self.veredicto = veredicto

    def verificar(self, token: str, ip: str) -> Literal["valido", "invalido", "no_disponible"]:
        return self.veredicto


@pytest.mark.parametrize(
    ("veredicto", "codigo"), [("valido", 200), ("no_disponible", 200), ("invalido", 422)]
)
def test_turnstile_al_crear_la_conversacion(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, veredicto: Any, codigo: int
) -> None:
    from src.infrastructure.fastapi import app as modulo_app

    monkeypatch.setattr(modulo_app, "construir_verificador", lambda _a: _Turnstile(veredicto))
    cliente = _con_asistente(tmp_path)
    assert cliente.post(URL, json={"token": "t"}).status_code == codigo


def test_el_texto_sale_de_textos_yaml_con_el_dato() -> None:
    from fastapi import FastAPI
    from src.application.asistente.use_cases.conversar import Conversar
    from src.infrastructure.fastapi.routers.asistente.api import crear_router_asistente

    from tests.unit.application.fakes import RelojFijo
    from tests.unit.asistente.test_conversar import CotizadorFijo, RepoEnMemoria

    app = FastAPI()
    textos = {"bienvenida": "Hola", "confirmar": "Pedido: {dato}. ¿Va?"}
    conversar = Conversar(RepoEnMemoria(), CotizadorFijo(None), RelojFijo(), catalogo=CATALOGO)
    app.include_router(crear_router_asistente(conversar, lambda _r, _t: None, textos))
    cliente = TestClient(app)
    inicio = cliente.post(URL, json={}).json()
    assert inicio["respuesta"]["texto"] == "Hola"
    pedido = _decir(cliente, inicio["id"], "2000 bolsas blancas 22x30 con manija sin logo").json()
    assert pedido["respuesta"]["texto"] == (
        "Pedido: 2000 bolsas · Kraft blanco · 22 x 10 x 30 cm · Con manija · Sin logo. ¿Va?"
    )
    sin_texto = _decir(cliente, inicio["id"], "no").json()
    assert sin_texto["respuesta"]["texto"] == ""


def test_observabilidad_loguea_turnos_sin_pii_y_avisa_texto_vacio(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    import logging

    cliente = _con_asistente(tmp_path)
    with caplog.at_level(logging.INFO, logger="asistente.api"):
        id_ = _iniciar(cliente)
        _decir(cliente, id_, "quiero 500 bolsas kraft soy ana@ejemplo.test")
        cliente.post(f"{URL}/inexistente/mensajes", json={"texto": "hola"})

    registros = "\n".join(r.message for r in caplog.records)
    assert "asistente inicio" in registros
    assert "asistente turno" in registros
    assert "texto_vacio=False" in registros
    assert "asistente sesion no encontrada" in registros
    assert "ana@ejemplo.test" not in registros
    assert "500 bolsas kraft" not in registros


def test_modo_conservador_deriva_ambiguedad_y_plazo_informa_30_dias(tmp_path: Path) -> None:
    cliente = _con_asistente(tmp_path)
    id_ = _iniciar(cliente)
    plazo = _decir(cliente, id_, "cual es el plazo de entrega?").json()
    assert plazo["respuesta"]["clave"] == "faq_plazos"
    assert "30 días" in plazo["respuesta"]["texto"]
    for _ in range(3):
        ultimo = _decir(cliente, id_, "zzzz texto ambiguo").json()
    assert (ultimo["estado"], ultimo["respuesta"]["clave"]) == ("derivada", "derivar_no_entiende")
