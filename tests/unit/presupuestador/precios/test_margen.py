# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/presupuestador/precios/test_margen.py
"""Políticas de margen: fijo pendiente, dinámico acotado. Valores ficticios."""

from decimal import Decimal

import pytest
from src.domain.precios.services import (
    AjusteLineal,
    MargenDinamico,
    MargenFijo,
    RotacionStock,
    TipoDeBolsa,
    UtilizacionPlanta,
)

D = Decimal
PISO, TECHO = D("0.10"), D("0.60")  # banda de ejemplo
DATOS = {"utilizacion": D("0.80"), "rotacion": D("4"), "tipo": D("1")}


def test_margen_fijo_sin_valor_es_pendiente() -> None:
    assert MargenFijo(None).margen(DATOS).valor is None


def test_margen_fijo_devuelve_su_valor() -> None:
    assert MargenFijo(D("0.30")).margen(DATOS).valor == D("0.30")


def test_sin_base_el_dinamico_es_pendiente() -> None:
    dinamico = MargenDinamico(None, [], PISO, TECHO)
    assert dinamico.margen(DATOS).valor is None


def test_una_variable_sin_parametros_deja_el_margen_pendiente() -> None:
    dinamico = MargenDinamico(D("0.30"), [UtilizacionPlanta()], PISO, TECHO)
    assert dinamico.margen(DATOS).valor is None


def test_la_variable_suma_su_ajuste_con_parametros() -> None:
    # Ejemplo: (0,80 - 0,70) * 0,10 = 0,01 de ajuste sobre base 0,30.
    util = UtilizacionPlanta(parametros=AjusteLineal("utilizacion", D("0.70"), D("0.10")))
    resultado = MargenDinamico(D("0.30"), [util], PISO, TECHO).margen(DATOS)
    assert resultado.valor == D("0.31") and resultado.recortado is False


def test_fuera_de_la_banda_se_recorta_y_se_informa() -> None:
    rot = RotacionStock(parametros=AjusteLineal("rotacion", D("0"), D("1")))  # ajuste de +4
    resultado = MargenDinamico(D("0.30"), [rot], PISO, TECHO).margen(DATOS)
    assert resultado.valor == TECHO and resultado.recortado is True


def test_por_debajo_del_piso_tambien_se_recorta() -> None:
    rot = RotacionStock(parametros=AjusteLineal("rotacion", D("10"), D("1")))  # ajuste de -6
    resultado = MargenDinamico(D("0.30"), [rot], PISO, TECHO).margen(DATOS)
    assert resultado.valor == PISO and resultado.recortado is True


def test_un_dato_faltante_deja_el_margen_pendiente() -> None:
    util = UtilizacionPlanta(parametros=AjusteLineal("utilizacion", D("0.70"), D("0.10")))
    resultado = MargenDinamico(D("0.30"), [util], PISO, TECHO).margen({})
    assert resultado.valor is None


def test_el_tipo_de_bolsa_usa_su_ajuste_cargado() -> None:
    tipo = TipoDeBolsa(ajustes_por_tipo={"1": D("0.02")})
    resultado = MargenDinamico(D("0.30"), [tipo], PISO, TECHO).margen(DATOS)
    assert resultado.valor == D("0.32")


def test_un_tipo_sin_ajuste_cargado_queda_pendiente() -> None:
    tipo = TipoDeBolsa()
    assert MargenDinamico(D("0.30"), [tipo], PISO, TECHO).margen(DATOS).valor is None


def test_la_banda_debe_ser_coherente() -> None:
    with pytest.raises(ValueError):
        MargenDinamico(D("0.30"), [], D("0.5"), D("0.1"))
