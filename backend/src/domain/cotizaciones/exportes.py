# SPDX-License-Identifier: AGPL-3.0-or-later
"""Export diario agregado de cotizaciones: esquema versionado y conteo. Sin datos personales.

El archivo solo lleva fecha, conteos y valores agregados. Nunca nombres, correos, teléfonos,
direcciones ni contenido del pedido.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import date, datetime, timedelta

from domain.cotizaciones.services import (
    _bloque_comercial,
    _clics_validados,
    _contar_filas,
    _por_canal_entrada,
    _por_canal_tipo_bolsa,
    _rechazos_validados,
)
from domain.cotizaciones.value_objects import (
    CANALES,
    HORAS_SIN_RESPONDER_POR_DEFECTO,
    VERSION_ESQUEMA,
    ZONA_NEGOCIO,
    Fila,
    LineaDeBolsa,
    Seguimiento,
)


def dia_de_negocio(creada_en: datetime) -> date:
    if creada_en.tzinfo is None:
        raise ValueError("creada_en debe tener zona horaria")
    return creada_en.astimezone(ZONA_NEGOCIO).date()


def construir_export(
    fecha: date,
    filas: Iterable[Fila],
    rechazos: Mapping[str, int] | None = None,
    seguimiento: Iterable[Seguimiento] | None = None,
    ahora: datetime | None = None,
    horas_sin_responder: int = HORAS_SIN_RESPONDER_POR_DEFECTO,
    canales_entrada: Iterable[str] | None = None,
    clics_whatsapp: Mapping[str, int] | None = None,
    tipos_de_bolsa: Iterable[LineaDeBolsa] | None = None,
) -> dict[str, object]:
    """Arma el agregado de un día. `filas` trae (estado_mail, canal[, valor_estimado]) por cada
    cotización de ese día. Los canales siempre aparecen (aunque valgan 0) y su suma es el total.
    Sin tercer elemento, o con None, la cotización cuenta como sin valor (v3). `rechazos` trae los
    envíos descartados por motivo (v4); un motivo ausente vale 0 y uno desconocido es un error.

    v7: `seguimiento` trae un elemento por cotización del día. Sin él, todas cuentan como «nueva»,
    sin responder 0 y sin mediana. `sin_responder` y la mediana son una FOTO al momento `ahora`:
    repetir la fecha más tarde puede dar otro valor (el resto del archivo no cambia).

    v8 (SPEC 20, solo aditiva): `canales_entrada` trae el canal de entrada de cada cotización del
    día (sin él, todas cuentan como «formulario»). `clics_whatsapp` trae los clics del día por canal
    de atribución; un canal ausente vale 0 y uno desconocido es un error.

    v9 (solo aditiva): `tipos_de_bolsa` trae una línea por tipo de bolsa pedido ese día (canal de
    atribución, papel, manija, medida y unidades). Sin él, `por_canal_tipo_bolsa` va en cero.
    Solo conteos: ni cotización, ni cliente, ni contenido."""
    por_estado, por_canal, valor_total, sin_valor = _contar_filas(filas)
    rechazados = _rechazos_validados(rechazos)
    total = sum(por_estado.values())
    if sum(por_canal.values()) != total:
        raise ValueError("el conteo por canal no coincide con el total")
    comerciales, sin_responder, mediana = _bloque_comercial(
        total, seguimiento, ahora, horas_sin_responder
    )
    return {
        "version": VERSION_ESQUEMA,
        "fecha": fecha.isoformat(),
        "total": total,
        "por_estado": dict(sorted(por_estado.items())),
        "por_canal": {canal: por_canal[canal] for canal in CANALES},
        "valor_estimado_total": int(valor_total),
        "cotizaciones_sin_valor": sin_valor,
        "rechazos_robots": rechazados,
        "por_estado_comercial": comerciales,
        "sin_responder": sin_responder,
        "primera_respuesta_horas_mediana": mediana,
        "por_canal_entrada": _por_canal_entrada(total, canales_entrada),
        "clics_whatsapp": _clics_validados(clics_whatsapp),
        "por_canal_tipo_bolsa": _por_canal_tipo_bolsa(tipos_de_bolsa),
    }


def dia_de_ayer(ahora: datetime) -> date:
    """Día de negocio anterior al de `ahora`: el que cubre el export diario de las 06:00."""
    return dia_de_negocio(ahora) - timedelta(days=1)
