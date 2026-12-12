# SPDX-License-Identifier: AGPL-3.0-or-later
"""Export diario agregado de cotizaciones: esquema versionado y conteo. Sin datos personales.

El archivo solo lleva fecha, conteos y valores agregados. Nunca nombres, correos, teléfonos,
direcciones ni contenido del pedido.
"""

from __future__ import annotations

import statistics
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Final

from domain.cotizaciones.value_objects import CANALES

VERSION_ESQUEMA: Final = 9

# Canal de entrada (v8, SPEC 20). Mismos valores que `application.modelos.CANALES_ENTRADA`; se
# repiten acá porque `domain/` no importa de `application/`. Siempre aparecen, aunque valgan 0.
CANALES_ENTRADA: Final[tuple[str, ...]] = ("formulario", "correo", "asistente")

# Seguimiento comercial (v7, ISO 9001). Mismos estados que `application.modelos`; se repiten acá
# porque `domain/` no importa de `application/`. Siempre aparecen en el archivo, aunque valgan 0.
ESTADOS_COMERCIALES: Final[tuple[str, ...]] = (
    "nueva",
    "contactada",
    "cotizada",
    "ganada",
    "perdida",
)
HORAS_SIN_RESPONDER_POR_DEFECTO: Final = 24

# Motivos de rechazo de un envío (v4; `minimo` desde v5, `verificacion*` desde v6). Siempre
# aparecen en el archivo, aunque valgan 0.
# Sin datos personales: solo cuántos, por día y motivo.
MOTIVOS_RECHAZO: Final[tuple[str, ...]] = (
    "honeypot",
    "rapido",
    "limite",
    "minimo",
    "verificacion",
    "verificacion_no_disponible",
)

# Estados del mail (estado_mail). Siempre aparecen en el archivo, aunque su conteo sea 0.
ESTADOS_MAIL: Final[tuple[str, ...]] = ("pendiente", "enviado")

# Día de negocio: Argentina, sin horario de verano desde 2009.
ZONA_NEGOCIO: Final = timezone(timedelta(hours=-3))


def dia_de_negocio(creada_en: datetime) -> date:
    if creada_en.tzinfo is None:
        raise ValueError("creada_en debe tener zona horaria")
    return creada_en.astimezone(ZONA_NEGOCIO).date()


Fila = tuple[str, str] | tuple[str, str, Decimal | None]
# (canal de atribución, papel, manija, medida, unidades) de una línea de bolsa del día (v9).
LineaDeBolsa = tuple[str, str, str, str, int]
DIMENSIONES_BOLSA: Final[tuple[str, ...]] = ("papel", "manija", "medida")


@dataclass(frozen=True, slots=True)
class Seguimiento:
    """Lo que el export necesita del seguimiento de una cotización. Sin datos personales."""

    estado: str
    creada_en: datetime
    primera_respuesta_en: datetime | None = None


def _seguimiento(
    items: Iterable[Seguimiento], ahora: datetime, horas_sin_responder: int
) -> tuple[dict[str, int], int, float | None]:
    """(conteo por estado comercial, sin responder, mediana de horas hasta la primera respuesta)."""
    por_estado = {estado: 0 for estado in ESTADOS_COMERCIALES}
    sin_responder = 0
    demoras: list[float] = []
    limite = timedelta(hours=horas_sin_responder)
    for item in items:
        if item.estado not in por_estado:
            raise ValueError(f"estado comercial desconocido: {item.estado!r}")
        por_estado[item.estado] += 1
        if item.primera_respuesta_en is not None:
            demoras.append((item.primera_respuesta_en - item.creada_en).total_seconds() / 3600)
        elif item.estado == "nueva" and ahora - item.creada_en > limite:
            sin_responder += 1
    mediana = round(statistics.median(demoras), 1) if demoras else None
    return por_estado, sin_responder, mediana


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


def _contar_filas(filas: Iterable[Fila]) -> tuple[dict[str, int], dict[str, int], Decimal, int]:
    por_estado: dict[str, int] = {estado: 0 for estado in ESTADOS_MAIL}
    por_canal: dict[str, int] = {canal: 0 for canal in CANALES}
    valor_total = Decimal(0)
    sin_valor = 0
    for fila in filas:
        estado, canal = fila[0], fila[1]
        valor = fila[2] if len(fila) > 2 else None
        if valor is None:
            sin_valor += 1
        else:
            valor_total += valor
        if canal not in por_canal:
            raise ValueError(f"canal desconocido: {canal!r}")
        por_estado[estado] = por_estado.get(estado, 0) + 1
        por_canal[canal] += 1
    return por_estado, por_canal, valor_total, sin_valor


def _por_canal_entrada(total: int, canales: Iterable[str] | None) -> dict[str, int]:
    conteo = {canal: 0 for canal in CANALES_ENTRADA}
    if canales is None:
        conteo["formulario"] = total
        return conteo
    for canal in canales:
        if canal not in conteo:
            raise ValueError(f"canal de entrada desconocido: {canal!r}")
        conteo[canal] += 1
    if sum(conteo.values()) != total:
        raise ValueError("el conteo por canal de entrada no coincide con el total")
    return conteo


def _clics_validados(clics: Mapping[str, int] | None) -> dict[str, int]:
    conteo = {canal: 0 for canal in CANALES}
    for canal, cantidad in (clics or {}).items():
        if canal not in conteo:
            raise ValueError(f"canal de clic desconocido: {canal!r}")
        conteo[canal] = cantidad
    return conteo


def _por_canal_tipo_bolsa(
    lineas: Iterable[LineaDeBolsa] | None,
) -> dict[str, dict[str, dict[str, int]]]:
    conteo: dict[str, dict[str, dict[str, int]]] = {
        canal: {dimension: {} for dimension in DIMENSIONES_BOLSA} for canal in CANALES
    }
    for canal, papel, manija, medida, unidades in lineas or ():
        if canal not in conteo:
            raise ValueError(f"canal de atribución desconocido: {canal!r}")
        if unidades < 0:
            raise ValueError("unidades negativas en una línea de bolsa")
        valores = {"papel": papel, "manija": manija, "medida": medida}
        for dimension, valor in valores.items():
            cuenta = conteo[canal][dimension]
            cuenta[valor] = cuenta.get(valor, 0) + unidades
    return {
        canal: {dimension: dict(sorted(v.items())) for dimension, v in dims.items()}
        for canal, dims in conteo.items()
    }


def _rechazos_validados(rechazos: Mapping[str, int] | None) -> dict[str, int]:
    rechazados = {motivo: 0 for motivo in MOTIVOS_RECHAZO}
    for motivo, cantidad in (rechazos or {}).items():
        if motivo not in rechazados:
            raise ValueError(f"motivo de rechazo desconocido: {motivo!r}")
        rechazados[motivo] = cantidad
    return rechazados


def _bloque_comercial(
    total: int,
    seguimiento: Iterable[Seguimiento] | None,
    ahora: datetime | None,
    horas_sin_responder: int,
) -> tuple[dict[str, int], int, float | None]:
    if seguimiento is None:
        comerciales = {estado: 0 for estado in ESTADOS_COMERCIALES}
        comerciales["nueva"] = total
        return comerciales, 0, None
    if ahora is None:
        raise ValueError("con seguimiento hace falta `ahora`")
    comerciales, sin_responder, mediana = _seguimiento(seguimiento, ahora, horas_sin_responder)
    if sum(comerciales.values()) != total:
        raise ValueError("el seguimiento no coincide con el total")
    return comerciales, sin_responder, mediana
