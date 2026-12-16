# SPDX-License-Identifier: AGPL-3.0-or-later
"""Tests de captura de contacto desde MadyBot hacia `cotizaciones`, mails y Chatwoot (#340)."""

from __future__ import annotations

import sqlite3
from decimal import Decimal
from pathlib import Path
from typing import Any

from tests.api.test_rutas import _ajustes, _cliente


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
