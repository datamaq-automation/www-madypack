# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/presupuestador/precios/test_productos_xubio.py
"""Productos desde la réplica: arreglo u objeto, filtro del lado cliente, faltantes en None."""

import io
import json
import urllib.error
from typing import Any

import pytest
from src.adapters.precios.gateways.productos_xubio import (
    ErrorProductosXubio,
    ProductosXubioGateway,
)


class _Respuesta:
    def __init__(self, cuerpo: Any) -> None:
        self._cuerpo = json.dumps(cuerpo).encode("utf-8")

    def __enter__(self) -> "_Respuesta":
        return self

    def __exit__(self, *_: object) -> None:
        return None

    def read(self) -> bytes:
        return self._cuerpo


def _cliente(cuerpo: Any) -> ProductosXubioGateway:
    return ProductosXubioGateway(
        "http://replica.local", "token-prueba", abrir=lambda p, timeout: _Respuesta(cuerpo)
    )


# Forma de ProductoVentaBean en el swagger oficial 1.1 de Xubio. Datos sintéticos.
ARREGLO = [
    {
        "productoid": 91001,
        "codigo": "120819M100SML",
        "nombre": "Bolsa sintética",
        "unidadMedida": {"ID": 1, "codigo": "UN", "nombre": "Unidad"},
        "categoria": 3,
        "tasaIva": {"ID": 5, "codigo": "IVA21", "nombre": "IVA 21", "porcentaje": 21},
        "activo": 1,
    },
    {"codigo": "DESC-120819", "nombre": "Descartable sintético", "activo": 0},
]


def test_lee_la_forma_oficial() -> None:
    producto = _cliente(ARREGLO).listar()[0]
    assert producto.unidad_medida == "Unidad" and producto.categoria == "3"
    assert producto.tasa_iva == "21" and producto.productoid == 91001
    assert producto.activo is True


def test_un_producto_inactivo_no_se_confunde_con_un_dato_que_falta() -> None:
    assert _cliente(ARREGLO).listar()[1].activo is False


def test_marca_como_none_lo_que_no_trae_o_no_reconoce() -> None:
    producto = _cliente([{"codigo": "X", "activo": 7, "categoria": True}]).listar()[0]
    assert producto.unidad_medida is None and producto.categoria is None
    assert producto.activo is None and producto.productoid is None


def test_acepta_un_objeto_unico_ademas_del_arreglo() -> None:
    assert [p.codigo for p in _cliente(ARREGLO[0]).listar()] == ["120819M100SML"]


def test_el_filtro_por_codigo_se_hace_del_lado_cliente() -> None:
    encontrado = _cliente(ARREGLO).por_codigo("DESC-120819")
    assert encontrado is not None and encontrado.nombre == "Descartable sintético"
    assert _cliente(ARREGLO).por_codigo("NO-EXISTE") is None


def test_un_registro_sin_codigo_se_descarta() -> None:
    assert _cliente([{"nombre": "sin código"}, ARREGLO[0]]).listar()[0].codigo == "120819M100SML"


def test_un_401_no_muestra_el_token() -> None:
    def abrir(pedido: Any, timeout: float) -> Any:
        error = urllib.error.HTTPError("http://x", 401, "m", {}, io.BytesIO(b"{}"))  # type: ignore[arg-type]
        raise error

    cliente = ProductosXubioGateway("http://replica.local", "token-secreto", abrir=abrir)
    with pytest.raises(ErrorProductosXubio) as info:
        cliente.listar()
    assert "token-secreto" not in str(info.value)
    assert "XUBIO_API_TOKEN" in str(info.value)
