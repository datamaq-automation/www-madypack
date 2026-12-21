# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/presupuestador/costeo/valores/test_repositorio_rutas.py
"""Rutas y costos por etapa con vigencia, en ambos adaptadores. Datos ficticios."""

from datetime import date, datetime
from decimal import Decimal

import pytest
from src.domain.costeo.ports import ValoresRepository
from src.domain.costeo.value_objects import Etapa, Ruta, TipoEtapa
from src.infrastructure.mysql.repositories.repositorio_rutas import RepositorioDeRutas

AHORA = datetime(2026, 11, 29, 12)
CORTADO = Etapa("cortado", TipoEtapa.EXTERNA, "tercerizacion", "bolsas_lisas")
PEGADO = Etapa("pegado", TipoEtapa.PROPIA, "mano_de_obra_directa")
R2 = Ruta("R2", (CORTADO, PEGADO), False, False, False)


def test_una_ruta_se_guarda_y_se_lee_igual(repo: ValoresRepository) -> None:
    rutas = RepositorioDeRutas(repo)
    rutas.registrar_ruta(R2, date(2026, 10, 1), "ejemplo", AHORA)
    assert rutas.ruta_vigente("R2", date(2026, 11, 1)) == R2


def test_una_ruta_sin_valor_es_pendiente(repo: ValoresRepository) -> None:
    assert RepositorioDeRutas(repo).ruta_vigente("R9", date(2026, 11, 1)) is None


def test_un_cambio_de_ruta_respeta_la_vigencia(repo: ValoresRepository) -> None:
    rutas = RepositorioDeRutas(repo)
    rutas.registrar_ruta(R2, date(2026, 10, 1), "ejemplo", AHORA)
    cambiada = Ruta("R2", (CORTADO,), False, False, False)
    rutas.registrar_ruta(cambiada, date(2026, 12, 1), "ejemplo", AHORA)
    assert rutas.ruta_vigente("R2", date(2026, 11, 30)) == R2
    assert rutas.ruta_vigente("R2", date(2026, 12, 1)) == cambiada


def test_el_costo_de_una_etapa_tiene_vigencia(repo: ValoresRepository) -> None:
    rutas = RepositorioDeRutas(repo)
    rutas.registrar_costo_etapa("pegado", Decimal("4"), date(2026, 10, 1), "ejemplo", AHORA)
    assert rutas.costo_etapa_vigente("pegado", date(2026, 11, 1)) == Decimal("4")
    assert rutas.costo_etapa_vigente("pegado", date(2026, 9, 1)) is None


def test_un_costo_de_etapa_no_positivo_se_rechaza(repo: ValoresRepository) -> None:
    with pytest.raises(ValueError):
        RepositorioDeRutas(repo).registrar_costo_etapa(
            "pegado", Decimal("0"), date(2026, 10, 1), "e", AHORA
        )
