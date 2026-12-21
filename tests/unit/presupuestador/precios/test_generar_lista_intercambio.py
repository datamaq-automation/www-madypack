# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/presupuestador/precios/test_generar_lista_intercambio.py
"""Generador de la lista de intercambio: mapeo, modo parcial y solo completa. Ficticios."""

from datetime import date
from decimal import Decimal

import pytest
from src.application.precios.use_cases.lista_intercambio import generar_lista, precios_por_codigo
from src.domain.precios.events import DatosDeLista
from src.domain.precios.exceptions import ListaInvalida

from tests.unit.catalogo.vigente import CATALOGO, LOGOS, MANIJAS, MEDIDAS, PAPELES

LISTA = DatosDeLista(9101, "Lista de prueba", date(2026, 12, 1), None, Decimal("21"))
FECHA = date(2026, 12, 1)
COMB_A = CATALOGO.combinacion(PAPELES[0], MANIJAS[0], MEDIDAS[0], LOGOS[0])
COMB_B = CATALOGO.combinacion(PAPELES[0], MANIJAS[1], MEDIDAS[0], LOGOS[0])


def _generar(precios: dict[str, Decimal | None], solo_completa: bool = False):  # type: ignore[no-untyped-def]
    return generar_lista(
        lista=LISTA,
        precios=precios,
        version_politica="politica-ejemplo",
        version_capacidad="capacidad-ejemplo",
        generador_version="prueba",
        fecha=FECHA,
        solo_completa=solo_completa,
    )


def test_los_precios_por_combinacion_pasan_a_su_codigo() -> None:
    codigos = {COMB_A: "120819M100CML", COMB_B: "120819M100SML"}
    por_codigo = precios_por_codigo({COMB_A: Decimal("100"), COMB_B: None}, codigos.get)
    assert por_codigo == {"120819M100CML": Decimal("100"), "120819M100SML": None}


def test_una_combinacion_sin_codigo_es_error() -> None:
    with pytest.raises(ListaInvalida, match="no tiene código"):
        precios_por_codigo({COMB_A: Decimal("100")}, lambda c: None)


def test_modo_parcial_deja_los_pendientes_fuera_y_los_informa() -> None:
    resultado = _generar(
        {"120819M100CML": Decimal("100"), "120819M100SML": None, "CARGO-001": None}
    )
    assert [p["codigo"] for p in resultado.documento["precios"]] == ["120819M100CML"]
    assert resultado.pendientes == ("120819M100SML", "CARGO-001")
    assert resultado.completa is False


def test_solo_completa_falla_si_queda_algun_pendiente() -> None:
    with pytest.raises(ListaInvalida, match="pendientes"):
        _generar({"120819M100CML": None}, solo_completa=True)


def test_solo_completa_genera_si_todo_tiene_precio() -> None:
    resultado = _generar(
        {"120819M100CML": Decimal("100"), "CARGO-001": Decimal("50")}, solo_completa=True
    )
    assert resultado.completa is True
    assert resultado.documento["hash"].startswith("sha256:")


def test_la_procedencia_del_documento_es_www_madypack() -> None:
    doc = _generar({"120819M100CML": Decimal("100")}).documento
    assert doc["procedencia"] == {
        "generador": "www-madypack",
        "version_generador": "prueba",
        "fecha": "2026-12-01",
    }
    assert doc["politica"] == {
        "version_politica": "politica-ejemplo",
        "version_capacidad": "capacidad-ejemplo",
    }
