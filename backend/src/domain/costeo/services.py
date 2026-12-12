# SPDX-License-Identifier: AGPL-3.0-or-later
"""Servicios del costeo: papel, pegamento, mano de obra, sistemas de costo, rutas y vigencias."""

from __future__ import annotations

from collections.abc import Mapping
from decimal import ROUND_HALF_UP, Decimal

from domain.catalogo.services import ancho_de_bobina_cm, cutoff_cm
from domain.catalogo.value_objects import FormatoBolsa
from domain.costeo.repositories import (
    ParametrosDeCosteo,
    ParametrosDeManoDeObra,
    ParametrosDePegamento,
)
from domain.costeo.value_objects import (
    _CM2_POR_M2,
    _G_POR_KG,
    CENTAVO,
    CERO,
    FONDO,
    SOLAPA,
    Ruta,
)


def financieros_por_bolsa(
    importe_mensual: Decimal | None, bolsas_por_mes: Decimal | None
) -> Decimal | None:
    """Gastos financieros por bolsa: importe mensual / capacidad normal. None si falta algo."""
    if importe_mensual is None or bolsas_por_mes is None:
        return None
    if importe_mensual < 0:
        raise ValueError("un gasto financiero mensual no puede ser negativo")
    if bolsas_por_mes <= 0:
        raise ValueError("la capacidad normal debe ser positiva")
    return (importe_mensual / bolsas_por_mes).quantize(CENTAVO, rounding=ROUND_HALF_UP)


def bolsas_buenas_por_hora(
    maquina: str, bolsas: int, produccion: ParametrosDeManoDeObra, calidad: ParametrosDeCosteo
) -> Decimal:
    tasa = (
        produccion.velocidad_ideal_por_hora(maquina)
        * produccion.disponibilidad(maquina)
        * produccion.performance(maquina)
        * calidad.calidad(bolsas)
    )
    if tasa <= 0:
        raise ValueError(f"la máquina {maquina!r} no produce bolsas buenas por hora")
    return tasa


def _por_bolsa(
    costo_hora: Decimal,
    maquina: str,
    bolsas: int,
    produccion: ParametrosDeManoDeObra,
    calidad: ParametrosDeCosteo,
) -> Decimal:
    if bolsas <= 0:
        raise ValueError(f"la tirada debe tener bolsas: {bolsas}")
    tasa = bolsas_buenas_por_hora(maquina, bolsas, produccion, calidad)
    preparacion = produccion.horas_de_preparacion(maquina) / bolsas
    return costo_hora * (preparacion + 1 / tasa)


def mano_de_obra_variable(
    maquina: str, bolsas: int, produccion: ParametrosDeManoDeObra, calidad: ParametrosDeCosteo
) -> Decimal:
    """Mano de obra variable por bolsa buena: entra al costo marginal."""
    return _por_bolsa(produccion.costo_hora_variable(maquina), maquina, bolsas, produccion, calidad)


def mano_de_obra_fija_absorbida(
    maquina: str, bolsas: int, produccion: ParametrosDeManoDeObra, calidad: ParametrosDeCosteo
) -> Decimal:
    """Mano de obra fija absorbida por bolsa buena: costo estándar, solo informativo."""
    return _por_bolsa(produccion.costo_hora_fijo(maquina), maquina, bolsas, produccion, calidad)


def superficie_cm2(formato: FormatoBolsa, ancho_bobina_cm: Decimal) -> Decimal:
    """Superficie de papel de una bolsa: ancho de bobina por cutoff."""
    return ancho_bobina_cm * cutoff_cm(formato)


def peso_teorico_g(formato: FormatoBolsa, ancho_bobina_cm: Decimal) -> Decimal:
    """Peso de papel de una bolsa sin merma: superficie por gramaje."""
    return superficie_cm2(formato, ancho_bobina_cm) / _CM2_POR_M2 * formato.gramaje


def papel_comprado_g(formato: FormatoBolsa, ancho_bobina_cm: Decimal, calidad: Decimal) -> Decimal:
    """Papel a comprar por bolsa buena: peso teórico dividido por Q."""
    if not 0 < calidad <= 1:
        raise ValueError(f"calidad fuera de (0, 1]: {calidad}")
    return peso_teorico_g(formato, ancho_bobina_cm) / calidad


def costo_papel(
    formato: FormatoBolsa,
    parametros: ParametrosDeCosteo,
    bolsas: int,
    ancho_bobina_cm: Decimal | None = None,
) -> Decimal:
    """Costo del papel por bolsa buena de una tirada de `bolsas` (define Q).

    Sin ancho de bobina explícito usa la solapa por defecto.
    """
    if ancho_bobina_cm is None:
        ancho_bobina_cm = ancho_de_bobina_cm(formato, parametros.solapa_cm())
    gramos = papel_comprado_g(formato, ancho_bobina_cm, parametros.calidad(bolsas))
    return gramos / _G_POR_KG * parametros.precio_del_kilo_de_papel(formato.color)


def superficie_encolada_cm2(formato: FormatoBolsa, aplicacion: str, solapa_cm: Decimal) -> Decimal:
    if aplicacion == SOLAPA:
        return cutoff_cm(formato) * solapa_cm
    if aplicacion == FONDO:
        return formato.ancho_cm * formato.fuelle_cm
    raise ValueError(f"aplicación de pegamento desconocida: {aplicacion!r}")


def gramos_de_pegamento(
    formato: FormatoBolsa, aplicacion: str, solapa_cm: Decimal, parametros: ParametrosDePegamento
) -> Decimal:
    superficie = superficie_encolada_cm2(formato, aplicacion, solapa_cm)
    return superficie / _CM2_POR_M2 * parametros.cobertura_g_m2(aplicacion)


def costo_pegamento(
    formato: FormatoBolsa, solapa_cm: Decimal, parametros: ParametrosDePegamento
) -> Decimal:
    """Costo del pegamento por bolsa: solapa más fondo."""
    total = Decimal(0)
    for aplicacion in (SOLAPA, FONDO):
        gramos = gramos_de_pegamento(formato, aplicacion, solapa_cm, parametros)
        total += gramos / _G_POR_KG * parametros.precio_del_kilo_de_pegamento(aplicacion)
    return total


def costo_de_ruta(ruta: Ruta, costos_por_etapa: Mapping[str, Decimal | None]) -> Decimal | None:
    """Suma el costo por bolsa de las etapas. Si falta alguno, devuelve None (pendiente)."""
    total = Decimal(0)
    for etapa in ruta.etapas:
        costo = costos_por_etapa.get(etapa.nombre)
        if costo is None:
            return None
        total += costo
    return total


def costo_de_variante(
    sufijo: str,
    *,
    costo_manijas: Decimal | None,
    costo_impresion: Decimal | None,
) -> Decimal | None:
    if len(sufijo) != 3 or sufijo[0] not in "CS" or sufijo[1] != "M" or sufijo[2] not in "LI":
        raise ValueError(f"sufijo de variante inválido: {sufijo!r}")
    total = CERO
    if sufijo[0] == "C":
        if costo_manijas is None:
            return None
        total += costo_manijas
    if sufijo[2] == "I":
        if costo_impresion is None:
            return None
        total += costo_impresion
    return total
