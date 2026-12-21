# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/presupuestador/costeo/produccion/test_capacidad_etapas.py
"""Capacidad por etapa y cuello de botella. Valores de ejemplo, no reales."""

from decimal import Decimal

from src.domain.costeo.services import capacidad_de_ruta
from src.domain.costeo.value_objects import CapacidadNormal, Etapa, Ruta, TipoEtapa

CORTADO = Etapa("cortado", TipoEtapa.EXTERNA, "tercerizacion")
PEGADO = Etapa("pegado", TipoEtapa.PROPIA, "mano_de_obra_directa")
RUTA = Ruta("R2", (CORTADO, PEGADO), False, False, False)


def _cap(bolsas: str, nombre: str) -> CapacidadNormal:
    return CapacidadNormal(
        bolsas_por_mes=Decimal(bolsas), criterio="promedio-movil-12", version=f"v-{nombre}"
    )


def test_la_capacidad_de_la_ruta_es_la_de_su_etapa_mas_lenta() -> None:
    capacidades = {"cortado": _cap("90000", "cortado"), "pegado": _cap("70000", "pegado")}
    resultado = capacidad_de_ruta(RUTA, capacidades)
    assert resultado is not None
    assert resultado.bolsas_por_mes == Decimal("70000")
    assert resultado.cuello_de_botella == "pegado"
    assert resultado.versiones == ("v-cortado", "v-pegado")


def test_una_etapa_sin_capacidad_deja_la_ruta_sin_capacidad() -> None:
    assert capacidad_de_ruta(RUTA, {"cortado": _cap("90000", "cortado")}) is None


def test_no_se_asume_la_capacidad_de_otra_etapa() -> None:
    capacidades = {"cortado": _cap("90000", "cortado"), "pegado": None}
    assert capacidad_de_ruta(RUTA, capacidades) is None
