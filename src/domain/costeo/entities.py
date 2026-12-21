# SPDX-License-Identifier: AGPL-3.0-or-later
# src/domain/costeo/entities.py
"""Entidades del costeo: fuentes vacías, políticas de capacidad, sistemas de costo y vigencias."""

from __future__ import annotations

import hashlib
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from src.domain.costeo.exceptions import ValorNoAplicable
from src.domain.costeo.ports import CapacidadNormalRepository, SistemaCostoRepository
from src.domain.costeo.value_objects import (
    _PRODUCCION,
    _VARIABLES,
    Alcance,
    CapacidadNormal,
    ElementosDelCosto,
    ProduccionMensual,
    RenglonDeGasto,
    ValorVigente,
)


class FuenteDeGastosVacia:
    """Adaptador de hoy: sin conexión a Xubio para gastos. Sin renglones: todo queda pendiente."""

    def renglones(self, desde: date, hasta: date) -> list[RenglonDeGasto]:
        del desde, hasta  # el adaptador vacío no consulta nada
        return []


class FuenteDeGastosFinancierosVacia:
    """Adaptador de hoy: sin fuente conectada. Siempre pendiente; nunca un cero."""

    def importe_mensual(self, desde: date, hasta: date) -> Decimal | None:
        del desde, hasta  # el adaptador vacío no consulta nada
        return None


def _mes_anterior(anio: int, mes: int) -> tuple[int, int]:
    return (anio - 1, 12) if mes == 1 else (anio, mes - 1)


def _ultimos_meses(hoy: date, cantidad: int) -> list[str]:
    """Los `cantidad` meses completos anteriores al mes de `hoy`, del más viejo al más nuevo."""
    anio, mes = hoy.year, hoy.month
    meses: list[str] = []
    for _ in range(cantidad):
        anio, mes = _mes_anterior(anio, mes)
        meses.append(f"{anio:04d}-{mes:02d}")
    return list(reversed(meses))


def version_capacidad(nombre: str, historia_usada: Sequence[ProduccionMensual]) -> str:
    """Huella de la política y de los meses usados. Solo el hash: sin números sueltos."""
    detalle = ";".join(f"{m.mes}:{m.bolsas}" for m in sorted(historia_usada, key=lambda m: m.mes))
    huella = hashlib.sha256(f"{nombre}|{detalle}".encode()).hexdigest()[:16]
    return f"capacidad;politica={nombre};historia={huella}"


class PromedioMovil:
    """Promedio de los últimos `meses` meses completos. Si falta un mes, no hay capacidad."""

    def __init__(self, meses: int) -> None:
        if meses <= 0:
            raise ValueError("el promedio móvil necesita al menos un mes")
        self._meses = meses
        self.nombre = f"promedio-movil-{meses}"

    def capacidad(self, historia: Sequence[ProduccionMensual], hoy: date) -> CapacidadNormal | None:
        por_mes = {m.mes: m for m in historia}
        esperados = _ultimos_meses(hoy, self._meses)
        if any(mes not in por_mes for mes in esperados):
            return None
        usados = [por_mes[mes] for mes in esperados]
        promedio = sum((m.bolsas for m in usados), Decimal(0)) / Decimal(self._meses)
        if promedio <= 0:
            return None
        return CapacidadNormal(
            bolsas_por_mes=promedio,
            criterio=self.nombre,
            version=version_capacidad(self.nombre, usados),
        )


def version_potencial(nombre: str, bolsas_por_minuto: Decimal, minutos_por_mes: Decimal) -> str:
    """Huella de la política y de sus parámetros: solo el hash, sin los números."""
    detalle = f"{nombre}|{bolsas_por_minuto}|{minutos_por_mes}"
    huella = hashlib.sha256(detalle.encode()).hexdigest()[:16]
    return f"capacidad;politica={nombre};parametros={huella}"


