# SPDX-License-Identifier: AGPL-3.0-or-later
# src/application/costeo/mappers/combinacion.py
"""Mapeo de combinaciones del catálogo a formato de máquina y rutas productivas."""

from __future__ import annotations

import re
from datetime import date
from decimal import Decimal

from src.domain.compartido.services import ancho_de_bobina_cm
from src.domain.compartido.value_objects import Combinacion, FormatoBolsa, LimitesMaquina
from src.domain.costeo.ports import ParametrosCosteoRepository, RepositorioDeRutasLectura
from src.domain.costeo.services import costo_de_ruta, papel_comprado_g, redondear_dinero

_MEDIDA = re.compile(r"^(\d+(?:,\d+)?) x (\d+) x (\d+) cm$")
_ANCHO_REAL_MM: dict[str, int] = {
    "12,5 x 8 x 19 cm": 125,
    "12,5 x 8 x 26 cm": 125,
    "12,5 x 8 x 40 cm": 125,
    "12,5 x 8 x 41 cm": 125,
    "16 x 10 x 24 cm": 160,
    "22 x 10 x 30 cm": 220,
    "22 x 10 x 41 cm": 220,
    "26 x 12 x 36 cm": 260,
    "28 x 16 x 38 cm": 280,
    "30 x 12 x 32 cm": 300,
    "30 x 12 x 41 cm": 300,
}
_ANCHO_DE_MAQUINA_MM = {120: 125}
_COLOR_DE_PAPEL = {"Kraft marrón": "marron", "Kraft blanco": "blanco"}
CON_MANIJA = "Con manija"
CON_LOGO = "Con logo"
RUTAS_CON_CORTE_E1 = frozenset({"R1", "R2", "R5"})
UNIDAD_CORTE_E1 = "por_kg"
_G_POR_KG = Decimal(1000)


def formato_de_combinacion(combinacion: Combinacion, gramaje: int) -> FormatoBolsa:
    """Formato de máquina de una combinación. La medida del catálogo es ancho x fuelle x largo."""
    texto = combinacion.medida.texto
    partes = _MEDIDA.match(texto)
    if partes is None or texto not in _ANCHO_REAL_MM:
        raise ValueError(f"medida sin formato de máquina: {texto!r}")
    fuelle, alto = int(partes.group(2)) * 10, int(partes.group(3)) * 10
    return FormatoBolsa.desde_mm(
        _ANCHO_REAL_MM[texto],
        alto,
        fuelle,
        gramaje,
        _COLOR_DE_PAPEL[combinacion.papel],
    )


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
