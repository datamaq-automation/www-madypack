"""Export diario agregado de cotizaciones: esquema versionado y conteo. Sin datos personales.

El archivo solo lleva fecha, total y cantidad por estado de envío del mail. Nunca nombres,
correos, teléfonos, direcciones ni contenido del pedido.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date, datetime, timedelta, timezone
from typing import Final

from cotizaciones.domain.canales import CANALES

VERSION_ESQUEMA: Final = 2

# Estados del mail (estado_mail). Siempre aparecen en el archivo, aunque su conteo sea 0.
ESTADOS_MAIL: Final[tuple[str, ...]] = ("pendiente", "enviado")

# Día de negocio: Argentina, sin horario de verano desde 2009.
ZONA_NEGOCIO: Final = timezone(timedelta(hours=-3))


def dia_de_negocio(creada_en: datetime) -> date:
    if creada_en.tzinfo is None:
        raise ValueError("creada_en debe tener zona horaria")
    return creada_en.astimezone(ZONA_NEGOCIO).date()


def construir_export(fecha: date, filas: Iterable[tuple[str, str]]) -> dict[str, object]:
    """Arma el agregado de un día. `filas` trae (estado_mail, canal) por cada cotización de ese día.
    Los canales siempre aparecen (aunque valgan 0) y su suma es el total."""
    por_estado: dict[str, int] = {estado: 0 for estado in ESTADOS_MAIL}
    por_canal: dict[str, int] = {canal: 0 for canal in CANALES}
    for estado, canal in filas:
        if canal not in por_canal:
            raise ValueError(f"canal desconocido: {canal!r}")
        por_estado[estado] = por_estado.get(estado, 0) + 1
        por_canal[canal] += 1
    total = sum(por_estado.values())
    if sum(por_canal.values()) != total:
        raise ValueError("el conteo por canal no coincide con el total")
    return {
        "version": VERSION_ESQUEMA,
        "fecha": fecha.isoformat(),
        "total": total,
        "por_estado": dict(sorted(por_estado.items())),
        "por_canal": {canal: por_canal[canal] for canal in CANALES},
    }


def dia_de_ayer(ahora: datetime) -> date:
    """Día de negocio anterior al de `ahora`: el que cubre el export diario de las 06:00."""
    return dia_de_negocio(ahora) - timedelta(days=1)
