# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/presupuestador/precios/test_version_precios.py
"""Versión de la lista de precios (ISO 9001): huella del YAML, base y fecha; sin margen."""

from datetime import date
from decimal import Decimal

from src.application.precios.use_cases.precios_costo_mas_margen import PreciosCostoMasMargen
from src.domain.compartido.value_objects import Cantidad
from src.infrastructure.composicion.fuente_costo_mas_margen import version_de

from tests.unit.catalogo.vigente import CATALOGO

CONTENIDO = b"precios:\n  margen: 0.37\n  cantidad_de_referencia: 1000\n"
CARGADA = date(2026, 11, 29)


def test_la_version_identifica_el_archivo_y_la_base() -> None:
    version = version_de(CONTENIDO, "completo", CARGADA)
    assert version.startswith("costo-mas-margen;base=completo;yaml=")
    assert version.endswith(";cargada=2026-11-29")


def test_cambiar_el_archivo_cambia_la_version() -> None:
    otra = CONTENIDO.replace(b"0.37", b"0.38")
    assert version_de(CONTENIDO, "completo", CARGADA) != version_de(otra, "completo", CARGADA)


def test_la_version_no_expone_el_margen_ni_los_costos() -> None:
    version = version_de(CONTENIDO, "completo", CARGADA)
    assert "0.37" not in version and "margen=" not in version and "costo_" not in version


def test_la_base_distinta_cambia_la_version() -> None:
    assert version_de(CONTENIDO, "completo", CARGADA) != version_de(CONTENIDO, "variable", CARGADA)


class _CostosFijos:
    def costo_variable(self, combinacion: object, bolsas: int) -> Decimal:
        return Decimal("10")

    def costo_completo(self, combinacion: object, bolsas: int) -> Decimal:
        return Decimal("12")


def test_la_fuente_informa_su_version_y_por_defecto_es_vacia() -> None:
    con_version = PreciosCostoMasMargen(_CostosFijos(), Decimal("0.3"), 1000, "completo", "v-1")
    sin_version = PreciosCostoMasMargen(_CostosFijos(), Decimal("0.3"), 1000, "completo")
    combinacion = next(iter(CATALOGO.combinaciones()))
    assert con_version.version == "v-1"
    assert sin_version.version == ""
    assert con_version.precio_unitario(combinacion, Cantidad(1000)) == Decimal(
        "15.60"
    )  # base completo: 12 x 1,30
