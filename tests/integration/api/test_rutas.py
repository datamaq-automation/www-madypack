# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/api/test_rutas.py
from __future__ import annotations

import logging
import sqlite3
import threading
import time
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from src.application.cotizaciones.dtos.cotizacion import CotizacionResponse
from src.infrastructure.fastapi.app import crear_app
from src.infrastructure.fastapi.dependencies.despachador import DespachadorEnHilos
from src.infrastructure.fastapi.routers.cotizaciones import _marca_de_error, motivo_de_error
from src.infrastructure.settings.config import Ajustes
from src.infrastructure.sqlite.repositories.sqlite import RepositorioSQLite

from tests.unit.application.fakes import CorreoEnMemoria, RelojFijo
from tests.unit.catalogo.vigente import MEDIDAS

FORMULARIO: dict[str, str] = {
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
JSON = {"Accept": "application/json"}


def _ajustes(tmp_path: Path, **cambios: Any) -> Ajustes:
    base: dict[str, Any] = {
        "entorno": "dev",
        "ruta_base_datos": tmp_path / "datos" / "test.db",
        "ruta_frontend": tmp_path / "public",
        "secreto_ip": "secreto-de-prueba-de-sesenta-caracteres-aaaaaaaaaaaaaaaaaaaaaa",
        "mail_habilitado": False,
    }
    return Ajustes(_env_file=None, **{**base, **cambios})  # type: ignore[call-arg]


def _cliente(tmp_path: Path, **kwargs: Any) -> tuple[TestClient, FastAPI, Ajustes]:
    ajustes = kwargs.pop("ajustes", None) or _ajustes(tmp_path)
    app = crear_app(ajustes, reloj=RelojFijo(), **kwargs)
    return TestClient(app), app, ajustes


def _envio(cliente: TestClient, campos: dict[str, str] | None = None, **extra: Any) -> Any:
    datos = {**FORMULARIO, **(campos or {})}
    archivos = {k: (None, v) for k, v in datos.items()}
    return cliente.post("/api/cotizaciones", files=archivos, **extra)


def _filas(ajustes: Ajustes) -> list[tuple[Any, ...]]:
    with sqlite3.connect(ajustes.ruta_base_datos) as con:
        return con.execute("SELECT * FROM cotizaciones").fetchall()


def test_salud(tmp_path: Path) -> None:
    cliente, _, _ = _cliente(tmp_path)
    respuesta = cliente.get("/api/health")
    assert respuesta.status_code == 200
    assert respuesta.json()["estado"] == "ok"


def test_salud_informa_el_commit_y_el_resumen_de_precios_sin_costos(tmp_path: Path) -> None:
    ajustes = _ajustes(tmp_path, commit="abcdef1234567890abcdef1234567890abcdef12")
    cliente, _, _ = _cliente(tmp_path, ajustes=ajustes)
    datos = cliente.get("/api/health").json()
    assert datos == {
        "estado": "ok",
        "commit": "abcdef1234567890abcdef1234567890abcdef12",
        "precios": {
            "fuente": "sin_precios",
            "combinaciones_con_valor": 0,
            "combinaciones": 88,
        },
    }


def test_medidas_son_la_fuente_de_verdad(tmp_path: Path) -> None:
    cliente, _, _ = _cliente(tmp_path)
    datos = cliente.get("/api/medidas").json()
    assert datos["medidas"] == list(MEDIDAS)
    assert datos["cantidad_minima"] == 1000


def test_envio_valido_responde_ok_y_guarda(tmp_path: Path) -> None:
    cliente, _, ajustes = _cliente(tmp_path)
    respuesta = _envio(cliente, headers=JSON)
    assert respuesta.status_code == 200
    assert respuesta.json()["ok"] is True
    assert len(_filas(ajustes)) == 1


def test_camino_sin_javascript_redirige_303(tmp_path: Path) -> None:
    cliente, _, ajustes = _cliente(tmp_path)
    respuesta = _envio(cliente, headers={"Accept": "text/html"}, follow_redirects=False)
    assert respuesta.status_code == 303
    assert respuesta.headers["location"] == "/index.html?enviado=1#cotizar"
    assert len(_filas(ajustes)) == 1


def test_camino_sin_javascript_con_error_redirige_con_marca_de_error(tmp_path: Path) -> None:
    cliente, _, _ = _cliente(tmp_path)
    respuesta = _envio(
        cliente,
        {"bolsas[0][cantidad]": "0"},
        headers={"Accept": "text/html"},
        follow_redirects=False,
    )
    assert respuesta.status_code == 303
    assert respuesta.headers["location"] == "/index.html?error=campos#cotizar"


@pytest.mark.parametrize(
    ("resultado", "motivo"),
    [
        (CotizacionResponse(ok=False, codigo=422, errores=("minimo",)), "minimo"),
        (CotizacionResponse(ok=False, codigo=422, errores=("verificacion",)), "verificacion"),
        (CotizacionResponse(ok=False, codigo=422, errores=("email",)), "campos"),
        (CotizacionResponse(ok=False, codigo=429), "limite"),
        (CotizacionResponse(ok=False, codigo=500, id=7), "servidor"),
        (CotizacionResponse(ok=True, codigo=200, id=7), ""),
    ],
)
def test_motivo_de_error_del_camino_sin_javascript(
    resultado: CotizacionResponse, motivo: str
) -> None:
    assert motivo_de_error(resultado) == motivo


def test_motivo_de_error_no_lleva_datos_personales() -> None:
    marca = _marca_de_error(
        motivo_de_error(CotizacionResponse(ok=False, codigo=422, errores=("email",)))
    )
    assert marca == "error=campos"


def test_get_al_endpoint_redirige_a_la_pagina(tmp_path: Path) -> None:
    cliente, _, _ = _cliente(tmp_path)
    respuesta = cliente.get("/api/cotizaciones", follow_redirects=False)
    assert respuesta.status_code == 303
    assert respuesta.headers["location"] == "/index.html#cotizar"


def test_validacion_responde_422_con_campos(tmp_path: Path) -> None:
    cliente, _, ajustes = _cliente(tmp_path)
    respuesta = _envio(
        cliente, {"bolsas[0][cantidad]": "0", "bolsas[0][medida]": "99 x 1 x 1 cm"}, headers=JSON
    )
    assert respuesta.status_code == 422
    assert respuesta.json() == {
        "ok": False,
        "errores": ["bolsas[0][cantidad]", "bolsas[0][medida]"],
    }
    assert _filas(ajustes) == []


def test_honeypot_responde_ok_sin_guardar(tmp_path: Path) -> None:
    cliente, _, ajustes = _cliente(tmp_path)
    respuesta = _envio(cliente, {"web": "algo"}, headers=JSON)
    assert respuesta.status_code == 200 and respuesta.json()["ok"] is True
    assert _filas(ajustes) == []


def test_envio_demasiado_rapido_responde_ok_sin_guardar(tmp_path: Path) -> None:
    cliente, _, ajustes = _cliente(tmp_path)
    respuesta = _envio(cliente, {"t": "400"}, headers=JSON)
    assert respuesta.json()["ok"] is True
    assert _filas(ajustes) == []


def test_limite_por_hora_responde_429(tmp_path: Path) -> None:
    cliente, _, _ = _cliente(tmp_path)
    codigos = [
        _envio(cliente, {"email": f"ana{i}@ejemplo.test"}, headers=JSON).status_code
        for i in range(6)
    ]
    assert codigos == [200, 200, 200, 200, 200, 429]


def test_el_429_lleva_retry_after_con_los_segundos_hasta_liberar_un_intento(tmp_path: Path) -> None:
    cliente, _, _ = _cliente(tmp_path)
    respuestas = [
        _envio(cliente, {"email": f"ana{i}@ejemplo.test"}, headers=JSON) for i in range(6)
    ]
    assert respuestas[-1].status_code == 429
    # Reloj fijo: los seis intentos son del mismo instante, así que se libera en la hora entera.
    assert respuestas[-1].headers["Retry-After"] == "3600"


def test_dentro_del_limite_no_hay_retry_after(tmp_path: Path) -> None:
    cliente, _, _ = _cliente(tmp_path)
    respuestas = [
        _envio(cliente, {"email": f"ana{i}@ejemplo.test"}, headers=JSON) for i in range(5)
    ]
    assert all(r.status_code == 200 for r in respuestas)
    assert all("retry-after" not in r.headers for r in respuestas)


def test_proxy_de_confianza_separa_clientes_por_x_forwarded_for(tmp_path: Path) -> None:
    ajustes = _ajustes(tmp_path, confiar_proxy=True)
    # La conexión directa viene de 127.0.0.1 (proxy de confianza por defecto).
    cliente = TestClient(crear_app(ajustes, reloj=RelojFijo()), client=("127.0.0.1", 50000))
    codigos = []
    for i in range(6):
        cabeceras = {**JSON, "X-Forwarded-For": f"203.0.113.{i}"}
        codigos.append(
            _envio(cliente, {"email": f"ana{i}@ejemplo.test"}, headers=cabeceras).status_code
        )
    assert codigos == [200] * 6


def test_sin_proxy_de_confianza_ignora_x_forwarded_for(tmp_path: Path) -> None:
    cliente, _, _ = _cliente(tmp_path)
    codigos = []
    for i in range(6):
        cabeceras = {**JSON, "X-Forwarded-For": f"198.51.100.{i}"}
        codigos.append(
            _envio(cliente, {"email": f"ana{i}@ejemplo.test"}, headers=cabeceras).status_code
        )
    assert codigos[-1] == 429


def test_idempotency_key_no_duplica_la_fila(tmp_path: Path) -> None:
    cliente, _, ajustes = _cliente(tmp_path)
    cabeceras = {**JSON, "Idempotency-Key": "reintento-0001"}
    _envio(cliente, {"bolsas[0][cantidad]": "2000"}, headers=cabeceras)
    _envio(cliente, {"bolsas[0][cantidad]": "3000"}, headers=cabeceras)
    assert len(_filas(ajustes)) == 1


def test_idempotency_key_invalida_se_ignora(tmp_path: Path) -> None:
    cliente, _, ajustes = _cliente(tmp_path)
    cabeceras = {**JSON, "Idempotency-Key": "corta"}
    _envio(cliente, {"bolsas[0][cantidad]": "2000"}, headers=cabeceras)
    _envio(cliente, {"bolsas[0][cantidad]": "3000"}, headers=cabeceras)
    assert len(_filas(ajustes)) == 2


def test_fallo_del_mail_responde_200_y_el_reintento_envia_sin_duplicar(tmp_path: Path) -> None:
    ajustes = _ajustes(
        tmp_path,
        mail_habilitado=True,
        mail_confirmacion=True,
        smtp_host="smtp.ejemplo.test",
        mail_remitente="web@ejemplo.test",
        mail_destino="contacto@ejemplo.test",
    )
    cabeceras = {**JSON, "Idempotency-Key": "envio-con-falla-01"}

    roto = _cliente(tmp_path, ajustes=ajustes, correo=CorreoEnMemoria({"madypack"}))[0]
    primero = _envio(roto, headers=cabeceras)
    assert primero.status_code == 200 and primero.json()["ok"] is True
    assert len(_filas(ajustes)) == 1

    correo = CorreoEnMemoria()
    sano = _cliente(tmp_path, ajustes=ajustes, correo=correo)[0]
    segundo = _envio(sano, headers=cabeceras)
    assert segundo.status_code == 200 and segundo.json()["ok"] is True
    assert len(_filas(ajustes)) == 1
    assert len(correo.enviados) == 2


class CorreoLento:
    """Simula un SMTP lento: cada envío tarda `demora` segundos."""

    def __init__(self, demora: float) -> None:
        self.demora = demora
        self.enviados: list[Any] = []

    def enviar(self, mensaje: Any) -> None:
        time.sleep(self.demora)
        self.enviados.append(mensaje)


class CorreoRetenido:
    """Simula un SMTP que no contesta hasta que la prueba lo suelta."""

    def __init__(self) -> None:
        self.soltar = threading.Event()
        self.vencidos = 0
        self.enviados: list[Any] = []

    def enviar(self, mensaje: Any) -> None:
        # El tope solo evita que la prueba quede colgada si la respuesta espera al envío.
        if not self.soltar.wait(timeout=10):
            self.vencidos += 1
            raise TimeoutError("el SMTP simulado no se soltó a tiempo")
        self.enviados.append(mensaje)


def test_la_respuesta_no_espera_al_smtp(tmp_path: Path) -> None:
    """#179: la respuesta sale con el SMTP todavía trabado y la cotización ya guardada; los mails
    llegan después en el despachador. Se comprueba el orden, no el reloj."""
    ajustes = _ajustes(
        tmp_path,
        mail_habilitado=True,
        mail_confirmacion=True,
        smtp_host="smtp.ejemplo.test",
        mail_remitente="web@ejemplo.test",
        mail_destino="contacto@ejemplo.test",
    )
    correo = CorreoRetenido()
    despachador = DespachadorEnHilos()
    app = crear_app(ajustes, reloj=RelojFijo(), correo=correo, despachador=despachador)
    cliente = TestClient(app)

    try:
        respuesta = _envio(cliente, headers=JSON)

        assert respuesta.status_code == 200 and respuesta.json()["ok"] is True
        assert correo.vencidos == 0 and not correo.enviados, "la respuesta esperó al SMTP"
        assert len(_filas(ajustes)) == 1
    finally:
        correo.soltar.set()
        despachador.drenar(timeout=10)
    assert len(correo.enviados) == 2  # MadyPack y la confirmación al cliente


def test_mail_deshabilitado_responde_ok_y_queda_pendiente(tmp_path: Path) -> None:
    cliente, _, ajustes = _cliente(tmp_path)
    assert _envio(cliente, headers=JSON).json()["ok"] is True
    estado_mail = _filas(ajustes)[0][16]
    assert estado_mail == "pendiente"


def test_ip_se_guarda_solo_como_hash(tmp_path: Path) -> None:
    cliente, _, ajustes = _cliente(tmp_path)
    _envio(cliente, headers=JSON)
    fila = _filas(ajustes)[0]
    assert "testclient" not in " ".join(str(v) for v in fila)
    assert len(fila[18]) == 64  # ip_hash: HMAC-SHA256 en hexadecimal


def test_logs_no_contienen_datos_personales(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    cliente, _, _ = _cliente(tmp_path)
    caplog.set_level(logging.DEBUG)
    _envio(cliente, {"email": "persona-real-de-prueba@ejemplo.test"}, headers=JSON)
    _envio(
        cliente, {"email": "otra-de-prueba@ejemplo.test", "bolsas[0][cantidad]": "1"}, headers=JSON
    )
    texto = "\n".join(r.getMessage() for r in caplog.records)
    assert "persona-real-de-prueba" not in texto
    assert "Ana Ficticia" not in texto


def test_frontend_no_se_sirve_en_produccion_por_defecto(tmp_path: Path) -> None:
    ajustes = _ajustes(tmp_path, entorno="prod")
    (tmp_path / "public").mkdir()
    (tmp_path / "public" / "index.html").write_text("<h1>web</h1>", encoding="utf-8")
    cliente, _, _ = _cliente(tmp_path, ajustes=ajustes)
    assert cliente.get("/").status_code == 404
    assert cliente.get("/api/health").status_code == 200


def test_frontend_se_sirve_con_el_flag_en_dev(tmp_path: Path) -> None:
    (tmp_path / "public").mkdir()
    (tmp_path / "public" / "index.html").write_text("<h1>web</h1>", encoding="utf-8")
    cliente, _, _ = _cliente(tmp_path)
    respuesta = cliente.get("/")
    assert respuesta.status_code == 200 and "web" in respuesta.text
    assert cliente.get("/api/health").json()["estado"] == "ok"


def test_repositorio_inyectable(tmp_path: Path) -> None:
    repo = RepositorioSQLite(tmp_path / "otro.db")
    app = crear_app(_ajustes(tmp_path), repositorio=repo, reloj=RelojFijo())
    assert TestClient(app).get("/api/health").status_code == 200


def test_cotizacion_guarda_origen_por_defecto(tmp_path: Path) -> None:
    cliente, _, ajustes = _cliente(tmp_path)
    respuesta = _envio(cliente, headers=JSON)
    assert respuesta.status_code == 200
    with sqlite3.connect(ajustes.ruta_base_datos) as con:
        con.row_factory = sqlite3.Row
        fila = con.execute("SELECT origen FROM cotizaciones").fetchone()
        assert fila["origen"] == "sin-marcar"


def test_cotizacion_guarda_origen_desde_configuracion(tmp_path: Path) -> None:
    ajustes = _ajustes(tmp_path, origen_cotizaciones="prueba")
    cliente, _, _ = _cliente(tmp_path, ajustes=ajustes)
    respuesta = _envio(cliente, headers=JSON)
    assert respuesta.status_code == 200
    with sqlite3.connect(ajustes.ruta_base_datos) as con:
        con.row_factory = sqlite3.Row
        fila = con.execute("SELECT origen FROM cotizaciones").fetchone()
        assert fila["origen"] == "prueba"


def test_medidas_expone_el_catalogo_sin_mixto(tmp_path: Path) -> None:
    cliente, _, _ = _cliente(tmp_path)
    datos = cliente.get("/api/medidas").json()
    assert datos["papeles"] == ["Kraft marrón", "Kraft blanco"]
    assert datos["manijas"] == ["Con manija", "Sin manija"]
    assert datos["logos"] == ["Sin logo", "Con logo"]


def test_formulario_con_las_diez_bolsas_entra_en_el_limite_de_campos(tmp_path: Path) -> None:
    """Es el formulario más largo que manda la página, con todos sus campos completos."""
    cliente, _, ajustes = _cliente(tmp_path)
    lineas: dict[str, str] = {}
    for i in range(10):
        lineas |= {
            f"bolsas[{i}][papel]": "Kraft blanco",
            f"bolsas[{i}][manija]": "Sin manija",
            f"bolsas[{i}][medida]": MEDIDAS[i],
            f"bolsas[{i}][logo]": "Con logo",
            f"bolsas[{i}][cantidad]": "100",
        }
    campos = {"empresa": "Empresa Ficticia", "celular": "1155550000", "mensaje": "x", **lineas}
    respuesta = _envio(cliente, campos, headers=JSON)
    assert respuesta.status_code == 200, respuesta.text
    assert len(_filas(ajustes)) == 1


def test_cotizacion_guarda_el_origen_de_la_visita(tmp_path: Path) -> None:
    cliente, _, ajustes = _cliente(tmp_path)
    respuesta = _envio(
        cliente,
        {
            "gclid": "Cj0KCQ_abc",
            "utm_source": "google",
            "utm_medium": "cpc",
            "utm_campaign": "bolsas-pilar",
            "pagina_entrada": "/",
        },
        headers=JSON,
    )
    assert respuesta.status_code == 200
    with sqlite3.connect(ajustes.ruta_base_datos) as con:
        fila = con.execute(
            "SELECT fuente, medio, campana, pagina_entrada, gclid FROM cotizaciones"
        ).fetchone()
    assert fila == ("google", "cpc", "bolsas-pilar", "/", "Cj0KCQ_abc")


def test_post_de_otro_sitio_se_rechaza_sin_guardar(tmp_path: Path) -> None:
    cliente, _, ajustes = _cliente(tmp_path)
    respuesta = _envio(
        cliente, headers={"Sec-Fetch-Site": "cross-site", "Accept": "application/json"}
    )
    assert respuesta.status_code == 403
    assert respuesta.json() == {"ok": False, "errores": ["origen"]}
    assert _filas(ajustes) == []


def test_post_de_otro_sitio_sin_javascript_vuelve_con_error(tmp_path: Path) -> None:
    cliente, _, ajustes = _cliente(tmp_path)
    respuesta = _envio(
        cliente,
        headers={"Sec-Fetch-Site": "cross-site", "Accept": "text/html"},
        follow_redirects=False,
    )
    assert respuesta.status_code == 303
    assert respuesta.headers["location"] == "/index.html?error=1#cotizar"
    assert _filas(ajustes) == []


@pytest.mark.parametrize("sitio", ["same-origin", "same-site", "none"])
def test_otros_valores_de_sec_fetch_site_se_aceptan(tmp_path: Path, sitio: str) -> None:
    cliente, _, ajustes = _cliente(tmp_path)
    respuesta = _envio(cliente, headers={"Sec-Fetch-Site": sitio, "Accept": "application/json"})
    assert respuesta.status_code == 200
    assert len(_filas(ajustes)) == 1


def test_sin_sec_fetch_site_se_acepta(tmp_path: Path) -> None:
    cliente, _, ajustes = _cliente(tmp_path)
    respuesta = _envio(cliente, headers={"Accept": "application/json"})
    assert respuesta.status_code == 200
    assert len(_filas(ajustes)) == 1


def test_camino_con_javascript_sin_tiempo_no_guarda(tmp_path: Path) -> None:
    cliente, _, ajustes = _cliente(tmp_path)
    respuesta = _envio(cliente, {"t": ""}, headers=JSON)
    assert respuesta.json()["ok"] is True
    assert _filas(ajustes) == []


def test_camino_con_javascript_con_tiempo_cero_no_guarda(tmp_path: Path) -> None:
    cliente, _, ajustes = _cliente(tmp_path)
    respuesta = _envio(cliente, {"t": "0"}, headers=JSON)
    assert respuesta.json()["ok"] is True
    assert _filas(ajustes) == []


def test_camino_sin_javascript_sin_tiempo_sigue_guardando(tmp_path: Path) -> None:
    cliente, _, ajustes = _cliente(tmp_path)
    respuesta = _envio(cliente, {"t": ""}, headers={"Accept": "text/html"}, follow_redirects=False)
    assert respuesta.status_code == 303
    assert respuesta.headers["location"] == "/index.html?enviado=1#cotizar"
    assert len(_filas(ajustes)) == 1


def test_camino_sin_javascript_con_tiempo_cero_sigue_guardando(tmp_path: Path) -> None:
    cliente, _, ajustes = _cliente(tmp_path)
    respuesta = _envio(cliente, {"t": "0"}, headers={"Accept": "text/html"}, follow_redirects=False)
    assert respuesta.status_code == 303
    assert len(_filas(ajustes)) == 1


def test_cotizacion_por_defecto_guarda_valor_estimado_null(tmp_path: Path) -> None:
    cliente, _, ajustes = _cliente(tmp_path)
    respuesta = _envio(cliente, headers=JSON)
    assert respuesta.status_code == 200
    with sqlite3.connect(ajustes.ruta_base_datos) as con:
        (valor,) = con.execute("SELECT valor_estimado FROM cotizaciones").fetchone()
    assert valor is None


def _id_guardado(ajustes: Ajustes) -> int:
    with sqlite3.connect(ajustes.ruta_base_datos) as con:
        (id_,) = con.execute("SELECT id FROM cotizaciones").fetchone()
    return int(id_)


def test_respuesta_del_post_trae_valor_null_e_id_sin_precio(tmp_path: Path) -> None:
    cliente, _, ajustes = _cliente(tmp_path)
    respuesta = _envio(cliente, headers=JSON)
    assert respuesta.status_code == 200
    assert respuesta.json() == {
        "ok": True,
        "valor_estimado": None,
        "id_transaccion": _id_guardado(ajustes),
    }


def test_respuesta_del_post_trae_el_valor_en_pesos_con_precio(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    class PreciosFijos:
        origen = "fijo"

        def precio_unitario(self, combinacion: object, cantidad: object) -> Decimal:
            return Decimal("100")

    class Configuracion:
        precios = PreciosFijos()

        def resumen(self) -> dict[str, object]:
            return {"fuente": "fija", "combinaciones_con_valor": 80, "combinaciones": 88}

    cliente, _, ajustes = _cliente(tmp_path, fuente_precios=Configuracion())
    cuerpo = _envio(cliente, headers=JSON).json()
    # 2000 unidades a 100 cada una: 200000, ya múltiplo de 100. Número entero en el JSON.
    assert cuerpo == {
        "ok": True,
        "valor_estimado": 200000,
        "id_transaccion": _id_guardado(ajustes),
    }
    assert isinstance(cuerpo["valor_estimado"], int)


def test_pedido_menor_a_mil_responde_422_y_no_deja_registro(tmp_path: Path) -> None:
    correo = CorreoEnMemoria()
    cliente, _, ajustes = _cliente(tmp_path, correo=correo)
    respuesta = _envio(cliente, {"bolsas[0][cantidad]": "999"}, headers=JSON)
    assert respuesta.status_code == 422
    assert respuesta.json() == {"ok": False, "errores": ["minimo"]}
    assert _filas(ajustes) == [] and correo.enviados == []


def test_pedido_de_exactamente_mil_se_acepta(tmp_path: Path) -> None:
    cliente, _, ajustes = _cliente(tmp_path)
    respuesta = _envio(cliente, {"bolsas[0][cantidad]": "1000"}, headers=JSON)
    assert respuesta.status_code == 200 and len(_filas(ajustes)) == 1


def test_varias_lineas_que_suman_mil_se_aceptan(tmp_path: Path) -> None:
    cliente, _, ajustes = _cliente(tmp_path)
    campos = {"bolsas[0][cantidad]": "400", "bolsas[1][cantidad]": "600"}
    assert _envio(cliente, campos, headers=JSON).status_code == 200
    assert len(_filas(ajustes)) == 1


def test_post_directo_sin_js_menor_a_mil_redirige_con_error_y_no_guarda(tmp_path: Path) -> None:
    correo = CorreoEnMemoria()
    cliente, _, ajustes = _cliente(tmp_path, correo=correo)
    respuesta = _envio(
        cliente,
        {"bolsas[0][cantidad]": "10"},
        headers={"Accept": "text/html"},
        follow_redirects=False,
    )
    assert respuesta.status_code == 303
    assert respuesta.headers["location"] == "/index.html?error=minimo#cotizar"
    assert _filas(ajustes) == [] and correo.enviados == []


def test_el_rechazo_por_minimo_se_cuenta_sin_datos_personales(tmp_path: Path) -> None:
    cliente, _, ajustes = _cliente(tmp_path)
    _envio(cliente, {"bolsas[0][cantidad]": "5"}, headers=JSON)
    with sqlite3.connect(ajustes.ruta_base_datos) as con:
        assert con.execute("SELECT motivo, cantidad FROM rechazos").fetchall() == [("minimo", 1)]


def test_al_apagar_la_app_se_espera_el_envio_en_curso(tmp_path: Path) -> None:
    """#179: el shutdown de la app drena el despachador: un envío en curso no se pierde."""
    ajustes = _ajustes(
        tmp_path,
        mail_habilitado=True,
        mail_confirmacion=True,
        smtp_host="smtp.ejemplo.test",
        mail_remitente="web@ejemplo.test",
        mail_destino="contacto@ejemplo.test",
    )
    correo = CorreoLento(demora=0.3)
    app = crear_app(ajustes, reloj=RelojFijo(), correo=correo, despachador=DespachadorEnHilos())
    with TestClient(app) as cliente:
        assert _envio(cliente, headers=JSON).status_code == 200
    # Al salir del bloque corre el shutdown: los dos mails ya salieron.
    assert len(correo.enviados) == 2
