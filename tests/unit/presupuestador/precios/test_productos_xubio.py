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


ARREGLO = [
    {
        "codigo": "120819M100SML",
        "nombre": "Bolsa sintética",
        "tasaIva": {"porcentaje": 21},
        "activo": True,
    },
    {
        "codigo": "DESC-120819",
        "nombre": "Descartable sintético",
        "unidadMedida": "UN",
        "categoria": "Descartables",
    },
]


def test_lee_el_arreglo_y_marca_como_none_lo_que_no_trae() -> None:
    productos = _cliente(ARREGLO).listar()
    assert [p.codigo for p in productos] == ["120819M100SML", "DESC-120819"]
    assert productos[0].unidad_medida is None and productos[0].categoria is None
    assert productos[0].tasa_iva == "21" and productos[0].activo is True
    assert productos[1].unidad_medida == "UN"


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
