# SPDX-License-Identifier: AGPL-3.0-or-later
"""Servicios de cotizaciones: reglas, cálculos y funciones del dominio."""

from __future__ import annotations

import calendar
import ipaddress
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal

from domain.cotizaciones.value_objects import (
    PATRON_TOKEN,
    PLAZO_DATOS_MESES,
    PLAZO_IP,
    Widget,
)


def clave_de_limite(ip: str) -> str:
    texto = (ip or "").strip()
    try:
        direccion = ipaddress.ip_address(texto)
    except ValueError:
        return ip
    if direccion.version == 6:
        if direccion.ipv4_mapped is not None:
            return str(direccion.ipv4_mapped)
        return str(ipaddress.ip_network(f"{direccion}/64", strict=False))
    return str(direccion)


def sumar_meses(momento: datetime, meses: int) -> datetime:
    """`momento` más `meses` calendario (negativos, restar). Si el día no existe en el mes destino,
    cae al último día del mes. Siempre devuelve un datetime con zona UTC."""
    total = momento.year * 12 + (momento.month - 1) + meses
    anio, mes_base = divmod(total, 12)
    mes = mes_base + 1
    dia = min(momento.day, calendar.monthrange(anio, mes)[1])
    base = momento if momento.tzinfo is not None else momento.replace(tzinfo=UTC)
    return base.astimezone(UTC).replace(year=anio, month=mes, day=dia)


def vencimientos(creada_en: datetime, meses: int = PLAZO_DATOS_MESES) -> tuple[datetime, datetime]:
    """(vence_datos, vence_ip) para una cotización creada en `creada_en`. Sin zona, se toma UTC.
    `meses` es el plazo de los datos personales (RETENCION_COTIZACIONES_MESES)."""
    utc = creada_en.replace(tzinfo=UTC) if creada_en.tzinfo is None else creada_en.astimezone(UTC)
    return sumar_meses(utc, meses), utc + PLAZO_IP


def redondear_a_centena(monto: Decimal) -> Decimal:
    """Redondea al múltiplo de 100 más cercano; en el medio, hacia arriba."""
    return (monto / 100).quantize(Decimal(1), rounding=ROUND_HALF_UP) * 100


def es_precio_utilizable(precio: Decimal) -> bool:
    """R11: un precio unitario se muestra solo si es finito, positivo y con como mucho centavos."""
    return precio.is_finite() and precio > 0 and precio == precio.quantize(Decimal("0.01"))


def widget_del_sitio(asistido: bool, url: str, token: str) -> tuple[Widget | None, str | None]:
    """El widget a montar, o (None, motivo) si no se monta. En modo directo: (None, None)."""
    if not asistido:
        return None, None
    if not url:
        return None, "CHATWOOT_URL está vacío: el widget no se monta"
    if not token:
        return None, "CHATWOOT_TOKEN está vacío: el widget no se monta"
    if not PATRON_TOKEN.match(token):
        return None, "CHATWOOT_TOKEN tiene caracteres no válidos: el widget no se monta"
    return Widget(url=url.rstrip("/"), token=token), None


def configuracion_publica(widget: Widget | None) -> dict[str, object]:
    """Lo que devuelve /api/configuracion: solo la URL del widget, nunca el token."""
    return {"widget": None if widget is None else {"url": widget.url}}
