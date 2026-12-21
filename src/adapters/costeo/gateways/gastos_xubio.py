# SPDX-License-Identifier: AGPL-3.0-or-later
# src/adapters/costeo/gateways/gastos_xubio.py
"""Adaptador de gastos desde la API oficial /API/1.1 (asiento contable manual). Anticorrupción.

Traduce AsientoContableManualBean a RenglonDeGasto. No adivina códigos: el de DEBE y el de HABER
llegan configurados (Xubio no lo confirmó), y un debeHaber con otro valor falla. El campo
«grupo» es una extensión del simulador: no se lee. El cliente HTTP queda pendiente.
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping
from datetime import date
from decimal import Decimal
from typing import Any

from src.domain.costeo.value_objects import CentroDeCosto, RenglonDeGasto


class ErrorGastosXubio(RuntimeError):
    """La lectura falló por algo distinto de «sin dato»."""


class NoAutorizadoError(ErrorGastosXubio):
    """Token ausente o inválido (401). El cuerpo no se registra."""


_ID_AAAAMM = re.compile(r"^\d{6}$")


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
    periodo = date.fromisoformat(bean["fecha"][:10])
    return [
        RenglonDeGasto(
            periodo=periodo,
            cuenta_codigo=_cuenta(item),
            centro=_centro(item, centros),
            importe=_signo(item, codigo_debe, codigo_haber) * Decimal(str(item.get("importe", 0))),
        )
        for item in bean.get("asientoContableManualItem") or []
    ]


_REQUERIDOS = ("externalId", "nombre", "descripcion", "fecha", "numeroDocumento")


def _verificar_requeridos(bean: Mapping[str, Any]) -> None:
    for requerido in _REQUERIDOS:
        if not isinstance(bean.get(requerido), str):
            raise AsientoInvalido(f"falta el campo requerido {requerido}")


def _signo(item: Mapping[str, Any], codigo_debe: int, codigo_haber: int) -> int:
    debe_haber = item.get("debeHaber")
    if debe_haber == codigo_debe:
        return 1
    if debe_haber == codigo_haber:
        return -1
    raise AsientoInvalido("debeHaber sin código configurado")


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
    """GET /API/1.1/asientoContableManualBean/{id}, con id AAAAMM (transaccionid de costos fijos).

    404 → None («sin dato»). 401 → NoAutorizadoError. Otros códigos → ErrorGastosXubio, sin cuerpo.
    Tolerante a los cuerpos de error de la réplica; la conformidad con Xubio real: #149.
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

    def asiento(self, id_aaaamm: str) -> Mapping[str, Any] | None:
        if not _ID_AAAAMM.match(id_aaaamm):
            raise ValueError("el id del asiento debe ser AAAAMM (seis dígitos)")
        pedido = urllib.request.Request(
            f"{self._base}/API/1.1/asientoContableManualBean/{id_aaaamm}",
            headers={"Authorization": f"Bearer {self._token}", "Accept": "application/json"},
        )
        try:
            with self._abrir(pedido, timeout=self._timeout) as respuesta:
                cuerpo = respuesta.read().decode("utf-8")
        except urllib.error.HTTPError as error:
            if error.code == 404:
                return None
            if error.code == 401:
                raise NoAutorizadoError("token ausente o inválido") from None
            raise ErrorGastosXubio(f"respuesta HTTP {error.code}") from None
        try:
            datos = json.loads(cuerpo)
        except json.JSONDecodeError:
            raise ErrorGastosXubio("respuesta que no es JSON") from None
        if not isinstance(datos, Mapping):
            raise ErrorGastosXubio("respuesta inesperada")
        return datos


def _meses(desde: date, hasta: date) -> list[str]:
    """Ids AAAAMM de cada mes entre dos fechas, ambos meses incluidos."""
    ids: list[str] = []
    anio, mes = desde.year, desde.month
    while (anio, mes) <= (hasta.year, hasta.month):
        ids.append(f"{anio:04d}{mes:02d}")
        anio, mes = (anio + 1, 1) if mes == 12 else (anio, mes + 1)
    return ids


class FuenteDeGastosXubioGateway:
    """GastosRepository sobre la API oficial: un asiento por mes (AAAAMM); 404 = mes sin datos.

    Junta el cliente con traducir_asiento. Un asiento que no cumple el contrato falla
    (AsientoInvalido): no se descarta en silencio, porque dejaría un gasto fuera del costo sin
    avisar. Solo devuelve los renglones cuya fecha cae dentro del rango pedido.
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
        for id_mes in _meses(desde, hasta):
            bean = self._cliente.asiento(id_mes)
            if bean is None:
                continue
            renglones = traducir_asiento(
                bean,
                codigo_debe=self._codigo_debe,
                codigo_haber=self._codigo_haber,
                centros=self._centros,
            )
            salida.extend(r for r in renglones if desde <= r.periodo <= hasta)
        return salida
