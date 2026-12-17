# SPDX-License-Identifier: AGPL-3.0-or-later
"""Ruta por defecto de cada combinación del catálogo, y costo de la bolsa desde su ruta.

SUPUESTOS (a confirmar con el dueño; la planilla de pedidos dice la ruta real de cada orden):
- Con manija y con logo  -> R1: cuerdas, manijas, pegado e impresión externa.
- Con manija y sin logo  -> R7: cuerdas, manijas y pegado, sin impresión (ruta nueva).
- Sin manija y con logo  -> R2: sin manijas, impresión externa.
- Sin manija y sin logo  -> R6: lisa, sin impresión.
El costo de la bolsa es el de su ruta. Si falta el costo de una etapa, o no hay ruta, es pendiente.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Protocol

from domain.catalogo.services import ancho_de_bobina_cm
from domain.catalogo.value_objects import Combinacion, FormatoBolsa, LimitesMaquina
from domain.costeo.repositories import ParametrosCosteoRepository
from domain.costeo.services import (
    costo_de_ruta,
    papel_comprado_g,
    redondear_dinero,
)
from domain.costeo.value_objects import Ruta

RUTAS_CON_CORTE_E1 = frozenset({"R1", "R2", "R5"})
UNIDAD_CORTE_E1 = "por_kg"
_G_POR_KG = Decimal(1000)


def costo_corte_e1(
    formato: FormatoBolsa,
    parametros: ParametrosCosteoRepository,
    bolsas: int,
    tarifa_por_kg: Decimal | None,
    limites: LimitesMaquina,
    bobina_cm: Decimal | None = None,
) -> Decimal | None:
    """Costo por bolsa del corte tercerizado (E1, por kg de papel comprado), o None si está
    pendiente. Afecta a R1, R2 y R5; nunca inventa un valor."""
    if tarifa_por_kg is None:
        return None
    if tarifa_por_kg < 0:
        raise ValueError("la tarifa de corte E1 por kg no puede ser negativa")
    if bobina_cm is None:
        bobina_cm = ancho_de_bobina_cm(formato, parametros.solapa_cm(), limites)
    gramos = papel_comprado_g(formato, bobina_cm, parametros.calidad(bolsas))
    return redondear_dinero(gramos / _G_POR_KG * tarifa_por_kg)


CON_MANIJA = "Con manija"
CON_LOGO = "Con logo"


def nombre_ruta_por_defecto(combinacion: Combinacion) -> str:
    con_manija = combinacion.manija == CON_MANIJA
    con_logo = combinacion.logo == CON_LOGO
    if con_manija and con_logo:
        return "R1"
    if con_manija:
        return "R7"
    if con_logo:
        return "R2"
    return "R6"


class RepositorioDeRutasLectura(Protocol):
    """Lo que necesita este cálculo del repositorio de rutas: la ruta y el costo de cada etapa."""

    def ruta_vigente(self, nombre: str, fecha: date) -> Ruta | None: ...

    def costo_etapa_vigente(self, etapa: str, fecha: date) -> Decimal | None: ...


def costo_de_bolsa_por_ruta(
    combinacion: Combinacion,
    fecha: date,
    rutas: RepositorioDeRutasLectura,
    *,
    corte_e1_por_bolsa: Decimal | None = None,
) -> Decimal | None:
    """Costo por bolsa de la combinación: el de su ruta por defecto. None si falta algo."""
    ruta = rutas.ruta_vigente(nombre_ruta_por_defecto(combinacion), fecha)
    if ruta is None:
        return None
    costos = {e.nombre: rutas.costo_etapa_vigente(e.nombre, fecha) for e in ruta.etapas}
    if ruta.nombre in RUTAS_CON_CORTE_E1 and "cortado" in costos and costos["cortado"] is None:
        costos["cortado"] = corte_e1_por_bolsa
    return costo_de_ruta(ruta, costos)
