# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/presupuestador/precios/test_intercambio.py
"""Formato de intercambio: vector de hash, claves del contrato, pendientes y errores. Ficticios."""

import json
from datetime import date
from decimal import Decimal

import pytest
from src.domain.precios.events import DatosDeLista, construir_lista_intercambio, hash_de_precios
from src.domain.precios.exceptions import ListaInvalida

LISTA = DatosDeLista(
    lista_precio_id=9101,
    nombre="Lista 2026-12 (ejemplo)",
    vigencia_desde=date(2026, 12, 1),
    vigencia_hasta=None,
    iva=Decimal("21"),
)
VERSIONES = {
    "version_politica": "politica-ejemplo-v1",
    "version_capacidad": "capacidad-ejemplo-v1",
    "generador": "www-madypack",
    "version_generador": "ejemplo",
    "fecha": date(2026, 12, 1),
}


def _lista(precios: dict[str, Decimal | None]):  # type: ignore[no-untyped-def]
    return construir_lista_intercambio(
        lista=LISTA,
        precios=precios,
        version_politica=VERSIONES["version_politica"],  # type: ignore[arg-type]
        version_capacidad=VERSIONES["version_capacidad"],  # type: ignore[arg-type]
        generador=VERSIONES["generador"],  # type: ignore[arg-type]
        version_generador=VERSIONES["version_generador"],  # type: ignore[arg-type]
        fecha=VERSIONES["fecha"],  # type: ignore[arg-type]
    )


def test_el_documento_tiene_solo_las_claves_del_contrato() -> None:
    doc = _lista({"120819M100CML": Decimal("100")}).documento
    assert set(doc) == {
        "formato",
        "version_formato",
        "simulado",
        "lista",
        "politica",
        "precios",
        "procedencia",
        "hash",
    }
    assert set(doc["lista"]) == {
        "lista_precio_id",
        "nombre",
        "vigencia_desde",
        "vigencia_hasta",
        "moneda",
        "iva",
        "precios_incluyen_iva",
    }
    assert doc["lista"]["precios_incluyen_iva"] is False and doc["lista"]["moneda"] == "ARS"


def test_los_precios_son_texto_con_dos_decimales() -> None:
    doc = _lista({"120819M100CML": Decimal("100"), "120819M100SML": Decimal("101.5")}).documento
    assert doc["precios"] == [
        {"codigo": "120819M100CML", "precio": "100.00"},
        {"codigo": "120819M100SML", "precio": "101.50"},
    ]


def test_un_pendiente_no_aparece_y_se_informa_aparte() -> None:
    resultado = _lista({"120819M100CML": Decimal("100"), "120819M100SML": None})
    assert [i["codigo"] for i in resultado.documento["precios"]] == ["120819M100CML"]
    assert resultado.pendientes == ("120819M100SML",)
    assert resultado.completa is False


def test_con_todo_cargado_la_lista_esta_completa() -> None:
    assert _lista({"120819M100CML": Decimal("100")}).completa is True


def test_un_codigo_fuera_del_catalogo_falla() -> None:
    with pytest.raises(ListaInvalida, match="fuera del catálogo"):
        _lista({"CODIGO-INVALIDO": Decimal("100")})


def test_un_precio_no_positivo_falla_y_no_se_pone_cero() -> None:
    with pytest.raises(ListaInvalida):
        _lista({"120819M100CML": Decimal("0")})


def test_sin_alicuota_no_se_exporta() -> None:
    sin_iva = DatosDeLista(9101, "Lista", date(2026, 12, 1), None, None)
    with pytest.raises(ListaInvalida, match="IVA"):
        construir_lista_intercambio(
            lista=sin_iva,
            precios={},
            version_politica="v",
            version_capacidad="v",
            generador="www-madypack",
            version_generador="v",
            fecha=date(2026, 12, 1),
        )


def test_el_hash_del_documento_coincide_con_sus_precios() -> None:
    doc = _lista({"120819M100SML": Decimal("101.5"), "120819M100CML": Decimal("100")}).documento
    assert doc["hash"] == hash_de_precios(doc["precios"])


def test_la_alicuota_es_un_numero_json_como_pide_el_formato() -> None:
    documento = _lista({})
    assert documento.documento["lista"]["iva"] == 21
    assert isinstance(documento.documento["lista"]["iva"], int)
    assert '"iva": 21' in json.dumps(documento.documento)
