"""Export diario agregado de cotizaciones: esquema versionado y conteo. Sin datos personales.

El archivo solo lleva fecha, total y cantidad por estado de envío del mail. Nunca nombres,
correos, teléfonos, direcciones ni contenido del pedido.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date, datetime, timedelta, timezone
from typing import Final

VERSION_ESQUEMA: Final = 1

# Estados del mail (estado_mail). Siempre aparecen en el archivo, aunque su conteo sea 0.
ESTADOS_MAIL: Final[tuple[str, ...]] = ("pendiente", "enviado")

# Día de negocio: Argentina, sin horario de verano desde 2009.
ZONA_NEGOCIO: Final = timezone(timedelta(hours=-3))


def dia_de_negocio(creada_en: datetime) -> date:
    if creada_en.tzinfo is None:
        raise ValueError("creada_en debe tener zona horaria")
    return creada_en.astimezone(ZONA_NEGOCIO).date()


def construir_export(fecha: date, estados: Iterable[str]) -> dict[str, object]:
    """Arma el agregado de un día. `estados` trae un estado por cotización de ese día."""
    conteo: dict[str, int] = {estado: 0 for estado in ESTADOS_MAIL}
    for estado in estados:
        conteo[estado] = conteo.get(estado, 0) + 1
    return {
        "version": VERSION_ESQUEMA,
        "fecha": fecha.isoformat(),
        "total": sum(conteo.values()),
        "por_estado": dict(sorted(conteo.items())),
    }


def dia_de_ayer(ahora: datetime) -> date:
    """Día de negocio anterior al de `ahora`: el que cubre el export diario de las 06:00."""
    return dia_de_negocio(ahora) - timedelta(days=1)
