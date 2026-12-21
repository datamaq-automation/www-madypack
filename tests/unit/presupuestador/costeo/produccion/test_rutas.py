# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/presupuestador/costeo/produccion/test_rutas.py
"""Etapas y rutas: costo como suma de etapas, pendiente sin sumar cero. Valores ficticios."""

from decimal import Decimal

import pytest
from src.domain.costeo.services import costo_de_ruta
from src.domain.costeo.value_objects import Etapa, Ruta, TipoEtapa

CORTADO = Etapa("cortado", TipoEtapa.EXTERNA, "tercerizacion")
CUERDA_1 = Etapa("cuerdas-1", TipoEtapa.PROPIA, "cuerdas_y_manijas")
CUERDA_2 = Etapa("cuerdas-2", TipoEtapa.PROPIA, "cuerdas_y_manijas")
MANIJA = Etapa("confeccion-manijas", TipoEtapa.PROPIA, "cuerdas_y_manijas")
PEGADO = Etapa("pegado-manijas", TipoEtapa.PROPIA, "mano_de_obra_directa", "bolsas_con_manija")
IMPRESION = Etapa("impresion-externa", TipoEtapa.EXTERNA, "tercerizacion", "bolsas_lisas")
ruta_r1 = Ruta("R1", (CORTADO, CUERDA_1, CUERDA_2, MANIJA, PEGADO, IMPRESION), True, True, False)
COSTOS = {
    "cortado": Decimal("2"),  # ejemplo ficticio
    "cuerdas-1": Decimal("1"),
    "cuerdas-2": Decimal("1"),
    "confeccion-manijas": Decimal("3"),
    "pegado-manijas": Decimal("4"),
    "impresion-externa": Decimal("5"),
}


def test_el_costo_de_la_ruta_es_la_suma_de_sus_etapas() -> None:
    # Ejemplo: 2 + 1 + 1 + 3 + 4 + 5 = 16
    assert costo_de_ruta(ruta_r1, COSTOS) == Decimal("16")


def test_una_etapa_sin_costo_deja_la_ruta_pendiente_y_no_suma_cero() -> None:
    sin_impresion = {k: v for k, v in COSTOS.items() if k != "impresion-externa"}
    assert costo_de_ruta(ruta_r1, sin_impresion) is None


def test_una_etapa_con_costo_pendiente_explicito_deja_la_ruta_pendiente() -> None:
    assert costo_de_ruta(ruta_r1, {**COSTOS, "cortado": None}) is None


def test_una_ruta_sin_etapas_no_se_puede_crear() -> None:
    with pytest.raises(ValueError):
        Ruta("vacía", (), False, False, False)


def test_una_etapa_repetida_en_la_ruta_no_se_admite() -> None:
    with pytest.raises(ValueError):
        Ruta("doble", (CORTADO, CORTADO), False, False, False)


def test_una_etapa_sin_nombre_no_se_admite() -> None:
    with pytest.raises(ValueError):
        Etapa(" ", TipoEtapa.PROPIA, "mano_de_obra_directa")


def test_una_ruta_corta_no_incluye_las_etapas_que_no_usa() -> None:
    # R2: sin manijas, con impresión externa: cortado + impresión (ejemplo: 2 + 5 = 7)
    r2 = Ruta("R2", (CORTADO, IMPRESION), False, True, False)
    assert costo_de_ruta(r2, COSTOS) == Decimal("7")
