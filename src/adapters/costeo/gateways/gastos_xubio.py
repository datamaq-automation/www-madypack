# SPDX-License-Identifier: AGPL-3.0-or-later
# src/adapters/costeo/gateways/gastos_xubio.py
"""Adaptador de gastos desde la API oficial /API/1.1 (asiento contable manual). Anticorrupción.

Traduce AsientoContableManualBean a RenglonDeGasto. No adivina códigos: el de DEBE y el de HABER
llegan configurados (el swagger oficial declara 1 y -1), y un debeHaber con otro valor falla. El
campo «grupo» es una extensión del simulador: no se lee.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping
from datetime import date
from decimal import Decimal
from typing import Any

from src.domain.costeo.value_objects import CentroDeCosto, RenglonDeGasto

POR_PAGINA = 1000  # máximo que acepta la réplica; sin `limite` devuelve 100


class ErrorGastosXubio(RuntimeError):
    """La lectura falló: no equivale a un período sin gastos."""


class NoAutorizadoError(ErrorGastosXubio):
    """Token ausente o inválido (401). El cuerpo no se registra."""


class AsientoInvalido(ValueError):
    """El bean no cumple el contrato (faltan requeridos o hay un código sin configurar)."""


def traducir_asiento(
    bean: Mapping[str, Any],
    *,
    codigo_debe: int,
    codigo_haber: int,
    centros: Mapping[str, CentroDeCosto],
) -> list[RenglonDeGasto]:
    _verificar_requeridos(bean)
    periodo = _fecha(bean)
    items = bean.get("asientoContableManualItem")
    if not isinstance(items, list) or not items:
        raise AsientoInvalido("asiento sin renglones")
    return [
        RenglonDeGasto(
            periodo=periodo,
            cuenta_codigo=_cuenta(item),
            centro=_centro(item, centros),
            importe=_signo(item, codigo_debe, codigo_haber) * _importe(item),
        )
        for item in items
    ]


_REQUERIDOS = ("externalId", "nombre", "descripcion", "fecha", "numeroDocumento")


def _verificar_requeridos(bean: Mapping[str, Any]) -> None:
    for requerido in _REQUERIDOS:
        if not isinstance(bean.get(requerido), str):
            raise AsientoInvalido(f"falta el campo requerido {requerido}")


def _fecha(bean: Mapping[str, Any]) -> date:
    try:
        return date.fromisoformat(bean["fecha"][:10])
    except (KeyError, TypeError, ValueError):
        raise AsientoInvalido("asiento sin fecha válida") from None


def _signo(item: Mapping[str, Any], codigo_debe: int, codigo_haber: int) -> int:
    debe_haber = item.get("debeHaber")
    if debe_haber == codigo_debe:
        return 1
    if debe_haber == codigo_haber:
        return -1
    raise AsientoInvalido("debeHaber sin código configurado")


def _importe(item: Mapping[str, Any]) -> Decimal:
    importe = item.get("importe")
    if isinstance(importe, bool) or not isinstance(importe, int | float):
        raise AsientoInvalido("renglón sin importe numérico")
    return Decimal(str(importe))


def _cuenta(item: Mapping[str, Any]) -> str:
    cuenta = item.get("cuenta") or {}
    codigo = cuenta.get("codigo")
    if not isinstance(codigo, str):
        raise AsientoInvalido("renglón sin cuenta.codigo")
    return codigo


def _centro(item: Mapping[str, Any], centros: Mapping[str, CentroDeCosto]) -> CentroDeCosto | None:
    if item.get("centroCosto") is None:
        return None
    codigo = (item["centroCosto"] or {}).get("codigo")
    if not isinstance(codigo, str) or codigo not in centros:
        raise AsientoInvalido("centro de costo sin mapear")
    return centros[codigo]


class ClienteAsientosXubioGateway:
    """GET /API/1.1/asientoContableManualBean: todos los asientos, página por página.

    Pide con `limite` y `desplazamiento` hasta recibir una página vacía. Esos parámetros son de la
    réplica: el swagger oficial no los declara. Si un asiento se repite (el servidor ignora
    `desplazamiento` o la lista cambió durante la lectura) o no trae `transaccionid`, no se puede
    asegurar que la lista esté completa y falla, en vez de devolver menos gastos.

    200 sin asientos → lista vacía. 401 → NoAutorizadoError. Otros códigos, incluido 404 →
    ErrorGastosXubio, sin cuerpo. Tolera objeto o arreglo; la conformidad con Xubio real: #149.
    """

    def __init__(
        self,
        base_url: str,
        token: str,
        *,
        timeout: float = 10.0,
        abrir: Callable[..., Any] = urllib.request.urlopen,
    ) -> None:
        self._base = base_url.rstrip("/")
        self._token = token
        self._timeout = timeout
        self._abrir = abrir

    def asientos(self) -> list[Mapping[str, Any]]:
        todos: list[Mapping[str, Any]] = []
        vistos: set[int] = set()
        while pagina := self._pagina(len(todos)):
            for asiento in pagina:
                identidad = asiento.get("transaccionid")
                if not isinstance(identidad, int) or isinstance(identidad, bool):
                    raise ErrorGastosXubio("lista sin garantía de completa: falta transaccionid")
                if identidad in vistos:
                    raise ErrorGastosXubio("lista sin garantía de completa: asiento repetido")
                vistos.add(identidad)
            todos.extend(pagina)
        return todos

    def _pagina(self, desplazamiento: int) -> list[Mapping[str, Any]]:
        parametros = f"limite={POR_PAGINA}&desplazamiento={desplazamiento}"
        pedido = urllib.request.Request(
            f"{self._base}/API/1.1/asientoContableManualBean?{parametros}",
            headers={"Authorization": f"Bearer {self._token}", "Accept": "application/json"},
        )
        try:
            with self._abrir(pedido, timeout=self._timeout) as respuesta:
                cuerpo = respuesta.read().decode("utf-8")
        except urllib.error.HTTPError as error:
            if error.code == 401:
                raise NoAutorizadoError("token ausente o inválido") from None
            raise ErrorGastosXubio(f"respuesta HTTP {error.code}") from None
        try:
            datos = json.loads(cuerpo)
        except json.JSONDecodeError:
            raise ErrorGastosXubio("respuesta que no es JSON") from None
        lista = [datos] if isinstance(datos, Mapping) else datos
        if not isinstance(lista, list) or not all(isinstance(a, Mapping) for a in lista):
            raise ErrorGastosXubio("respuesta inesperada")
        return lista


class FuenteDeGastosXubioGateway:
    """GastosRepository sobre la API oficial: lee la colección y filtra por la fecha del asiento.

    Un período sin asientos da una lista vacía. Un asiento del rango que no cumple el contrato, o
    uno sin fecha válida, falla (AsientoInvalido): no se descarta en silencio, porque dejaría un
    gasto fuera del costo sin avisar.
    """

    def __init__(
        self,
        cliente: ClienteAsientosXubioGateway,
        *,
        codigo_debe: int,
        codigo_haber: int,
        centros: Mapping[str, CentroDeCosto],
    ) -> None:
        self._cliente = cliente
        self._codigo_debe = codigo_debe
        self._codigo_haber = codigo_haber
        self._centros = centros

    def renglones(self, desde: date, hasta: date) -> list[RenglonDeGasto]:
        if desde > hasta:
            raise ValueError("el rango de fechas está al revés")
        salida: list[RenglonDeGasto] = []
        for bean in self._cliente.asientos():
            if not desde <= _fecha(bean) <= hasta:
                continue
            salida.extend(
                traducir_asiento(
                    bean,
                    codigo_debe=self._codigo_debe,
                    codigo_haber=self._codigo_haber,
                    centros=self._centros,
                )
            )
        return salida
