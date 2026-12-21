# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/api/test_ip_cliente.py
"""IP del cliente detrás de proxies de confianza: unitarias y, sobre todo, el límite por hora."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from src.infrastructure.fastapi.app import crear_app
from src.infrastructure.fastapi.dependencies.ip_cliente import (
    DESCONOCIDA,
    ip_del_cliente,
    parsear_redes,
)
from src.infrastructure.settings.config import Ajustes

from tests.unit.application.fakes import RelojFijo
from tests.unit.catalogo.vigente import MEDIDAS

CONFIANZA = parsear_redes("127.0.0.1,::1,10.0.0.0/8")


def _ip(conexion: str, xff: str | None, confiar: bool = True) -> str:
    return ip_del_cliente(conexion, xff, confiar, CONFIANZA)


# --- Unitarias ----------------------------------------------------------------------------------


def test_conexion_no_confiable_ignora_el_encabezado_falsificado() -> None:
    assert _ip("203.0.113.5", "1.2.3.4") == "203.0.113.5"


def test_proxy_de_confianza_sin_encabezado_usa_la_conexion() -> None:
    assert _ip("127.0.0.1", None) == "127.0.0.1"


def test_proxy_de_confianza_toma_el_ultimo_valor_no_confiable() -> None:
    # El cliente mandó "falsa"; Apache agregó la IP real al final.
    assert _ip("127.0.0.1", "9.9.9.9, 198.51.100.7") == "198.51.100.7"


def test_varios_saltos_de_proxy_se_saltan_de_derecha_a_izquierda() -> None:
    # 10.0.0.9 es proxy de confianza (10.0.0.0/8): se salta y se llega al visitante.
    assert _ip("127.0.0.1", "9.9.9.9, 198.51.100.7, 10.0.0.9") == "198.51.100.7"


def test_toda_la_cadena_de_proxies_cae_a_la_conexion() -> None:
    assert _ip("127.0.0.1", "10.0.0.1, 10.0.0.2") == "127.0.0.1"


def test_ipv6_del_visitante() -> None:
    assert _ip("::1", "2001:db8::5") == "2001:db8::5"


def test_ipv4_mapeada_en_ipv6_se_normaliza() -> None:
    assert _ip("::ffff:127.0.0.1", "::ffff:198.51.100.7") == "198.51.100.7"


@pytest.mark.parametrize(
    "xff",
    ["1.2.3.4, basura", "1.2.3.4:8080", "", " , ", "no-es-ip", "1.2.3.4,,5.6.7.8"],
)
def test_encabezado_malformado_se_ignora_entero(xff: str) -> None:
    assert _ip("127.0.0.1", xff) == "127.0.0.1"


def test_sin_confiar_proxy_se_ignora_el_encabezado() -> None:
    assert _ip("127.0.0.1", "198.51.100.7", confiar=False) == "127.0.0.1"


def test_conexion_que_no_es_ip_se_devuelve_tal_cual() -> None:
    assert _ip("testclient", "1.2.3.4") == "testclient"
    assert ip_del_cliente("", None, True, CONFIANZA) == DESCONOCIDA


def test_parsear_redes_rechaza_valores_invalidos() -> None:
    with pytest.raises(ValueError):
        parsear_redes("127.0.0.1,no-es-una-red")
    assert len(parsear_redes(" 127.0.0.1 , ::1 ,, 10.0.0.0/8 ")) == 3


def test_config_rechaza_proxies_invalidos() -> None:
    with pytest.raises(ValueError, match="PROXIES_CONFIABLES"):
        Ajustes(_env_file=None, entorno="dev", proxies_confiables="esto-no")  # type: ignore[call-arg]


# --- Integración: el límite por hora usa la IP correcta -----------------------------------------

FORMULARIO = {
    "nombre": "Ana Ficticia",
    "email": "ana@ejemplo.test",
    "bolsas[0][cantidad]": "2000",
    "bolsas[0][medida]": MEDIDAS[0],
    "novedades": "",
    "web": "",
    "t": "5000",
}


def _cliente(tmp_path: Path, peer: str) -> TestClient:
    ajustes = Ajustes(
        _env_file=None,  # type: ignore[call-arg]
        entorno="dev",
        ruta_base_datos=tmp_path / "t.db",
        ruta_frontend=tmp_path / "sin-frontend",
        secreto_ip=SecretStr("secreto-de-prueba-de-sesenta-caracteres-aaaaaaaaaaaaaaaaaaaaaa"),
        confiar_proxy=True,
    )
    return TestClient(crear_app(ajustes, reloj=RelojFijo()), client=(peer, 50000))


def _post(cliente: TestClient, email: str, xff: str | None) -> int:
    cabeceras = {"Accept": "application/json"}
    if xff is not None:
        cabeceras["X-Forwarded-For"] = xff
    datos = {**FORMULARIO, "email": email}
    respuesta = cliente.post(
        "/api/cotizaciones", files={k: (None, v) for k, v in datos.items()}, headers=cabeceras
    )
    return int(respuesta.status_code)


def test_desde_ip_no_confiable_el_xff_falsificado_no_cambia_el_limite(tmp_path: Path) -> None:
    cliente = _cliente(tmp_path, "203.0.113.5")
    codigos = [_post(cliente, f"p{i}@ejemplo.test", f"198.51.100.{i}") for i in range(6)]
    assert codigos[-1] == 429  # mismo peer real: el sexto cuenta igual aunque cambie el XFF


def test_desde_proxy_de_confianza_se_respeta_la_ip_del_visitante(tmp_path: Path) -> None:
    cliente = _cliente(tmp_path, "127.0.0.1")
    # Seis visitantes distintos detrás de Apache: ninguno debe quedar bloqueado.
    codigos = [_post(cliente, f"v{i}@ejemplo.test", f"198.51.100.{i}") for i in range(6)]
    assert codigos == [200] * 6
    # El mismo visitante, con otro X-Forwarded-For falsificado por la izquierda: sigue contando.
    assert _post(cliente, "mismo@ejemplo.test", "1.1.1.1, 198.51.100.1") == 200
    assert _post(cliente, "mismo2@ejemplo.test", "9.9.9.9, 198.51.100.1") == 200
    assert _post(cliente, "mismo3@ejemplo.test", "8.8.8.8, 198.51.100.1") == 200
    assert _post(cliente, "mismo4@ejemplo.test", "7.7.7.7, 198.51.100.1") == 200
    assert _post(cliente, "mismo5@ejemplo.test", "6.6.6.6, 198.51.100.1") == 429
