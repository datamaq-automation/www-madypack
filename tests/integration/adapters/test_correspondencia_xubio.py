# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/adapters/test_correspondencia_xubio.py
"""La correspondencia combinación → producto de Xubio cubre el catálogo completo."""

import json
from pathlib import Path

import pytest
from src.adapters.cotizaciones.gateways.precios.correspondencia import (
    RUTA_POR_DEFECTO,
    CorrespondenciaInvalida,
    cargar_correspondencia,
)

from tests.unit.catalogo.vigente import CATALOGO


def test_el_archivo_versionado_asigna_un_codigo_unico_a_cada_una_de_las_80() -> None:
    corr = cargar_correspondencia(CATALOGO)
    combinaciones = list(CATALOGO.combinaciones())
    assert len(combinaciones) == 88
    codigos = [corr.codigo(c) for c in combinaciones]
    assert all(c and c.startswith("BOLSA-") for c in codigos)
    assert len(set(codigos)) == 88
    assert corr.lista_precio_id == 9101
    assert all(corr.producto_id(c) is None for c in combinaciones)  # informativo, sin asignar


def _copia(tmp_path: Path, cambio) -> Path:  # type: ignore[no-untyped-def]
    datos = json.loads(RUTA_POR_DEFECTO.read_text(encoding="utf-8"))
    cambio(datos)
    ruta = tmp_path / "c.json"
    ruta.write_text(json.dumps(datos), encoding="utf-8")
    return ruta


def test_el_producto_id_real_es_informativo_y_la_lista_se_cambia(tmp_path: Path) -> None:
    def cambio(d: dict) -> None:  # type: ignore[type-arg]
        d["lista_precio_id"] = 7
        d["productos"][0]["producto_id"] = 123

    corr = cargar_correspondencia(CATALOGO, _copia(tmp_path, cambio))
    primera = next(iter(CATALOGO.combinaciones()))
    assert corr.lista_precio_id == 7
    assert corr.producto_id(primera) == 123
    assert corr.codigo(primera) == "BOLSA-001"


def test_falta_una_combinacion(tmp_path: Path) -> None:
    ruta = _copia(tmp_path, lambda d: d["productos"].pop())
    with pytest.raises(CorrespondenciaInvalida, match="faltan 1"):
        cargar_correspondencia(CATALOGO, ruta)


def test_combinacion_repetida(tmp_path: Path) -> None:
    ruta = _copia(tmp_path, lambda d: d["productos"].append(dict(d["productos"][0])))
    with pytest.raises(CorrespondenciaInvalida, match="repetida"):
        cargar_correspondencia(CATALOGO, ruta)


def test_combinacion_fuera_del_catalogo(tmp_path: Path) -> None:
    ruta = _copia(tmp_path, lambda d: d["productos"][0].update(medida="1 x 1 x 1 cm"))
    with pytest.raises(CorrespondenciaInvalida, match="inválida"):
        cargar_correspondencia(CATALOGO, ruta)


@pytest.mark.parametrize("malo", [0, -3, "12", True, 1.5])
def test_producto_id_invalido(tmp_path: Path, malo: object) -> None:
    ruta = _copia(tmp_path, lambda d: d["productos"][0].update(producto_id=malo))
    with pytest.raises(CorrespondenciaInvalida, match="producto_id"):
        cargar_correspondencia(CATALOGO, ruta)


@pytest.mark.parametrize("malo", ["BOLSA-1", "bolsa-001", "BOLSA-0001", None, 1])
def test_codigo_mal_formado(tmp_path: Path, malo: object) -> None:
    ruta = _copia(tmp_path, lambda d: d["productos"][0].update(codigo=malo))
    with pytest.raises(CorrespondenciaInvalida, match="codigo"):
        cargar_correspondencia(CATALOGO, ruta)


def test_codigo_repetido(tmp_path: Path) -> None:
    ruta = _copia(tmp_path, lambda d: d["productos"][1].update(codigo=d["productos"][0]["codigo"]))
    with pytest.raises(CorrespondenciaInvalida, match="repetido"):
        cargar_correspondencia(CATALOGO, ruta)


def test_el_sku_de_cada_combinacion_es_el_de_la_funcion_de_skus() -> None:
    from src.domain.precios.services import sku_de_combinacion

    corr = cargar_correspondencia(CATALOGO)
    for combinacion in CATALOGO.combinaciones():
        esperado = sku_de_combinacion(
            papel=combinacion.papel,
            medida=combinacion.medida.texto,
            manija=combinacion.manija,
            logo=combinacion.logo,
        )
        assert corr.sku(combinacion) == esperado
