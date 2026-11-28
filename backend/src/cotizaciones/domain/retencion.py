"""Plazos de retención de los datos de cotizaciones (SPEC 14; 12 meses confirmados el 26/11/2026).

- Datos personales de la cotización (nombre, correo, teléfono, empresa, pedido y mensaje): 12 meses
  desde que se creó. Vencido el plazo, el job de purga los anonimiza (la fila queda, con sus
  conteos y su atribución).
- Hash de la IP: 90 días. Vencido el plazo, la columna `ip_hash` se vacía.

Funciones puras: sin base de datos ni reloj. Las usa la escritura (para fijar los vencimientos) y
el job de purga (para decidir qué vence).
"""

from __future__ import annotations

import calendar
from datetime import UTC, datetime, timedelta

PLAZO_DATOS_MESES = 12
PLAZO_IP = timedelta(days=90)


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
