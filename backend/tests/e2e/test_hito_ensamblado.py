"""Hito de punta a punta sin red (#302): capacidad normal → costo por alcance → sistema vigente.

Encadena los servicios de dominio que ya están en develop, con datos sintéticos en el propio test.
No usa fixtures de xubio-api (no hay en este repo), no abre sockets y no escribe en disco.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from presupuestador.costeo.dominio.capacidad.capacidad_normal import CapacidadNormal
from presupuestador.costeo.dominio.capacidad.politica import PromedioMovil
from presupuestador.costeo.dominio.capacidad.produccion_historica import ProduccionMensual
from presupuestador.costeo.dominio.sistemas.sistemas import (
    SISTEMA_VIGENTE,
    VARIABLE_RESULTANTE,
    Alcance,
    ElementosDelCosto,
    elementos_del_alcance,
)

HOY = date(2026, 12, 1)
MESES_12 = [f"2025-{m:02d}" for m in range(12, 13)] + [f"2026-{m:02d}" for m in range(1, 12)]


def _historia(bolsas: int, meses: list[str] = MESES_12) -> list[ProduccionMensual]:
    return [ProduccionMensual(mes=mes, bolsas=Decimal(bolsas)) for mes in meses]


def _elementos_completos() -> ElementosDelCosto:
    return ElementosDelCosto(
        papel=Decimal("10"),
        pegamento=Decimal("1"),
        mano_de_obra_directa=Decimal("4"),
        manija_y_logo=Decimal("3"),
        tercerizacion=Decimal("2"),
        cuerdas_y_manijas=Decimal("1"),
        indirectos_de_produccion=Decimal("5"),
        administracion=Decimal("6"),
        comercializacion=Decimal("7"),
        financieros=Decimal("8"),
    )


def test_la_capacidad_normal_sale_del_promedio_de_12_meses_completos() -> None:
    capacidad = PromedioMovil(12).capacidad(_historia(1000), HOY)
    assert isinstance(capacidad, CapacidadNormal)
    assert capacidad.bolsas_por_mes == Decimal("1000")
    assert capacidad.criterio == "promedio-movil-12"


def test_sin_los_12_meses_completos_no_hay_capacidad_y_no_se_inventa() -> None:
    historia_incompleta = _historia(1000, MESES_12[:11])
    assert PromedioMovil(12).capacidad(historia_incompleta, HOY) is None


def test_el_costo_vigente_suma_el_alcance_integral_completo() -> None:
    total = SISTEMA_VIGENTE.costo(_elementos_completos())
    # Producción (papel, pegamento, mano de obra, manija y logo, tercerización, cuerdas,
    # indirectos) + administración + comercialización + financieros.
    assert total == Decimal("10") + 1 + 4 + 3 + 2 + 1 + 5 + 6 + 7 + 8


def test_un_elemento_pendiente_deja_el_costo_incompleto_y_no_suma_cero() -> None:
    elementos = _elementos_completos()
    elementos = ElementosDelCosto(**{**elementos.valores(), "administracion": None})
    assert SISTEMA_VIGENTE.costo(elementos) is None


def test_el_sistema_variable_solo_suma_los_elementos_variables() -> None:
    total = VARIABLE_RESULTANTE.costo(_elementos_completos())
    assert total == Decimal("10") + 1 + 4 + 3 + 2 + 1
    assert "indirectos_de_produccion" not in elementos_del_alcance(Alcance.VARIABLE)


class _SistemaDePrueba:
    nombre = "prueba-sintetica"
    alcance = elementos_del_alcance(Alcance.VARIABLE)

    def costo(self, _elementos: ElementosDelCosto) -> Decimal | None:
        return Decimal("999")


def test_agregar_un_sistema_de_prueba_no_cambia_el_vigente() -> None:
    antes = SISTEMA_VIGENTE.costo(_elementos_completos())
    sistema_nuevo = _SistemaDePrueba()
    assert sistema_nuevo.costo(_elementos_completos()) == Decimal("999")
    assert SISTEMA_VIGENTE.costo(_elementos_completos()) == antes
    assert SISTEMA_VIGENTE.alcance == elementos_del_alcance(Alcance.PRODUCCION) | (
        elementos_del_alcance(Alcance.ADMINISTRACION)
        | elementos_del_alcance(Alcance.COMERCIALIZACION)
        | elementos_del_alcance(Alcance.FINANCIEROS)
    )
