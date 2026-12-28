# SPDX-License-Identifier: AGPL-3.0-or-later
# src/adapters/cotizaciones/gateways/xubio/presupuestos_http.py
"""Adaptador de presupuestos hacia la réplica (POST /API/1.1/presupuestoBean).

Escribe solo con la flag de escritura de prueba (sin ella, la réplica responde 405).
Los maestros se resuelven por nombre lógico desde una tabla inyectada (los reales: fuera del repo).
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from src.adapters.cotizaciones.gateways.xubio.clientes_http import _ClienteLeido

RUTA = "/API/1.1/presupuestoBean"
CAMPOS_MAESTRO: dict[str, tuple[str, ...]] = {
    "provincia": ("provincia_id", "codigo", "nombre", "pais"),
    "vendedor": ("vendedorId", "nombre", "apellido", "esVendedor", "activo"),
}
# Nombre del id de cada maestro: el swagger oficial no usa «id» en provincia ni en vendedor.
CAMPO_ID = {"provincia": "provincia_id", "vendedor": "vendedorId"}


class ErrorPresupuestosXubio(RuntimeError):
    """El presupuesto no se pudo escribir o falta un dato. Nunca se envía un dato inventado."""


class MaestroFaltanteError(ErrorPresupuestosXubio):
    """Un nombre lógico no está en la tabla, no tiene id o le faltan campos."""


@dataclass(frozen=True, slots=True)
class _Supuestos:
    """Valores de negocio sin dato real: supuestos, a confirmar con el dueño y con Xubio real."""

    validez_dias: int = 30
    probabilidad: int = 50
    porcentaje_comision: Decimal = Decimal("0")
    factura_no_exportacion: bool = True
    alicuota_iva: Decimal = Decimal("0.21")  # el IVA va en el campo iva de cada ítem


@dataclass(frozen=True, slots=True)
class _ProductoParaPresupuesto:
    """Producto leído de la réplica: productoid, código y nombre (lo que usa el cuerpo)."""

    productoid: int | None
    codigo: str
    nombre: str | None


@dataclass(frozen=True, slots=True)
class _LineaParaXubio:
    producto: _ProductoParaPresupuesto
    cantidad: int
    precio_neto: Decimal


@dataclass(frozen=True, slots=True)
class _PresupuestoParaXubio:
    referencia: str  # externalId: clave de idempotencia
    cliente: _ClienteLeido
    lineas: tuple[_LineaParaXubio, ...]
    fecha: date
    maestros: Mapping[str, Mapping[str, Any]] = field(default_factory=dict)


class PresupuestosXubioHttpGateway:
    def __init__(
        self,
        base_url: str,
        token: str,
        *,
        escrituras_prueba: bool,
        maestros: Mapping[str, Mapping[str, Any]],
        supuestos: _Supuestos | None = None,
        timeout: float = 5.0,
        abrir: Callable[..., Any] = urllib.request.urlopen,
    ) -> None:
        self._base = base_url.rstrip("/")
        self._token = token
        self._escrituras = escrituras_prueba
        self._maestros = maestros
        self._supuestos = supuestos or _Supuestos()
        self._timeout = timeout
        self._abrir = abrir

    def crear(self, presupuesto: _PresupuestoParaXubio) -> dict[str, Any]:
        """Envía el presupuesto; devuelve el cuerpo (201 creado, 200 ya existía)."""
        if not self._escrituras:
            raise ErrorPresupuestosXubio(
                "escritura de prueba deshabilitada (XUBIO_ESCRITURAS_PRUEBA)"
            )
        cuerpo = self._cuerpo(presupuesto)
        pedido = urllib.request.Request(
            self._base + RUTA,
            data=json.dumps(cuerpo, ensure_ascii=False).encode("utf-8"),
            method="POST",
            headers={
                "Authorization": f"Bearer {self._token}",
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
        )
        try:
            with self._abrir(pedido, timeout=self._timeout) as respuesta:
                return dict(json.load(respuesta))
        except urllib.error.HTTPError as error:
            raise _error_http(error.code) from None
        except Exception as error:  # red, JSON: nunca se muestra el token
            raise ErrorPresupuestosXubio(type(error).__name__) from None

    def _maestro(self, presupuesto: _PresupuestoParaXubio, nombre: str) -> Mapping[str, Any]:
        tabla = presupuesto.maestros or self._maestros
        entrada = tabla.get(nombre)
        if entrada is None or entrada.get(CAMPO_ID.get(nombre, "id")) is None:
            raise MaestroFaltanteError(f"falta el maestro «{nombre}» (sin id en la tabla)")
        faltan = [c for c in CAMPOS_MAESTRO.get(nombre, ()) if entrada.get(c) is None]
        if faltan:
            raise MaestroFaltanteError(
                f"al maestro «{nombre}» le faltan campos: {', '.join(faltan)}"
            )
        return entrada

    def _cuerpo(self, p: _PresupuestoParaXubio) -> dict[str, Any]:
        s = self._supuestos
        pv = self._maestro(p, "punto de venta")
        dep = self._maestro(p, "depósito")
        vend = self._maestro(p, "vendedor")
        lista = self._maestro(p, "lista de precios")
        pago = self._maestro(p, "condición de pago")
        prov = self._maestro(p, "provincia")
        cc = self._maestro(p, "centro de costo")
        pid = p.cliente.cliente_id
        return {
            "externalId": p.referencia,
            "nombre": p.cliente.nombre or "",
            "descripcion": p.referencia,
            "numeroDocumento": p.cliente.cuit or "",
            "fecha": p.fecha.isoformat(),
            "fechaVto": (p.fecha + timedelta(days=s.validez_dias)).isoformat(),
            "condicionDePago": int(pago["id"]),
            "probabilidad": s.probabilidad,
            "cotizacion": 1,
            "cotizacionListaDePrecio": 1,
            "porcentajeComision": float(s.porcentaje_comision),
            "facturaNoExportacion": s.factura_no_exportacion,
            "cliente": {
                "ID": pid,
                "nombre": p.cliente.nombre,
                "codigo": p.cliente.usr_code,
                "id": pid,
            },
            "puntoVenta": _selector(pv),
            "deposito": _selector(dep),
            "listaDePrecio": _selector(lista),
            "provincia": {c: prov[c] for c in CAMPOS_MAESTRO["provincia"]},
            "vendedor": {c: vend[c] for c in CAMPOS_MAESTRO["vendedor"]},
            "transaccionProductoItems": [self._item(linea, cc) for linea in p.lineas],
        }

    def _item(self, linea: _LineaParaXubio, cc: Mapping[str, Any]) -> dict[str, Any]:
        if linea.producto.productoid is None:
            raise MaestroFaltanteError(f"el producto {linea.producto.codigo} no tiene productoid")
        importe = (linea.precio_neto * linea.cantidad).quantize(Decimal("0.01"), ROUND_HALF_UP)
        iva = (importe * self._supuestos.alicuota_iva).quantize(Decimal("0.01"), ROUND_HALF_UP)
        pid = linea.producto.productoid
        return {
            "cantidad": linea.cantidad,
            "precio": float(linea.precio_neto),
            "descripcion": linea.producto.nombre or linea.producto.codigo,
            "importe": float(importe),
            "iva": float(iva),
            "total": float(importe + iva),
            "montoExento": 0,
            "porcentajeDescuento": 0,
            "producto": {
                "ID": pid,
                "nombre": linea.producto.nombre,
                "codigo": linea.producto.codigo,
                "id": pid,
            },
            "centroDeCosto": _selector(cc),
        }


def _selector(maestro: Mapping[str, Any]) -> dict[str, Any]:
    """Selector {ID, nombre, codigo, id}: el id es el mismo número del maestro."""
    return {
        "ID": maestro["id"],
        "nombre": maestro.get("nombre"),
        "codigo": maestro.get("codigo"),
        "id": maestro["id"],
    }


def _error_http(codigo: int) -> ErrorPresupuestosXubio:
    mensajes = {
        401: "no autorizado (401): revisar XUBIO_API_TOKEN",
        405: "escritura deshabilitada en la réplica (405)",
        409: "el externalId existe con otro contenido (409)",
        422: "la réplica rechazó campos obligatorios o tipos (422)",
    }
    return ErrorPresupuestosXubio(mensajes.get(codigo, f"HTTP {codigo}"))