class CapacidadPotencial:
    """Capacidad potencial: lo que la máquina podría producir (velocidad por minutos productivos).

    No mira la historia: es un dato de la máquina, no de la producción real. Los parámetros los pasa
    quien construye la política, desde una fuente confidencial (fuera del repo); no tienen valor por
    defecto. Es otra estrategia para el costeo: no reemplaza a la vigente (promedio de 12 meses).
    """

    def __init__(self, bolsas_por_minuto: Decimal, minutos_por_mes: Decimal) -> None:
        if bolsas_por_minuto <= 0 or minutos_por_mes <= 0:
            raise ValueError("la capacidad potencial necesita velocidad y minutos positivos")
        self._bolsas_por_minuto = bolsas_por_minuto
        self._minutos_por_mes = minutos_por_mes
        self.nombre = "capacidad-potencial"

    def capacidad(self, historia: Sequence[ProduccionMensual], hoy: date) -> CapacidadNormal | None:
        bolsas_por_mes = self._bolsas_por_minuto * self._minutos_por_mes
        return CapacidadNormal(
            bolsas_por_mes=bolsas_por_mes,
            criterio=self.nombre,
            version=version_potencial(self.nombre, self._bolsas_por_minuto, self._minutos_por_mes),
        )


VIGENTE: CapacidadNormalRepository = PromedioMovil(meses=12)


def elementos_del_alcance(alcance: Alcance) -> frozenset[str]:
    """Qué elementos incluye cada alcance."""
    if alcance is Alcance.VARIABLE:
        return _VARIABLES
    if alcance is Alcance.PRODUCCION:
        return _PRODUCCION
    if alcance is Alcance.ADMINISTRACION:
        return frozenset({"administracion"})
    if alcance is Alcance.COMERCIALIZACION:
        return frozenset({"comercializacion"})
    return frozenset({"financieros"})


def total_del_alcance(elementos: ElementosDelCosto, alcance: frozenset[str]) -> Decimal | None:
    """Suma los elementos del alcance. Si falta alguno, devuelve None (incompleto, no suma cero)."""
    valores = elementos.valores()
    total = Decimal(0)
    for nombre in alcance:
        valor = valores.get(nombre)
        if valor is None:
            return None  # pendiente: no se suma un cero en su lugar
        total += valor
    return total


@dataclass(frozen=True, slots=True)
class _Sistema:
    nombre: str
    alcance: frozenset[str]

    def costo(self, elementos: ElementosDelCosto) -> Decimal | None:
        return total_del_alcance(elementos, self.alcance)


# Estrategias. El vigente es el integral normalizado; los demás existen sin cablear.
COMPLETO_POR_ABSORCION: SistemaCostoRepository = _Sistema(
    "completo-por-absorcion", elementos_del_alcance(Alcance.PRODUCCION)
)

# El integral es el costo de producto: producción, administración y comercialización. Los gastos
# financieros van en un renglón aparte (DesgloseDelPrecio), nunca dentro de este costo.
COMPLETO_INTEGRAL: SistemaCostoRepository = _Sistema(
    "completo-integral",
    elementos_del_alcance(Alcance.PRODUCCION)
    | elementos_del_alcance(Alcance.ADMINISTRACION)
    | elementos_del_alcance(Alcance.COMERCIALIZACION),
)

VARIABLE_RESULTANTE: SistemaCostoRepository = _Sistema(
    "variable-resultante", elementos_del_alcance(Alcance.VARIABLE)
)

# Vigente (29/11): completo normalizado integral. La normalización (capacidad normal) viene en los
# elementos; este sistema solo suma el alcance integral.
COMPLETO_NORMALIZADO_INTEGRAL: SistemaCostoRepository = COMPLETO_INTEGRAL

SISTEMA_VIGENTE: SistemaCostoRepository = COMPLETO_NORMALIZADO_INTEGRAL


def validar_cambio(ultimo: ValorVigente | None, desde: date) -> None:
    """Un cambio nuevo no puede empezar antes ni el mismo día que el último valor de la clave."""
    if ultimo is not None and desde <= ultimo.desde:
        raise ValorNoAplicable(
            f"el valor de {ultimo.clave} ya empezó el {ultimo.desde.isoformat()}: "
            "un cambio nuevo tiene que empezar después"
        )


def cerrar_vigente(ultimo: ValorVigente, desde: date) -> ValorVigente:
    """El valor anterior queda vigente hasta el día en que empieza el nuevo. Devuelve la copia
    cerrada."""
    return ValorVigente(
        clave=ultimo.clave,
        contenido=ultimo.contenido,
        desde=ultimo.desde,
        hasta=desde,
        registrado_por=ultimo.registrado_por,
        registrado_en=ultimo.registrado_en,
    )
