# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/application/test_presentacion_y_desglose.py
"""Presentación del precio y desglose en el registro. Valores de ejemplo, NO son precios reales."""

from dataclasses import replace
from decimal import Decimal

from src.adapters.cotizaciones.gateways.estrategia_formulario import EstrategiaFormularioGateway
from src.adapters.cotizaciones.presenters.presentacion import SoloNeto
from src.application.cotizaciones.use_cases.estimar_valor import EstimarValorConversionUseCase
from src.application.cotizaciones.use_cases.registrar_cotizacion import (
    Politica,
    RegistrarCotizacionUseCase,
)
from src.domain.cotizaciones.entities import CANAL_FORMULARIO
from src.domain.cotizaciones.value_objects import DesgloseIva

from tests.unit.application.fakes import (
    PreciosFalsos,
    RelojFijo,
    RepositorioEnMemoria,
    hash_ip_de_prueba,
)
from tests.unit.application.test_valor_en_registro import COMBINACION, POLITICA, _entrada
from tests.unit.catalogo.vigente import CATALOGO

# Ejemplo (ficticio): precio unitario 100; 2 000 bolsas -> neto 200 000; alícuota 21 % de ejemplo.
PRECIO_EJEMPLO = Decimal("100")


def _caso(politica: Politica) -> tuple[RegistrarCotizacionUseCase, RepositorioEnMemoria]:
    repo = RepositorioEnMemoria()
    estimador = EstimarValorConversionUseCase(
        {CANAL_FORMULARIO: EstrategiaFormularioGateway()},
        PreciosFalsos({COMBINACION: PRECIO_EJEMPLO}),
    )
    caso = RegistrarCotizacionUseCase(
        repo, None, RelojFijo(), hash_ip_de_prueba, politica, estimador=estimador, catalogo=CATALOGO
    )
    return caso, repo


def test_con_alicuota_el_resultado_trae_neto_iva_y_total() -> None:
    caso, _ = _caso(replace(POLITICA, alicuota_iva=Decimal("0.21")))
    resultado = caso.execute(_entrada())
    assert resultado.desglose == DesgloseIva(
        neto=Decimal("200000"),
        alicuota=Decimal("0.21"),
        iva=Decimal("42000.00"),
        total=Decimal("242000.00"),
    )
    assert resultado.valor_estimado == Decimal("200000")


def test_sin_alicuota_el_iva_queda_pendiente_y_el_neto_sigue() -> None:
    caso, _ = _caso(POLITICA)  # alicuota_iva None por defecto
    resultado = caso.execute(_entrada())
    assert resultado.desglose is not None
    assert resultado.desglose.neto == Decimal("200000")
    assert resultado.desglose.iva is None and resultado.desglose.total is None


def test_la_presentacion_vigente_publica_el_neto() -> None:
    d = DesgloseIva.desde_neto(Decimal("200000"), Decimal("0.21"))
    assert SoloNeto().valor_publico(d) == Decimal("200000")
    assert SoloNeto().valor_publico(DesgloseIva.desde_neto(None, Decimal("0.21"))) is None
