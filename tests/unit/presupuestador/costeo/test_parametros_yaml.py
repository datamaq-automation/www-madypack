# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/presupuestador/costeo/test_parametros_yaml.py
"""Cargador del YAML de parámetros: errores claros que no repiten valores. Datos ficticios."""

import os
from pathlib import Path
from typing import Any

import pytest
import yaml
from src.adapters.costeo.gateways.parametros_yaml import (
    ParametrosInvalidos,
    cargar_costeo,
    leer_parametros,
    ruta_desde_entorno,
)

from tests.unit.catalogo.vigente import PAPELES

from .test_costo_de_combinacion import DATOS

EJEMPLO = (
    Path(__file__).resolve().parents[4] / "docs" / "referencia" / "parametros-costos.ejemplo.yaml"
)


def _escribir(tmp_path: Path, contenido: str, modo: int = 0o600) -> Path:
    ruta = tmp_path / "parametros.yaml"
    ruta.write_text(contenido, encoding="utf-8")
    ruta.chmod(modo)
    return ruta


def test_la_ruta_sale_del_entorno_y_sin_la_variable_falla() -> None:
    assert ruta_desde_entorno({"PARAMETROS_COSTOS_RUTA": "/x/p.yaml"}) == Path("/x/p.yaml")
    with pytest.raises(ParametrosInvalidos, match="PARAMETROS_COSTOS_RUTA"):
        ruta_desde_entorno({})


def test_un_archivo_valido_carga_y_arma_los_parametros(tmp_path: Path) -> None:
    ruta = _escribir(tmp_path, yaml.safe_dump(DATOS, allow_unicode=True))
    costeo, combinacion = cargar_costeo(leer_parametros(ruta), PAPELES)
    assert costeo.solapa_cm() == 3 and combinacion.maquina() == "m1"


def test_sin_archivo_falla_de_forma_explicita(tmp_path: Path) -> None:
    with pytest.raises(ParametrosInvalidos, match="no existe"):
        leer_parametros(tmp_path / "no-esta.yaml")


@pytest.mark.skipif(os.name != "posix", reason="permisos POSIX")
def test_exige_permisos_0600(tmp_path: Path) -> None:
    with pytest.raises(ParametrosInvalidos, match="0600"):
        leer_parametros(_escribir(tmp_path, "solapa_cm: 3\n", modo=0o644))


def test_un_yaml_roto_no_cita_el_contenido(tmp_path: Path) -> None:
    ruta = _escribir(tmp_path, "secreto: [valor-secreto-123\n")
    with pytest.raises(ParametrosInvalidos) as error:
        leer_parametros(ruta)
    assert "valor-secreto-123" not in str(error.value)
    assert error.value.__cause__ is None and error.value.__suppress_context__


def test_una_seccion_desconocida_se_nombra_pero_no_su_valor(tmp_path: Path) -> None:
    ruta = _escribir(tmp_path, "margen_secreto: 999\n")
    with pytest.raises(ParametrosInvalidos, match="margen_secreto") as error:
        leer_parametros(ruta)
    assert "999" not in str(error.value)


def test_un_valor_invalido_nombra_el_parametro_y_no_el_valor() -> None:
    datos: dict[str, Any] = {**DATOS, "solapa_cm": "valor-malo-777"}
    with pytest.raises(ValueError, match="solapa_cm") as error:
        cargar_costeo(datos, PAPELES)
    assert "valor-malo-777" not in str(error.value)


def test_el_ejemplo_del_repo_se_rechaza_porque_todo_esta_pendiente() -> None:
    datos = yaml.safe_load(EJEMPLO.read_text(encoding="utf-8"))
    with pytest.raises(ValueError, match="PENDIENTE"):
        cargar_costeo(datos, PAPELES)
