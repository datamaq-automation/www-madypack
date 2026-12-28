# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/adapters/xubio/test_presupuestos_http.py
"""Presupuestos a la réplica: cuerpo, flag, respuestas y faltantes. Datos SIMULADO."""

import dataclasses
import io
import json
import urllib.error
from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from src.adapters.cotizaciones.gateways.xubio.clientes_http import _ClienteLeido
from src.adapters.cotizaciones.gateways.xubio.presupuestos_http import (
    ErrorPresupuestosXubio,
    MaestroFaltanteError,
    PresupuestosXubioHttpGateway,
    _LineaParaXubio,
    _PresupuestoParaXubio,
    _ProductoParaPresupuesto,
)

# Valores SIMULADO tomados del ejemplo de presupuesto 8101 de xubio-replica (no son de Xubio).
MAESTROS: dict[str, dict[str, Any]] = {
    "punto de venta": {"id": 1, "nombre": "principal", "codigo": "principal"},
    "depósito": {"id": 2001, "nombre": "bolsas a despachar", "codigo": "BAD"},
    "vendedor": {
        "vendedorId": 3001,
        "nombre": "SIMULADO",
        "apellido": "Vendedor",
        "esVendedor": 1,
        "activo": 1,
    },
    "lista de precios": {"id": 9101, "nombre": "lista vigente", "codigo": "LV"},
    "condición de pago": {"id": 1, "nombre": "contado", "codigo": "CO"},
    "provincia": {"provincia_id": 6, "codigo": "SIM-PV", "nombre": "SIMULADO", "pais": "SIMULADO"},
    "centro de costo": {"id": 3002, "nombre": "SIMULADO sin centro de costo", "codigo": "SIM-CC-0"},
}
CLIENTE = _ClienteLeido(
    cliente_id=4101, nombre="SIMULADO cliente", cuit="20-00000000-0", usr_code="SIM-CLI-4101"
)
PRODUCTO = _ProductoParaPresupuesto(
    productoid=91001, codigo="120819M100SML", nombre="SIMULADO bolsa"
)
PRESUPUESTO = _PresupuestoParaXubio(
    referencia="sim-presup-1",
    cliente=CLIENTE,
    lineas=(_LineaParaXubio(PRODUCTO, 1000, Decimal("12.50")),),
    fecha=date(2026, 12, 1),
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


def _cliente(
    respuesta: Any = None, error: int | None = None
) -> tuple[PresupuestosXubioHttpGateway, list[dict[str, Any]]]:
    enviados: list[dict[str, Any]] = []

    def abrir(pedido: Any, timeout: float) -> Any:
        enviados.append(json.loads(pedido.data.decode("utf-8")))
        if error is not None:
            raise urllib.error.HTTPError("http://x", error, "m", {}, io.BytesIO(b"{}"))  # type: ignore[arg-type]
        return _Respuesta(respuesta or {"externalId": "sim-presup-1"})

    adaptador = PresupuestosXubioHttpGateway(
        "http://replica.local",
        "token-prueba",
        escrituras_prueba=True,
        maestros=MAESTROS,
        abrir=abrir,
    )
    return adaptador, enviados


def test_sin_la_flag_no_envia_nada() -> None:
    adaptador = PresupuestosXubioHttpGateway(
        "http://replica.local",
        "t",
        escrituras_prueba=False,
        maestros=MAESTROS,
        abrir=lambda p, timeout: None,
    )
    with pytest.raises(ErrorPresupuestosXubio, match="deshabilitada"):
        adaptador.crear(PRESUPUESTO)


def test_el_cuerpo_tiene_los_19_obligatorios_y_los_maestros_resueltos() -> None:
    adaptador, enviados = _cliente()
    adaptador.crear(PRESUPUESTO)
    cuerpo = enviados[0]
    obligatorios = {
        "cliente",
        "condicionDePago",
        "cotizacion",
        "cotizacionListaDePrecio",
        "deposito",
        "descripcion",
        "externalId",
        "facturaNoExportacion",
        "fecha",
        "fechaVto",
        "listaDePrecio",
        "nombre",
        "numeroDocumento",
        "porcentajeComision",
        "probabilidad",
        "provincia",
        "puntoVenta",
        "transaccionProductoItems",
        "vendedor",
    }
    assert obligatorios <= set(cuerpo)
    assert cuerpo["deposito"]["id"] == 2001 and cuerpo["condicionDePago"] == 1
    assert cuerpo["provincia"] == {
        "provincia_id": 6,
        "codigo": "SIM-PV",
        "nombre": "SIMULADO",
        "pais": "SIMULADO",
    }


def test_el_vendedor_va_con_los_nombres_del_swagger_oficial() -> None:
    adaptador, enviados = _cliente()
    adaptador.crear(PRESUPUESTO)
    assert enviados[0]["vendedor"] == {
        "vendedorId": 3001,
        "nombre": "SIMULADO",
        "apellido": "Vendedor",
        "esVendedor": 1,
        "activo": 1,
    }


def test_un_vendedor_con_id_en_lugar_de_vendedorid_falla_antes_de_enviar() -> None:
    adaptador, enviados = _cliente()
    maestros = {**MAESTROS, "vendedor": {**MAESTROS["vendedor"], "vendedorId": None, "id": 3001}}
    with pytest.raises(MaestroFaltanteError, match="vendedor"):
        adaptador.crear(dataclasses.replace(PRESUPUESTO, maestros=maestros))
    assert enviados == []


def test_los_supuestos_son_explicitos_y_fechavto_es_fecha_mas_validez() -> None:
    adaptador, enviados = _cliente()
    adaptador.crear(PRESUPUESTO)
    assert enviados[0]["fechaVto"] == "2026-12-31"
    assert enviados[0]["probabilidad"] == 50 and enviados[0]["facturaNoExportacion"] is True


def test_el_item_lleva_producto_productoid_centro_y_totales() -> None:
    adaptador, enviados = _cliente()
    adaptador.crear(PRESUPUESTO)
    item = enviados[0]["transaccionProductoItems"][0]
    assert item["producto"] == {
        "ID": 91001,
        "nombre": "SIMULADO bolsa",
        "codigo": "120819M100SML",
        "id": 91001,
    }
    assert item["importe"] == 12500.0 and item["iva"] == 2625.0 and item["total"] == 15125.0
    assert item["centroDeCosto"]["id"] == 3002


def test_una_respuesta_201_o_200_devuelve_el_cuerpo() -> None:
    adaptador, _ = _cliente({"externalId": "sim-presup-1", "ID": 8101})
    assert adaptador.crear(PRESUPUESTO)["ID"] == 8101


@pytest.mark.parametrize(
    ("codigo", "mensaje"),
    [(401, "401"), (405, "405"), (409, "409"), (422, "422"), (500, "HTTP 500")],
)
def test_los_errores_de_la_replica_se_nombran_sin_mostrar_el_cuerpo(
    codigo: int, mensaje: str
) -> None:
    adaptador, _ = _cliente(error=codigo)
    with pytest.raises(ErrorPresupuestosXubio, match=mensaje) as info:
        adaptador.crear(PRESUPUESTO)
    assert "token-prueba" not in str(info.value)


def test_un_maestro_sin_id_o_inexistente_no_envia_un_dato_inventado() -> None:
    tabla = {**MAESTROS, "depósito": {"id": None, "nombre": "x"}}
    adaptador = PresupuestosXubioHttpGateway(
        "http://replica.local",
        "t",
        escrituras_prueba=True,
        maestros=tabla,
        abrir=lambda p, timeout: None,
    )
    with pytest.raises(MaestroFaltanteError, match="depósito"):
        adaptador.crear(PRESUPUESTO)


def test_un_producto_sin_productoid_falla_antes_de_enviar() -> None:
    sin_id = _ProductoParaPresupuesto(productoid=None, codigo="X", nombre=None)
    presupuesto = _PresupuestoParaXubio(
        "sim-2", CLIENTE, (_LineaParaXubio(sin_id, 1, Decimal("1")),), date(2026, 12, 1)
    )
    adaptador, enviados = _cliente()
    with pytest.raises(MaestroFaltanteError, match="productoid"):
        adaptador.crear(presupuesto)
    assert enviados == []


def test_un_maestro_sin_los_campos_de_provincia_falla_con_el_nombre_del_faltante() -> None:
    tabla = {**MAESTROS, "provincia": {"provincia_id": 6, "codigo": "SIM-PV"}}
    adaptador = PresupuestosXubioHttpGateway(
        "http://replica.local",
        "t",
        escrituras_prueba=True,
        maestros=tabla,
        abrir=lambda p, timeout: None,
    )
    with pytest.raises(MaestroFaltanteError, match="nombre, pais"):
        adaptador.crear(PRESUPUESTO)
