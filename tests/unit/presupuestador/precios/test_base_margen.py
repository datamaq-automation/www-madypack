# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/presupuestador/precios/test_base_margen.py
"""Selector de la base del margen (decisión del dueño, 23/11/2026): completo por defecto, variable
disponible. Datos ficticios (los de tests/presupuestador/costeo)."""

from __future__ import annotations

import copy
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
import yaml
from src.adapters.precios.gateways.parametros_precios import ParametrosPreciosGateway
from src.application.precios.use_cases.precios_costo_mas_margen import PreciosCostoMasMargen
from src.domain.compartido.value_objects import Cantidad, Combinacion
from src.infrastructure.composicion.fuente_costo_mas_margen import precios_desde_archivo

from tests.unit.catalogo.vigente import CATALOGO
from tests.unit.presupuestador.costeo.test_costo_de_combinacion import DATOS

COMBINACION = CATALOGO.combinacion("Kraft marrón", "Sin manija", "12 x 8 x 19 cm", "Sin logo")


def _datos(base: str | None = None, referencia: int = 1000) -> dict[str, Any]:
    precios: dict[str, Any] = {"margen": 0.3, "cantidad_de_referencia": referencia}
    if base is not None:
        precios["base_margen"] = base
    return {**copy.deepcopy(DATOS), "precios": precios}


def _archivo(tmp_path: Path, datos: dict[str, Any]) -> Path:
    ruta = tmp_path / "parametros.yaml"
    ruta.write_text(yaml.safe_dump(datos, allow_unicode=True), encoding="utf-8")
    ruta.chmod(0o600)
    return ruta


def test_sin_base_declarada_el_margen_va_sobre_el_costo_completo() -> None:
    assert (
        ParametrosPreciosGateway.desde_mapa(_datos(), CATALOGO.cantidad_minima).base_margen
        == "completo"
    )


def test_la_base_variable_se_puede_elegir() -> None:
    assert (
        ParametrosPreciosGateway.desde_mapa(
            _datos("variable"), CATALOGO.cantidad_minima
        ).base_margen
        == "variable"
    )


@pytest.mark.parametrize("malo", ["marginal", "Completo", "", 1])
def test_una_base_invalida_se_rechaza_nombrando_el_parametro(malo: object) -> None:
    with pytest.raises(ValueError, match="base_margen") as error:
        ParametrosPreciosGateway.desde_mapa(_datos(malo), CATALOGO.cantidad_minima)  # type: ignore[arg-type]
    assert str(malo) == "" or str(malo) not in str(error.value)


class CostosFijos:
    def costo_variable(self, combinacion: Combinacion, bolsas: int) -> Decimal | None:
        return Decimal(10)

    def costo_completo(self, combinacion: Combinacion, bolsas: int) -> Decimal | None:
        return Decimal(20)


def test_la_fuente_aplica_el_margen_sobre_la_base_elegida() -> None:
    completo = PreciosCostoMasMargen(CostosFijos(), Decimal("0.5"), 1000, "completo")
    variable = PreciosCostoMasMargen(CostosFijos(), Decimal("0.5"), 1000, "variable")
    assert completo.precio_unitario(COMBINACION, Cantidad(1000)) == Decimal("30.00")
    assert variable.precio_unitario(COMBINACION, Cantidad(1000)) == Decimal("15.00")


def test_una_base_desconocida_en_la_fuente_no_arranca() -> None:
    with pytest.raises(ValueError, match="base del margen"):
        PreciosCostoMasMargen(CostosFijos(), Decimal("0.5"), 1000, "marginal")


def test_con_el_archivo_el_precio_sale_del_costo_completo_por_defecto(tmp_path: Path) -> None:
    fuente = precios_desde_archivo(_archivo(tmp_path, _datos()), CATALOGO)
    precio = fuente.precio_unitario(COMBINACION, Cantidad(500))
    costo = fuente._costos.costo_completo(COMBINACION, 500)
    assert precio is not None and costo is not None
    assert precio == (costo * Decimal("1.3")).quantize(Decimal("0.01"))


def test_el_completo_es_mayor_o_igual_que_el_variable_y_el_precio_lo_refleja(
    tmp_path: Path,
) -> None:
    completo = precios_desde_archivo(_archivo(tmp_path, _datos("completo")), CATALOGO)
    variable = precios_desde_archivo(_archivo(tmp_path, _datos("variable")), CATALOGO)
    for tirada in (500, 1000, 5000):
        pc = completo.precio_unitario(COMBINACION, Cantidad(tirada))
        pv = variable.precio_unitario(COMBINACION, Cantidad(tirada))
        assert pc is not None and pv is not None
        assert pc >= pv
    chica_c = completo.precio_unitario(COMBINACION, Cantidad(500))
    chica_v = variable.precio_unitario(COMBINACION, Cantidad(500))
    assert chica_c is not None and chica_v is not None
    assert chica_c > chica_v


def test_el_costo_variable_sigue_disponible_como_dato_informativo(tmp_path: Path) -> None:
    fuente = precios_desde_archivo(_archivo(tmp_path, _datos()), CATALOGO)
    costos = fuente._costos
    variable = costos.costo_variable(COMBINACION, 500)
    completo = costos.costo_completo(COMBINACION, 500)
    assert variable is not None and completo is not None
    assert 0 < variable <= completo
