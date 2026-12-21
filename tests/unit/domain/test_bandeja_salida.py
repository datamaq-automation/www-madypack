# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/domain/test_bandeja_salida.py
"""Bandeja de salida: idempotencia, conflicto, retroceso, alerta y purga. Datos ficticios."""

from datetime import datetime, timedelta

import pytest
from src.adapters.cotizaciones.gateways.bandeja.memoria import BandejaMemoriaGateway
from src.domain.cotizaciones.exceptions import ConflictoDeCuerpo
from src.domain.cotizaciones.services import proximo_intento
from src.domain.cotizaciones.value_objects import INTENTOS_MAXIMOS, Estado

AHORA = datetime(2026, 11, 29, 12, 0)
CUERPO = {"cliente": "ejemplo-1", "bolsas": 1000}  # ficticio


def test_encolar_dos_veces_el_mismo_cuerpo_no_duplica() -> None:
    bandeja = BandejaMemoriaGateway()
    primera = bandeja.encolar("cot-1", "presupuesto", CUERPO, AHORA)
    segunda = bandeja.encolar("cot-1", "presupuesto", dict(CUERPO), AHORA)
    assert primera.huella == segunda.huella
    assert len(bandeja.a_enviar(AHORA)) == 1


def test_la_misma_clave_con_otro_cuerpo_es_conflicto() -> None:
    bandeja = BandejaMemoriaGateway()
    bandeja.encolar("cot-1", "presupuesto", CUERPO, AHORA)
    with pytest.raises(ConflictoDeCuerpo):
        bandeja.encolar("cot-1", "presupuesto", {**CUERPO, "bolsas": 2000}, AHORA)


def test_el_fallo_reprograma_con_retroceso_creciente() -> None:
    assert proximo_intento(AHORA, 1) == AHORA + timedelta(seconds=60)
    assert proximo_intento(AHORA, 2) == AHORA + timedelta(seconds=120)
    assert proximo_intento(AHORA, 3) == AHORA + timedelta(seconds=240)
    assert proximo_intento(AHORA, 30) == AHORA + timedelta(hours=6)  # tope


def test_una_entrada_fallida_no_se_envia_antes_de_su_momento() -> None:
    bandeja = BandejaMemoriaGateway()
    bandeja.encolar("cot-1", "presupuesto", CUERPO, AHORA)
    bandeja.fallo("cot-1", AHORA, "red")
    assert bandeja.a_enviar(AHORA) == []
    assert len(bandeja.a_enviar(AHORA + timedelta(seconds=61))) == 1


def test_agotados_los_intentos_queda_fallida_con_alerta_y_sin_reintento() -> None:
    bandeja = BandejaMemoriaGateway()
    bandeja.encolar("cot-1", "presupuesto", CUERPO, AHORA)
    entrada = None
    for _ in range(INTENTOS_MAXIMOS):
        entrada = bandeja.fallo("cot-1", AHORA, "http-503")
    assert entrada is not None
    assert entrada.estado is Estado.FALLIDO and entrada.alerta is True
    assert bandeja.a_enviar(AHORA + timedelta(days=30)) == []


def test_confirmar_purga_el_cuerpo_y_deja_la_referencia() -> None:
    bandeja = BandejaMemoriaGateway()
    bandeja.encolar("cot-1", "presupuesto", CUERPO, AHORA)
    confirmada = bandeja.confirmar("cot-1", "PRES-ficticio-1")
    assert confirmada.estado is Estado.CONFIRMADO
    assert confirmada.cuerpo is None
    assert confirmada.referencia_externa == "PRES-ficticio-1"
    assert bandeja.a_enviar(AHORA + timedelta(days=1)) == []


def test_confirmar_sin_referencia_se_rechaza() -> None:
    bandeja = BandejaMemoriaGateway()
    bandeja.encolar("cot-1", "presupuesto", CUERPO, AHORA)
    with pytest.raises(ValueError):
        bandeja.confirmar("cot-1", "")


def test_a_enviar_respeta_el_limite_y_el_orden_por_antiguedad() -> None:
    bandeja = BandejaMemoriaGateway()
    for i in range(5):
        bandeja.encolar(f"cot-{i}", "presupuesto", {"n": i}, AHORA + timedelta(seconds=i))
    primeras = bandeja.a_enviar(AHORA + timedelta(minutes=1), limite=2)
    assert [e.clave_externa for e in primeras] == ["cot-0", "cot-1"]
