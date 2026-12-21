# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/adapters/xubio/test_clientes_presupuestos_memoria.py
"""Puertos de clientes y presupuestos con adaptadores en memoria. Datos ficticios."""

from decimal import Decimal

import pytest
from src.adapters.cotizaciones.gateways.xubio.clientes_presupuestos_memoria import (
    ClientesMemoriaGateway,
    ConflictoDePresupuesto,
    PresupuestosMemoriaGateway,
)
from src.domain.cotizaciones.entities import (
    Cliente,
    LineaDePresupuesto,
    Presupuesto,
)

LINEA = LineaDePresupuesto("120819M100SML", 1000, Decimal("100.00"))


def _pre(referencia: str = "ref-1", cliente: str = "cli-1") -> Presupuesto:
    return Presupuesto(referencia, cliente, (LINEA,))


def test_un_cliente_se_crea_una_vez_y_se_busca_por_identificacion() -> None:
    clientes = ClientesMemoriaGateway()
    id_1 = clientes.crear(Cliente("Ejemplo SA", "30-00000000-0"))
    assert clientes.crear(Cliente("Otro nombre", "30-00000000-0")) == id_1
    assert clientes.buscar("30-00000000-0") == id_1
    assert clientes.buscar("20-99999999-9") is None


def test_un_presupuesto_repetido_con_la_misma_referencia_devuelve_el_mismo_id() -> None:
    presupuestos = PresupuestosMemoriaGateway()
    assert presupuestos.crear(_pre()) == presupuestos.crear(_pre())


def test_la_misma_referencia_con_otro_contenido_es_conflicto() -> None:
    presupuestos = PresupuestosMemoriaGateway()
    presupuestos.crear(_pre())
    with pytest.raises(ConflictoDePresupuesto):
        presupuestos.crear(_pre(cliente="cli-2"))


def test_referencias_distintas_dan_ids_distintos() -> None:
    presupuestos = PresupuestosMemoriaGateway()
    assert presupuestos.crear(_pre("a")) != presupuestos.crear(_pre("b"))
