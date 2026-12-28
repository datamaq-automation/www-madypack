# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/presupuestador/precios/test_costo_mas_margen.py
"""Política costo + margen y generador de la lista de 80 precios. Valores ficticios."""

from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
import yaml
from src.adapters.precios.gateways.parametros_precios import ParametrosPreciosGateway
from src.application.precios.use_cases.precios_costo_mas_margen import PreciosCostoMasMargen
from src.domain.compartido.value_objects import Cantidad, Combinacion
from src.domain.precios.services import precio_con_margen

from tests.unit.catalogo.vigente import CATALOGO

from ..costeo.test_costo_de_combinacion import DATOS

MARGEN = "0.4321"
PARAMETROS: dict[str, Any] = {
    **DATOS,
    "precios": {"margen": MARGEN, "cantidad_de_referencia": 1000},
}


class CostosFijos:
    def __init__(self, costo: Decimal | None) -> None:
        self._costo = costo

    def costo_variable(self, combinacion: Combinacion, bolsas: int) -> Decimal | None:
        return self._costo

    def costo_completo(self, combinacion: Combinacion, bolsas: int) -> Decimal | None:
        return self._costo


def _nombre(c: Combinacion) -> str:
    return f"Bolsa de papel {c.papel}, {c.manija.lower()}, {c.medida.texto}, {c.logo.lower()}"


def _plantilla(orden: list[Combinacion] | None = None) -> dict[str, Any]:
    combinaciones = orden or list(CATALOGO.combinaciones())
    productos = [
        {
            "id": 91000 + i,
            "codigo": f"BOLSA-{i:03d}",
            "nombre": _nombre(c),
            "precio": None,
            "estado": "PENDIENTE",
        }
        for i, c in enumerate(combinaciones, 1)
    ]
    return {"simulado": True, "version": 1, "productos": productos}


def _archivo(tmp_path: Path, datos: dict[str, Any] = PARAMETROS) -> Path:
    ruta = tmp_path / "parametros-costos.yaml"
    ruta.write_text(yaml.safe_dump(datos, allow_unicode=True), encoding="utf-8")
    ruta.chmod(0o600)
    return ruta


def test_precio_es_costo_por_uno_mas_margen_con_centavos() -> None:
    assert precio_con_margen(Decimal("10"), Decimal("0.30")) == Decimal("13.00")
    assert precio_con_margen(Decimal("0.3726"), Decimal("0.4321")) == Decimal("0.53")


@pytest.mark.parametrize(("costo", "margen"), [("0", "0.3"), ("-1", "0.3"), ("5", "-0.1")])
def test_costo_o_margen_invalidos_se_rechazan(costo: str, margen: str) -> None:
    with pytest.raises(ValueError):
        precio_con_margen(Decimal(costo), Decimal(margen))


@pytest.mark.parametrize(("costo", "margen"), [("0.001", "0"), ("0.004", "0.1")])
def test_un_precio_que_redondea_a_cero_no_se_muestra(costo: str, margen: str) -> None:
    # R11: el motor no entrega un precio de 0,00 ni por debajo del costo: sin precio.
    c = next(iter(CATALOGO.combinaciones()))
    fuente = PreciosCostoMasMargen(CostosFijos(Decimal(costo)), Decimal(margen), 1000)
    assert fuente.precio_unitario(c, Cantidad(1000)) is None


def test_la_fuente_usa_la_cantidad_de_la_linea_y_none_si_no_hay_costo() -> None:
    c = next(iter(CATALOGO.combinaciones()))
    assert PreciosCostoMasMargen(CostosFijos(Decimal(10)), Decimal("0.5"), 1000).precio_unitario(
        c, Cantidad(2000)
    ) == Decimal("15.00")
    assert (
        PreciosCostoMasMargen(CostosFijos(None), Decimal("0.5"), 1000).precio_unitario(
            c, Cantidad(2000)
        )
        is None
    )


@pytest.mark.parametrize(
    "precios",
    [
        {"margen": "PENDIENTE", "cantidad_de_referencia": 1000},
        {"margen": "11", "cantidad_de_referencia": 1000},
        {"margen": "0.3", "cantidad_de_referencia": 999},
        {"margen": "0.3"},
    ],
)
def test_los_parametros_de_precios_invalidos_se_rechazan_sin_repetir_el_valor(
    precios: dict[str, Any],
) -> None:
    with pytest.raises(ValueError) as error:
        ParametrosPreciosGateway.desde_mapa({"precios": precios}, CATALOGO.cantidad_minima)
    assert "PENDIENTE" not in str(error.value) or "margen" in str(error.value)
    assert "11" not in str(error.value) and "999" not in str(error.value)


class CostosConBase:
    """Costo variable y completo distintos: el test sabe cuál usó la fuente."""

    def costo_variable(self, combinacion: Combinacion, bolsas: int) -> Decimal | None:
        return Decimal("10")

    def costo_completo(self, combinacion: Combinacion, bolsas: int) -> Decimal | None:
        return Decimal("20")


def test_la_base_por_defecto_del_margen_es_el_costo_completo() -> None:
    combinacion = next(iter(CATALOGO.combinaciones()))
    fuente = PreciosCostoMasMargen(CostosConBase(), Decimal("0.5"), 1000)
    assert fuente.precio_unitario(combinacion, Cantidad(1000)) == Decimal("30.00")
    variable = PreciosCostoMasMargen(CostosConBase(), Decimal("0.5"), 1000, base_margen="variable")
    assert variable.precio_unitario(combinacion, Cantidad(1000)) == Decimal("15.00")
