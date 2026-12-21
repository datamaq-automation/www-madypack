# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/composicion/test_fuentes_precios.py
"""Raíz de composición: elección de la fuente de precios por entorno, validación y resumen.

Datos ficticios en tmp_path (el YAML usa los datos de prueba del costeo).
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest
import yaml
from src.adapters.cotizaciones.gateways.precios.sin_precios import SinPreciosGateway
from src.application.precios.use_cases.precios_costo_mas_margen import PreciosCostoMasMargen
from src.infrastructure.composicion import fuentes_precios as fp

from tests.unit.presupuestador.costeo.test_costo_de_combinacion import DATOS

CLAVES_DEL_RESUMEN = {"fuente", "combinaciones_con_valor", "combinaciones"}


def _yaml_valido(tmp_path: Path) -> Path:
    datos = {**DATOS, "precios": {"margen": 0.3, "cantidad_de_referencia": 1000}}
    ruta = tmp_path / "parametros.yaml"
    ruta.write_text(yaml.safe_dump(datos, allow_unicode=True), encoding="utf-8")
    if os.name == "posix":
        ruta.chmod(0o600)
    return ruta


def test_sin_variable_rige_sin_precios() -> None:
    fuente = fp.elegir({})
    assert fuente.nombre == "sin_precios"
    assert isinstance(fuente.precios, SinPreciosGateway)


def test_costeador_yaml_con_un_archivo_valido(tmp_path: Path) -> None:
    fuente = fp.elegir(
        {fp.VARIABLE: "costeador_yaml", "PARAMETROS_COSTOS_RUTA": str(_yaml_valido(tmp_path))}
    )
    assert fuente.nombre == "costeador_yaml"
    assert isinstance(fuente.precios, PreciosCostoMasMargen)


def test_un_nombre_desconocido_impide_arrancar_y_lo_dice() -> None:
    with pytest.raises(
        fp.ConfiguracionInvalida, match="MADYPACK_FUENTE_PRECIOS='inventada'"
    ) as error:
        fp.elegir({fp.VARIABLE: "inventada"})
    assert "costeador_yaml" in str(error.value) and "sin_precios" in str(error.value)


@pytest.mark.parametrize("reservada", ["tabla_propia"])
def test_una_fuente_reservada_impide_arrancar_con_motivo(reservada: str) -> None:
    with pytest.raises(fp.ConfiguracionInvalida, match="no está implementada"):
        fp.elegir({fp.VARIABLE: reservada})


def test_un_yaml_que_no_existe_cae_a_sin_precios_y_queda_registrado(tmp_path: Path) -> None:
    fuente = fp.elegir(
        {
            fp.VARIABLE: "costeador_yaml",
            "PARAMETROS_COSTOS_RUTA": str(tmp_path / "no-esta.yaml"),
        }
    )
    assert fuente.nombre == "sin_precios"
    assert fuente.solicitada == "costeador_yaml"
    assert "no existe" in fuente.motivo_de_respaldo


def test_costeador_sin_la_variable_de_ruta_cae_a_sin_precios() -> None:
    fuente = fp.elegir({fp.VARIABLE: "costeador_yaml"})
    assert fuente.nombre == "sin_precios"
    assert "PARAMETROS_COSTOS_RUTA" in fuente.motivo_de_respaldo


@pytest.mark.skipif(os.name != "posix", reason="permisos POSIX")
def test_un_yaml_con_permisos_abiertos_cae_a_sin_precios(tmp_path: Path) -> None:
    ruta = _yaml_valido(tmp_path)
    ruta.chmod(0o644)
    fuente = fp.elegir({fp.VARIABLE: "costeador_yaml", "PARAMETROS_COSTOS_RUTA": str(ruta)})
    assert fuente.nombre == "sin_precios"


def test_resumen_de_sin_precios_no_tiene_valores() -> None:
    datos = fp.elegir({}).resumen()
    assert set(datos) == CLAVES_DEL_RESUMEN
    assert datos == {"fuente": "sin_precios", "combinaciones_con_valor": 0, "combinaciones": 88}


@pytest.mark.skipif(os.name != "posix", reason="permisos POSIX")
def test_resumen_del_costeador_cuenta_combinaciones_sin_revelar_costos(tmp_path: Path) -> None:
    fuente = fp.elegir(
        {fp.VARIABLE: "costeador_yaml", "PARAMETROS_COSTOS_RUTA": str(_yaml_valido(tmp_path))}
    )
    datos = fuente.resumen()
    assert set(datos) == CLAVES_DEL_RESUMEN
    assert datos["combinaciones"] == 88
    assert datos["combinaciones_con_valor"] == 88  # con datos ficticios completos
    assert "0.3" not in str(datos) and "margen" not in str(datos)


def test_el_resumen_muestra_la_solicitada_cuando_hubo_respaldo(tmp_path: Path) -> None:
    fuente = fp.elegir(
        {
            fp.VARIABLE: "costeador_yaml",
            "PARAMETROS_COSTOS_RUTA": str(tmp_path / "no-esta.yaml"),
        }
    )
    datos = fuente.resumen()
    assert datos["fuente"] == "sin_precios" and datos["solicitada"] == "costeador_yaml"
