# SPDX-License-Identifier: AGPL-3.0-or-later
"""Ruta por defecto por combinación y costo desde su ruta. Valores de ejemplo, no reales."""

from datetime import date, datetime
from decimal import Decimal

from domain.catalogo.opciones import LOGOS, MANIJAS, MEDIDAS, PAPELES
from domain.catalogo.valores import Combinacion, Medida
from domain.costeo.produccion.rutas import Etapa, Ruta, TipoEtapa
from domain.costeo.valores.vigencia import RepositorioDeValores
from presupuestador.costeo.adapters.repositorio_rutas import RepositorioDeRutas
from presupuestador.costeo.application.ruta_de_combinacion import (
    costo_de_bolsa_por_ruta,
    nombre_ruta_por_defecto,
)

AHORA = datetime(2026, 11, 29, 12)
FECHA = date(2026, 12, 1)
CORTADO = Etapa("cortado", TipoEtapa.EXTERNA, "tercerizacion")
PEGADO = Etapa("pegado", TipoEtapa.PROPIA, "mano_de_obra_directa")


def _comb(manija: str, logo: str) -> Combinacion:
    return Combinacion(PAPELES[0], manija, Medida(MEDIDAS[0]), logo)


def test_la_ruta_por_defecto_sigue_manija_y_logo() -> None:
    assert nombre_ruta_por_defecto(_comb(MANIJAS[0], LOGOS[1])) == "R1"
    assert nombre_ruta_por_defecto(_comb(MANIJAS[0], LOGOS[0])) == "R7"
    assert nombre_ruta_por_defecto(_comb(MANIJAS[1], LOGOS[1])) == "R2"
    assert nombre_ruta_por_defecto(_comb(MANIJAS[1], LOGOS[0])) == "R6"


def test_el_costo_de_la_bolsa_es_el_de_su_ruta(repo: RepositorioDeValores) -> None:
    rutas = RepositorioDeRutas(repo)
    rutas.registrar_ruta(Ruta("R2", (CORTADO,), False, True, False), date(2026, 10, 1), "e", AHORA)
    rutas.registrar_costo_etapa("cortado", Decimal("2"), date(2026, 10, 1), "e", AHORA)
    costo = costo_de_bolsa_por_ruta(_comb(MANIJAS[1], LOGOS[1]), FECHA, rutas)
    assert costo == Decimal("2")


def test_sin_costo_de_una_etapa_la_bolsa_queda_pendiente(repo: RepositorioDeValores) -> None:
    rutas = RepositorioDeRutas(repo)
    rutas.registrar_ruta(Ruta("R2", (CORTADO,), False, True, False), date(2026, 10, 1), "e", AHORA)
    assert costo_de_bolsa_por_ruta(_comb(MANIJAS[1], LOGOS[1]), FECHA, rutas) is None


def test_sin_ruta_cargada_la_bolsa_queda_pendiente(repo: RepositorioDeValores) -> None:
    assert (
        costo_de_bolsa_por_ruta(_comb(MANIJAS[1], LOGOS[1]), FECHA, RepositorioDeRutas(repo))
        is None
    )
