# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/presupuestador/costeo/adaptadores/test_gastos_xubio.py
"""Traducción de AsientoContableManualBean con el fixture sintético de xubio-api."""

from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from src.adapters.costeo.gateways.gastos_xubio import AsientoInvalido, traducir_asiento
from src.domain.costeo.value_objects import CentroDeCosto, RenglonDeGasto

FIXTURE = {
    "externalId": "sint-001",
    "nombre": "Asiento sintético",
    "descripcion": "Ejemplo",
    "fecha": "2026-01-31",
    "numeroDocumento": "S-001",
    "asientoContableManualItem": [
        {
            "cuenta": {"codigo": "SINT-1"},
            "debeHaber": 1,
            "importe": 100.0,
            "descripcion": "Renglón sintético",
        }
    ],
}
CENTROS = {"PROD": CentroDeCosto.PRODUCCION}


def _traducir(bean: dict[str, Any]) -> list[RenglonDeGasto]:
    return traducir_asiento(bean, codigo_debe=1, codigo_haber=2, centros=CENTROS)


def test_el_fixture_se_traduce_a_un_renglon_de_debe() -> None:
    renglones = _traducir(FIXTURE)
    assert len(renglones) == 1
    assert renglones[0].periodo == date(2026, 1, 31)
    assert renglones[0].cuenta_codigo == "SINT-1"
    assert renglones[0].importe == Decimal("100.0")


def test_haber_resta_y_el_centro_se_mapea() -> None:
    bean = {
        **FIXTURE,
        "asientoContableManualItem": [
            {
                "cuenta": {"codigo": "SINT-2"},
                "debeHaber": 2,
                "importe": 40,
                "centroCosto": {"codigo": "PROD"},
            }
        ],
    }
    (renglon,) = _traducir(bean)
    assert renglon.importe == Decimal("-40")
    assert renglon.centro is CentroDeCosto.PRODUCCION


def test_un_debe_haber_sin_codigo_configurado_falla_y_no_se_adivina() -> None:
    bean = {
        **FIXTURE,
        "asientoContableManualItem": [{"cuenta": {"codigo": "X"}, "debeHaber": 9, "importe": 1}],
    }
    with pytest.raises(AsientoInvalido, match="debeHaber"):
        _traducir(bean)


@pytest.mark.parametrize("importe", [{}, {"importe": None}, {"importe": "100"}])
def test_un_renglon_sin_importe_falla_y_no_cuenta_cero(importe: dict[str, Any]) -> None:
    renglon = {"cuenta": {"codigo": "X"}, "debeHaber": 1, **importe}
    with pytest.raises(AsientoInvalido, match="importe"):
        _traducir({**FIXTURE, "asientoContableManualItem": [renglon]})


@pytest.mark.parametrize("renglones", [None, []])
def test_un_asiento_sin_renglones_falla(renglones: list[Any] | None) -> None:
    with pytest.raises(AsientoInvalido, match="renglones"):
        _traducir({**FIXTURE, "asientoContableManualItem": renglones})


def test_un_requerido_faltante_falla() -> None:
    bean = {k: v for k, v in FIXTURE.items() if k != "numeroDocumento"}
    with pytest.raises(AsientoInvalido, match="numeroDocumento"):
        _traducir(bean)


def test_un_centro_sin_mapear_falla() -> None:
    bean = {
        **FIXTURE,
        "asientoContableManualItem": [
            {
                "cuenta": {"codigo": "X"},
                "debeHaber": 1,
                "importe": 1,
                "centroCosto": {"codigo": "NUEVO"},
            }
        ],
    }
    with pytest.raises(AsientoInvalido, match="centro"):
        _traducir(bean)
