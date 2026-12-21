# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/remuneraciones/test_politicas.py
"""Políticas salariales: Real, Convenio y «pendiente». Valores de ejemplo: la escala pública FGB
(fixture)."""

from datetime import date
from decimal import Decimal

import pytest
from src.domain.remuneraciones.services import PoliticaConvenio, PoliticaReal, costo_con_politica
from src.domain.remuneraciones.value_objects import BaseHoraria, Categoria, EscalaSalarial

# Fixture: escala pública de la FGB, octubre de 2026 (categoría 10). No son valores de Madygraf.
ESCALA_FGB_OCT = EscalaSalarial(desde=date(2026, 10, 1), mensuales={10: Decimal("2151737.88")})
ESCALA_FGB_DIC = EscalaSalarial(desde=date(2026, 12, 1), mensuales={10: Decimal("2184513.45")})
CAT10 = Categoria(10)
B184 = BaseHoraria(184)


class FuenteFalsa:
    """Fuente de salarios de prueba: un solo valor para la categoría 1 (ficticio)."""

    def mensual(self, categoria: int, fecha: date) -> tuple[Decimal, str] | None:
        if categoria == 1:
            return Decimal("1000000"), "real;ejemplo=v1"  # valor de ejemplo, NO real
        return None


def test_la_hora_sale_del_mensual_sobre_la_base_horaria() -> None:
    # Ejemplo público: 2 151 737,88 / 184 = 11 694,23 (coincide con la escala publicada).
    assert ESCALA_FGB_OCT.hora(CAT10, B184) == Decimal("11694.23")
    assert ESCALA_FGB_OCT.hora(CAT10, BaseHoraria(150)) == Decimal("14344.92")


def test_convenio_toma_la_escala_vigente_en_la_fecha() -> None:
    politica = PoliticaConvenio([ESCALA_FGB_DIC, ESCALA_FGB_OCT])
    octubre = politica.costo(CAT10, B184, date(2026, 11, 15))
    diciembre = politica.costo(CAT10, B184, date(2026, 12, 3))
    assert octubre is not None and octubre.mensual == Decimal("2151737.88")
    assert diciembre is not None and diciembre.mensual == Decimal("2184513.45")
    assert octubre.politica == "convenio" and octubre.version == "convenio;desde=2026-10-01"


def test_antes_de_la_primera_escala_no_hay_costo_convenio() -> None:
    politica = PoliticaConvenio([ESCALA_FGB_OCT])
    assert politica.costo(CAT10, B184, date(2026, 9, 30)) is None


def test_una_categoria_fuera_de_la_escala_queda_pendiente() -> None:
    politica = PoliticaConvenio([ESCALA_FGB_OCT])
    assert politica.costo(Categoria(99), B184, date(2026, 11, 1)) is None


def test_real_lee_la_fuente_y_deja_la_version() -> None:
    costo = PoliticaReal(FuenteFalsa()).costo(Categoria(1), B184, date(2026, 11, 1))
    assert costo is not None
    assert costo.mensual == Decimal("1000000") and costo.hora == Decimal("5434.78")
    assert costo.politica == "real" and costo.version == "real;ejemplo=v1"


def test_real_sin_dato_queda_pendiente_y_nunca_cero() -> None:
    assert PoliticaReal(FuenteFalsa()).costo(Categoria(2), B184, date(2026, 11, 1)) is None


def test_sin_politica_definida_el_costo_es_pendiente() -> None:
    assert costo_con_politica(None, CAT10, B184, date(2026, 11, 1)) is None


@pytest.mark.parametrize("base", [184, 175, 150])
def test_las_bases_horarias_validas_se_aceptan(base: int) -> None:
    assert BaseHoraria(base).horas == base


def test_una_base_horaria_invalida_se_rechaza() -> None:
    with pytest.raises(ValueError):
        BaseHoraria(160)
