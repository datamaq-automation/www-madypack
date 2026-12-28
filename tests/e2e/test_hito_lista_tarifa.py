# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/e2e/test_hito_lista_tarifa.py
"""Hito de punta a punta sin red: lista de 88 SKU con costos sintéticos, tarifa F + v*q y
API pública sin rutas con costos. Datos sintéticos; la lista sale marcada como simulada.
"""

from __future__ import annotations

import re
from datetime import date
from decimal import Decimal
from itertools import product
from typing import Any, cast

from src.domain.precios.events import DatosDeLista, TarifaDosPartes, construir_lista_intercambio
from src.domain.precios.services import gramaje_de_combinacion
from src.infrastructure.composicion.costo_sku import (
    CostosDeBolsa,
    ParametrosDeMargen,
    precios_por_sku,
)
from src.infrastructure.fastapi.dependencies.ip_cliente import IpConfig
from src.infrastructure.fastapi.routers.cotizaciones import crear_router

from tests.unit.catalogo.vigente import CATALOGO, LOGOS, MANIJAS, MEDIDAS, PAPELES


def test_la_lista_completa_de_88_skus_sale_simulada_y_valida() -> None:
    base = {
        (papel, medida, gramaje_de_combinacion(papel, medida, manija, logo)): Decimal("10")
        for papel, medida, manija, logo in product(PAPELES, MEDIDAS, MANIJAS, LOGOS)
    }
    costos = CostosDeBolsa(base=base, manijas=Decimal("3"), impresion=Decimal("5"), descartables={})
    margen = ParametrosDeMargen(margen=Decimal("0"), piso=Decimal("0"), techo=Decimal("0.30"))
    precios = precios_por_sku(costos, margen, CATALOGO)
    assert len(precios) == 88
    assert all(valor is not None and valor > 0 for valor in precios.values())

    lista = construir_lista_intercambio(
        lista=DatosDeLista(9101, "Lista sintética", date(2026, 12, 1), None, Decimal("21")),
        precios=precios,
        version_politica="p-sintetica",
        version_capacidad="c-sintetica",
        generador="www-madypack",
        version_generador="prueba",
        fecha=date(2026, 12, 1),
        simulado=True,
    )
    assert lista.completa is True
    assert lista.documento["simulado"] is True
    assert lista.documento["version_formato"] == 2
    assert len(lista.documento["precios"]) == 88


def test_la_tarifa_de_dos_partes_es_F_mas_v_por_q() -> None:
    tarifa = TarifaDosPartes(cargo_fijo=Decimal("15000"), precio_variable=Decimal("12.5"))
    assert tarifa.total(1000) == Decimal("27500")
    assert tarifa.precio_efectivo(1000) == Decimal("27.5")


def test_la_api_publica_no_tiene_rutas_que_devuelvan_costos_o_margenes() -> None:
    router = crear_router(
        cast(Any, None),
        ip_config=IpConfig(confiar_proxy=False, proxies=()),
        commit="prueba",
        catalogo=CATALOGO,
    )
    rutas = {getattr(r, "path", "") for r in router.routes}
    assert rutas, "el router debe tener rutas"
    assert not [r for r in rutas if re.search(r"costo|margen|tarifa|version_precios", r)]
