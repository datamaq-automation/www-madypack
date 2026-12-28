# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/api/test_asistente_contacto.py
"""Tests de captura de contacto desde MadyBot hacia `cotizaciones`, mails y Chatwoot (#340)."""

from __future__ import annotations

import json
import sqlite3
from decimal import Decimal
from pathlib import Path
from typing import Any

from src.adapters.asistente.gateways.chatwoot_http import ChatwootHttpGateway

from tests.integration.api.test_rutas import _ajustes, _cliente


class _PreciosFijos:
    def precio_unitario(self, _comb: Any, _cant: Any) -> Decimal:
        return Decimal("150")


class _FuentePreciosFija:
    precios = _PreciosFijos()
    version = "v-test"

    def resumen(self) -> dict[str, object]:
        return {"version": "v-test"}


class _CorreoFalso:
    def __init__(self) -> None:
        self.enviados: list[Any] = []

    def enviar(self, mensaje: Any) -> None:
        self.enviados.append(mensaje)


URL = "/api/asistente/conversaciones"


def _avanzar_hasta_contacto(cliente: Any) -> str:
    id_ = str(cliente.post(URL, json={}).json()["id"])
    r1 = cliente.post(
        f"{URL}/{id_}/mensajes",
        json={"texto": "2000 bolsas blancas 22x30 con manija sin logo"},
    )
    assert r1.status_code == 200
    assert r1.json()["estado"] == "confirmacion"
    r2 = cliente.post(f"{URL}/{id_}/mensajes", json={"texto": "sí"})
    assert r2.status_code == 200
    assert r2.json()["estado"] == "contacto"
    return id_


def test_contacto_asistente_guarda_lead_envia_mails_y_no_guarda_pii_en_asistente(
    tmp_path: Path,
) -> None:
    correo = _CorreoFalso()
    ajustes = _ajustes(
        tmp_path,
        es_whatsapp=False,
        mail_habilitado=True,
        mail_confirmacion=True,
        smtp_host="smtp.ejemplo.test",
        mail_remitente="web@ejemplo.test",
        mail_destino="ventas@ejemplo.test",
    )
    cliente, _, _ = _cliente(
        tmp_path,
        ajustes=ajustes,
        correo=correo,
        fuente_precios=_FuentePreciosFija(),
    )
    id_ = _avanzar_hasta_contacto(cliente)

    resp = cliente.post(
        f"{URL}/{id_}/contacto",
        json={
            "nombre": "Ana Pérez",
            "email": "ana@ejemplo.test",
            "celular": "1155550000",
            "empresa": "Panadería Norte",
            "utm_source": "google",
        },
    )
    assert resp.status_code == 200
    cuerpo = resp.json()
    assert cuerpo["ok"] is True
    assert cuerpo["estado"] == "cierre"

    with sqlite3.connect(ajustes.ruta_base_datos) as con:
        cot = con.execute(
            "SELECT canal_entrada, nombre, email, empresa, fuente FROM cotizaciones"
        ).fetchall()
        asis = con.execute(
            "SELECT estado, slots FROM asistente_conversaciones WHERE id = ?",
            (id_,),
        ).fetchone()

    assert cot == [("asistente", "Ana Pérez", "ana@ejemplo.test", "Panadería Norte", "google")]
    assert len(correo.enviados) == 2
    assert asis is not None
    assert asis[0] == "cierre"
    assert "Ana" not in asis[1]
    assert "ana@ejemplo.test" not in asis[1]


def test_contacto_asistente_validacion_invalida_no_avanza_estado(tmp_path: Path) -> None:
    ajustes = _ajustes(tmp_path, es_whatsapp=False)
    cliente, _, _ = _cliente(tmp_path, ajustes=ajustes)
    id_ = _avanzar_hasta_contacto(cliente)

    resp = cliente.post(
        f"{URL}/{id_}/contacto",
        json={"nombre": "Ana", "email": "no-es-mail", "celular": "1155550000"},
    )
    assert resp.status_code == 422
    assert resp.json()["ok"] is False

    reintento = cliente.post(
        f"{URL}/{id_}/contacto",
        json={"nombre": "Ana", "email": "ana@ejemplo.test", "celular": "1155550000"},
    )
    assert reintento.status_code == 200
    with sqlite3.connect(ajustes.ruta_base_datos) as con:
        total = con.execute("SELECT COUNT(*) FROM cotizaciones").fetchone()[0]
    assert total == 1


def test_contacto_asistente_errores_404_y_409(tmp_path: Path) -> None:
    ajustes = _ajustes(tmp_path, es_whatsapp=False)
    cliente, _, _ = _cliente(tmp_path, ajustes=ajustes)

    assert (
        cliente.post(
            f"{URL}/inexistente/contacto",
            json={"nombre": "Ana", "email": "ana@ejemplo.test", "celular": "1155550000"},
        ).status_code
        == 404
    )

    id_ = str(cliente.post(URL, json={}).json()["id"])
    assert (
        cliente.post(
            f"{URL}/{id_}/contacto",
            json={"nombre": "Ana", "email": "ana@ejemplo.test", "celular": "1155550000"},
        ).status_code
        == 409
    )


def test_chatwoot_http_actualizar_contacto_envia_patch() -> None:
    llamadas: list[tuple[str, str, dict[str, Any]]] = []

    def transporte(req: Any, _timeout: float) -> tuple[int, bytes]:
        payload = json.loads(req.data.decode("utf-8"))
        llamadas.append((req.get_method(), req.full_url, payload))
        if req.full_url.endswith("/contacts"):
            return 200, b'{"source_id": "src-1"}'
        if req.full_url.endswith("/conversations"):
            return 200, b'{"id": 99}'
        return 200, b"{}"

    cw = ChatwootHttpGateway("https://cw.ejemplo.test", "inbox-1", transporte=transporte)
    cw.actualizar_contacto(
        "form-10",
        nombre="Ana",
        email="ana@ejemplo.test",
        celular="1155550000",
        atributos={"canal_entrada": "formulario", "cotizacion_id": 10},
    )

    metodos = [(m, u.split("/inbox-1")[1]) for m, u, _ in llamadas]
    assert metodos == [
        ("POST", "/contacts"),
        ("POST", "/contacts/src-1/conversations"),
        ("PATCH", "/contacts/src-1"),
    ]
    assert llamadas[-1][2]["email"] == "ana@ejemplo.test"
    assert llamadas[-1][2]["custom_attributes"]["cotizacion_id"] == 10


def test_contacto_asistente_derivada_sin_slots_persiste_en_cotizaciones(tmp_path: Path) -> None:
    ajustes = _ajustes(tmp_path, es_whatsapp=False)
    cliente, _, _ = _cliente(tmp_path, ajustes=ajustes)
    id_ = str(cliente.post(URL, json={}).json()["id"])
    derivo = cliente.post(f"{URL}/{id_}/mensajes", json={"texto": "quiero hablar con un asesor"})
    assert derivo.status_code == 200
    assert derivo.json()["estado"] == "derivada"

    resp = cliente.post(
        f"{URL}/{id_}/contacto",
        json={"nombre": "Luis Gómez", "email": "luis@ejemplo.test", "celular": "1155551111"},
    )
    assert resp.status_code == 200
    cuerpo = resp.json()
    assert cuerpo["estado"] == "cierre"

    with sqlite3.connect(ajustes.ruta_base_datos) as con:
        fila = con.execute("SELECT canal_entrada, nombre, email FROM cotizaciones").fetchone()
    assert fila == ("asistente", "Luis Gómez", "luis@ejemplo.test")
