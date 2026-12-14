# SPDX-License-Identifier: AGPL-3.0-or-later
"""«Escribinos» (SPEC 20): POST /api/consultas, con las mismas protecciones que /cotizaciones."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.api.test_rutas import JSON, _ajustes, _envio
from tests.api.test_rutas import _cliente as _cliente_base
from tests.application.fakes import CorreoEnMemoria

CONSULTA: dict[str, str] = {
    "nombre": "Ana Ficticia",
    "empresa": "",
    "email": "ana@ejemplo.test",
    "celular": "",
    "mensaje": "¿Hacen bolsas con fuelle de 12 cm?\nGracias",
    "web": "",
    "tipo_bolsa": "Bolsa de papel",
    "cantidad_aprox": "2000",
    "t": "5000",
}


def _cliente(tmp_path: Path, **kwargs: Any) -> Any:
    """Como _cliente de test_rutas, pero con el filtro del CTA activo: sin él no hay /consultas."""
    kwargs.setdefault("ajustes", _ajustes(tmp_path, ES_WHATSAPP=False))
    return _cliente_base(tmp_path, **kwargs)


def _consulta(cliente: TestClient, campos: dict[str, str] | None = None, **extra: Any) -> Any:
    datos = {**CONSULTA, **(campos or {})}
    return cliente.post("/api/consultas", files={k: (None, v) for k, v in datos.items()}, **extra)


def _columnas(ruta: Path, *nombres: str) -> list[tuple[Any, ...]]:
    with sqlite3.connect(ruta) as con:
        return con.execute(f"SELECT {', '.join(nombres)} FROM cotizaciones").fetchall()


def test_una_consulta_valida_se_guarda_con_canal_correo_y_sin_bolsas(tmp_path: Path) -> None:
    cliente, _, ajustes = _cliente(tmp_path)
    respuesta = _consulta(cliente, headers=JSON)
    assert respuesta.status_code == 200
    assert respuesta.json()["ok"] is True
    assert respuesta.json()["valor_estimado"] is None
    filas = _columnas(
        ajustes.ruta_base_datos, "canal_entrada", "cantidad", "comentarios", "valor_estimado"
    )
    assert filas == [
        (
            "correo",
            0,
            f"Tipo de bolsa: {CONSULTA['tipo_bolsa']}\n"
            f"Cantidad aproximada: {CONSULTA['cantidad_aprox']}\n\n{CONSULTA['mensaje']}",
            None,
        )
    ]


def test_sin_mensaje_responde_422(tmp_path: Path) -> None:
    cliente, _, ajustes = _cliente(tmp_path)
    respuesta = _consulta(cliente, {"mensaje": "  ", "email": "no-es-correo"}, headers=JSON)
    assert respuesta.status_code == 422
    assert respuesta.json() == {"ok": False, "errores": ["email", "mensaje"]}
    assert _columnas(ajustes.ruta_base_datos, "id") == []


def test_sin_javascript_vuelve_a_la_seccion_escribinos(tmp_path: Path) -> None:
    cliente, _, _ = _cliente(tmp_path)
    ok = _consulta(cliente, headers={"Accept": "text/html"}, follow_redirects=False)
    error = _consulta(
        cliente, {"mensaje": ""}, headers={"Accept": "text/html"}, follow_redirects=False
    )
    assert (ok.status_code, ok.headers["location"]) == (303, "/index.html?enviado=1#escribinos")
    assert error.headers["location"] == "/index.html?error=campos#escribinos"


def test_desde_otro_sitio_se_rechaza(tmp_path: Path) -> None:
    cliente, _, ajustes = _cliente(tmp_path)
    respuesta = _consulta(cliente, headers={**JSON, "Sec-Fetch-Site": "cross-site"})
    assert respuesta.status_code == 403
    sin_js = _consulta(cliente, headers={"Sec-Fetch-Site": "cross-site"}, follow_redirects=False)
    assert sin_js.headers["location"] == "/index.html?error=1#escribinos"
    assert _columnas(ajustes.ruta_base_datos, "id") == []


def test_honeypot_y_envio_rapido_no_guardan(tmp_path: Path) -> None:
    cliente, _, ajustes = _cliente(tmp_path)
    assert _consulta(cliente, {"web": "x"}, headers=JSON).json()["ok"] is True
    assert _consulta(cliente, {"t": "400"}, headers=JSON).json()["ok"] is True
    assert _columnas(ajustes.ruta_base_datos, "id") == []


def test_comparte_el_limite_por_hora_con_el_formulario(tmp_path: Path) -> None:
    cliente, _, _ = _cliente(tmp_path)
    codigos = [
        _consulta(cliente, {"email": f"ana{i}@ejemplo.test"}, headers=JSON).status_code
        for i in range(6)
    ]
    assert codigos == [200, 200, 200, 200, 200, 429]


def test_la_misma_clave_de_idempotencia_no_duplica(tmp_path: Path) -> None:
    cliente, _, ajustes = _cliente(tmp_path)
    cabeceras = {**JSON, "Idempotency-Key": "consulta-ficticia-01"}
    _consulta(cliente, headers=cabeceras)
    _consulta(cliente, headers=cabeceras)
    assert len(_columnas(ajustes.ruta_base_datos, "id")) == 1


def test_ventas_recibe_la_consulta_y_el_cliente_no_recibe_confirmacion(tmp_path: Path) -> None:
    ajustes = _ajustes(
        tmp_path,
        ES_WHATSAPP=False,
        mail_habilitado=True,
        mail_confirmacion=True,
        smtp_host="smtp.ejemplo.test",
        mail_remitente="web@ejemplo.test",
        mail_destino="contacto@ejemplo.test",
    )
    correo = CorreoEnMemoria()
    cliente = _cliente(tmp_path, ajustes=ajustes, correo=correo)[0]
    assert _consulta(cliente, {"mensaje": "<b>hola</b>"}, headers=JSON).json()["ok"] is True
    assert len(correo.enviados) == 1
    mensaje = correo.enviados[0]
    assert mensaje.destinatario == "contacto@ejemplo.test"
    assert mensaje.asunto == "Consulta web (Escribinos) · Ana Ficticia"
    assert mensaje.responder_a == "ana@ejemplo.test"
    assert "&lt;b&gt;hola&lt;/b&gt;" in mensaje.html and "<b>hola" not in mensaje.html
    assert "<b>hola</b>" in mensaje.texto
    assert _columnas(ajustes.ruta_base_datos, "estado_confirmacion") == [("no_aplica",)]


def test_sin_el_filtro_del_cta_la_ruta_no_existe_y_el_formulario_sigue_andando(
    tmp_path: Path,
) -> None:
    cliente, _, _ = _cliente_base(tmp_path)  # ES_WHATSAPP por defecto: true (sin ruta)
    assert _consulta(cliente, headers=JSON).status_code == 404
    assert _envio(cliente, headers=JSON).status_code == 200


def test_con_el_filtro_del_cta_la_ruta_existe(tmp_path: Path) -> None:
    cliente, _, _ = _cliente(tmp_path)
    assert _consulta(cliente, headers=JSON).status_code == 200


def test_el_backend_arranca_con_la_variable_ausente_y_con_los_dos_valores(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # ES_WHATSAPP=false es Chatwoot (con ruta); true o ausente es WhatsApp directo (sin ruta).
    for valor, hay_ruta in ((None, False), ("true", False), ("false", True)):
        if valor is None:
            monkeypatch.delenv("ES_WHATSAPP", raising=False)
        else:
            monkeypatch.setenv("ES_WHATSAPP", valor)
        carpeta = tmp_path / (valor or "ausente")
        cliente, _, _ = _cliente_base(carpeta)  # lee ES_WHATSAPP del entorno
        assert (_consulta(cliente, headers=JSON).status_code != 404) is hay_ruta
