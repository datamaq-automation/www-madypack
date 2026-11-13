"""La correspondencia combinación → producto de Xubio cubre el catálogo completo."""

import json
from pathlib import Path

import pytest

from catalogo.valores import todas_las_combinaciones
from cotizaciones.adapters.precios.correspondencia import (
    RUTA_POR_DEFECTO,
    CorrespondenciaInvalida,
    cargar_correspondencia,
)


def test_el_archivo_versionado_cubre_las_80_combinaciones_sin_productos_asignados() -> None:
    corr = cargar_correspondencia()
    combinaciones = list(todas_las_combinaciones())
    assert len(combinaciones) == 80
    assert all(corr.producto_id(c) is None for c in combinaciones)
    assert corr.lista_precio_id is None


def _copia(tmp_path: Path, cambio) -> Path:  # type: ignore[no-untyped-def]
    datos = json.loads(RUTA_POR_DEFECTO.read_text(encoding="utf-8"))
    cambio(datos)
    ruta = tmp_path / "c.json"
    ruta.write_text(json.dumps(datos), encoding="utf-8")
    return ruta


def test_asigna_producto_y_lista(tmp_path: Path) -> None:
    def cambio(d: dict) -> None:  # type: ignore[type-arg]
        d["lista_precio_id"] = 7
        d["productos"][0]["producto_id"] = 123

    corr = cargar_correspondencia(_copia(tmp_path, cambio))
    assert corr.lista_precio_id == 7
    assert corr.producto_id(next(iter(todas_las_combinaciones()))) == 123


def test_falta_una_combinacion(tmp_path: Path) -> None:
    ruta = _copia(tmp_path, lambda d: d["productos"].pop())
    with pytest.raises(CorrespondenciaInvalida, match="faltan 1"):
        cargar_correspondencia(ruta)


def test_combinacion_repetida(tmp_path: Path) -> None:
    ruta = _copia(tmp_path, lambda d: d["productos"].append(dict(d["productos"][0])))
    with pytest.raises(CorrespondenciaInvalida, match="repetida"):
        cargar_correspondencia(ruta)


def test_combinacion_fuera_del_catalogo(tmp_path: Path) -> None:
    ruta = _copia(tmp_path, lambda d: d["productos"][0].update(medida="1 x 1 x 1 cm"))
    with pytest.raises(CorrespondenciaInvalida, match="inválida"):
        cargar_correspondencia(ruta)


@pytest.mark.parametrize("malo", [0, -3, "12", True, 1.5])
def test_producto_id_invalido(tmp_path: Path, malo: object) -> None:
    ruta = _copia(tmp_path, lambda d: d["productos"][0].update(producto_id=malo))
    with pytest.raises(CorrespondenciaInvalida, match="producto_id"):
        cargar_correspondencia(ruta)
