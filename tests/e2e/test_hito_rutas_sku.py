# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/e2e/test_hito_rutas_sku.py
"""Hito de punta a punta, en memoria y sin red: ruta, SKU de las cuatro variantes,
costo por variante y lista v2 con pendientes. Datos de ejemplo, no reales.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from src.application.costeo.use_cases.ruta_de_combinacion import costo_de_bolsa_por_ruta
from src.domain.compartido.value_objects import Combinacion
from src.domain.costeo.services import costo_de_variante
from src.domain.costeo.value_objects import Etapa, Ruta, TipoEtapa
from src.domain.precios.events import DatosDeLista, construir_lista_intercambio
from src.domain.precios.services import sku_de_combinacion
from src.domain.precios.value_objects import Sku
from src.infrastructure.mysql.repositories.repositorio_rutas import RepositorioDeRutas
from src.infrastructure.mysql.repositories.repositorio_valores_memoria import (
    RepositorioDeValoresEnMemoria,
)

from tests.unit.catalogo.vigente import CATALOGO

AHORA = datetime(2026, 11, 29, 12)
FECHA = date(2026, 12, 1)
PAPEL = "Kraft marrón"
MEDIDA = "12,5 x 8 x 19 cm"


def _combinacion(manija: str, logo: str) -> Combinacion:
    return CATALOGO.combinacion(PAPEL, manija, MEDIDA, logo)


def test_la_ruta_por_defecto_da_el_costo_de_la_bolsa() -> None:
    rutas = RepositorioDeRutas(RepositorioDeValoresEnMemoria())
    ruta = Ruta("R2", (Etapa("cortado", TipoEtapa.EXTERNA, "tercerizacion"),), False, True, False)
    rutas.registrar_ruta(ruta, date(2026, 10, 1), "ejemplo", AHORA)
    rutas.registrar_costo_etapa("cortado", Decimal("2"), date(2026, 10, 1), "ejemplo", AHORA)
    # sin manija y con logo: ruta R2
    assert costo_de_bolsa_por_ruta(_combinacion("Sin manija", "Con logo"), FECHA, rutas) == Decimal(
        "2"
    )


def test_las_cuatro_variantes_tienen_sku_con_gramaje_y_costo_por_variante() -> None:
    codigos = {
        sku_de_combinacion(papel=PAPEL, medida=MEDIDA, manija=manija, logo=logo)
        for manija in ("Sin manija", "Con manija")
        for logo in ("Sin logo", "Con logo")
    }
    assert codigos == {"120819M100SML", "120819M100SMI", "120819M100CML", "120819M100CMI"}
    for codigo in codigos:
        sku = Sku.desde_codigo(codigo)
        assert sku.gramaje == 100  # 51 observados o 100 por decisión del dueño
    assert costo_de_variante(
        "CMI", costo_manijas=Decimal("3"), costo_impresion=Decimal("5")
    ) == Decimal("8")
    assert costo_de_variante("CML", costo_manijas=Decimal("3"), costo_impresion=None) == Decimal(
        "3"
    )


def test_la_lista_v2_sale_con_los_skus_y_los_pendientes_fuera() -> None:
    lista = DatosDeLista(9101, "Lista de ejemplo", FECHA, None, Decimal("21"))
    skus = {"120819M100SML": Decimal("100.00"), "120819M100CMI": None}
    resultado = construir_lista_intercambio(
        lista=lista,
        precios=skus,
        version_politica="p",
        version_capacidad="c",
        generador="www-madypack",
        version_generador="ejemplo",
        fecha=FECHA,
    )
    assert resultado.documento["version_formato"] == 2
    assert [p["codigo"] for p in resultado.documento["precios"]] == ["120819M100SML"]
    assert "120819M100CMI" in resultado.pendientes
