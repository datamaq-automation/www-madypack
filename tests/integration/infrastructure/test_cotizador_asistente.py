# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/infrastructure/test_cotizador_asistente.py
"""Puerto de precio del asistente sobre la FuentePrecios del sitio (SPEC 20, T6)."""

from __future__ import annotations

from decimal import Decimal

import pytest
from src.domain.asistente.value_objects import Slots
from src.domain.compartido.value_objects import Cantidad, Combinacion
from src.infrastructure.fastapi.dependencies.cotizador_asistente import CotizadorConFuentePrecios

from tests.unit.application.fakes import PreciosFalsos
from tests.unit.catalogo.vigente import CATALOGO

COMBINACION = CATALOGO.combinacion(
    papel="Kraft blanco",
    manija="Con manija",
    medida="22 x 10 x 30 cm",
    logo="Sin logo",
)
COMPLETOS = Slots(
    cantidad=2000,
    medida="22 x 10 x 30 cm",
    papel="Kraft blanco",
    manija="Con manija",
    logo="Sin logo",
)


def test_calcula_el_total_redondeado_con_la_fuente_del_sitio() -> None:
    precios = PreciosFalsos({COMBINACION: Decimal("61.24")})
    assert CotizadorConFuentePrecios(precios, CATALOGO).precio(COMPLETOS) == Decimal(122500)
    assert precios.consultas == [(COMBINACION, 2000)]


def test_sin_precio_para_la_combinacion_da_none() -> None:
    assert CotizadorConFuentePrecios(PreciosFalsos({}), CATALOGO).precio(COMPLETOS) is None


def test_slots_incompletos_dan_none_sin_consultar() -> None:
    precios = PreciosFalsos({COMBINACION: Decimal(1)})
    incompletos = Slots(cantidad=2000, medida="22 x 10 x 30 cm")
    assert CotizadorConFuentePrecios(precios, CATALOGO).precio(incompletos) is None
    assert precios.consultas == []


class FuenteQueFalla:
    origen = "falla"

    def precio_unitario(self, combinacion: Combinacion, cantidad: Cantidad) -> Decimal | None:
        raise RuntimeError("caída")


def test_un_error_de_la_fuente_no_se_propaga() -> None:
    assert CotizadorConFuentePrecios(FuenteQueFalla(), CATALOGO).precio(COMPLETOS) is None


def test_un_valor_fuera_del_catalogo_da_none() -> None:
    raros = Slots(
        cantidad=2000,
        medida="99 x 99 cm",
        papel="Kraft blanco",
        manija="Con manija",
        logo="Sin logo",
    )
    assert CotizadorConFuentePrecios(PreciosFalsos({}), CATALOGO).precio(raros) is None


@pytest.mark.parametrize(
    "unitario", [Decimal("0"), Decimal("-61.24"), Decimal("NaN"), Decimal("61.237")]
)
def test_un_precio_unitario_no_utilizable_da_none(unitario: Decimal) -> None:
    # R11: sin centavos, negativo, cero o no finito, el asistente no muestra precio.
    precios = PreciosFalsos({COMBINACION: unitario})
    assert CotizadorConFuentePrecios(precios, CATALOGO).precio(COMPLETOS) is None
