# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/presupuestador/precios/test_contrato_intercambio_replica.py
"""Contrato v2 con la réplica: la lista se valida contra una copia fijada de sus reglas.

Reglas de docs/FORMATO-INTERCAMBIO-LISTA.md (xubio-api, v2), copiadas: si cambian, falla aquí.
Datos sintéticos.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import date
from decimal import Decimal
from typing import Any

from src.domain.precios.events import DatosDeLista, construir_lista_intercambio

# Copia fijada de las reglas de la réplica (formato v2).
CLAVES_DOCUMENTO = {
    "formato",
    "version_formato",
    "simulado",
    "lista",
    "politica",
    "precios",
    "procedencia",
    "hash",
}
CLAVES_LISTA = {
    "lista_precio_id",
    "nombre",
    "vigencia_desde",
    "vigencia_hasta",
    "moneda",
    "iva",
    "precios_incluyen_iva",
}
CLAVES_PROCEDENCIA = {"generador", "version_generador", "fecha"}
CLAVES_POLITICA = {"version_politica", "version_capacidad"}
PATRON_SKU = re.compile(r"^\d{6}[MB]\d{3}[SC]M[LI]$")
PATRON_CARGO = re.compile(r"^CARGO-\d{3}$")
PATRON_DESC = re.compile(r"^DESC-[A-Za-z0-9-]+$")
PRECIO = re.compile(r"^\d+\.\d{2}$")


def _generar() -> dict[str, Any]:
    lista = DatosDeLista(9101, "Lista sintética", date(2026, 12, 1), None, Decimal("21"))
    precios = {
        "120819M100SML": Decimal("100"),
        "120819M100CMI": Decimal("123.45"),
        "CARGO-001": Decimal("50"),
    }
    resultado = construir_lista_intercambio(
        lista=lista,
        precios=precios,
        version_politica="p-sintetica",
        version_capacidad="c-sintetica",
        generador="www-madypack",
        version_generador="prueba",
        fecha=date(2026, 12, 1),
    )
    return resultado.documento


def test_las_claves_del_documento_son_las_del_contrato() -> None:
    doc = _generar()
    assert set(doc) == CLAVES_DOCUMENTO
    assert set(doc["lista"]) == CLAVES_LISTA
    assert set(doc["procedencia"]) == CLAVES_PROCEDENCIA
    assert set(doc["politica"]) == CLAVES_POLITICA


def test_la_version_y_la_moneda_son_las_del_contrato() -> None:
    doc = _generar()
    assert doc["version_formato"] == 2
    assert doc["lista"]["moneda"] == "ARS"
    assert doc["lista"]["precios_incluyen_iva"] is False


def test_cada_codigo_y_precio_cumple_el_patron_de_la_replica() -> None:
    for item in _generar()["precios"]:
        codigo = item["codigo"]
        assert set(item) == {"codigo", "precio"}
        assert (
            PATRON_SKU.match(codigo) or PATRON_CARGO.match(codigo) or PATRON_DESC.match(codigo)
        ), codigo
        assert PRECIO.match(item["precio"]), item["precio"]
        assert Decimal(item["precio"]) > 0


def test_el_hash_sigue_el_algoritmo_del_contrato() -> None:
    doc = _generar()
    serializado = json.dumps(
        sorted(doc["precios"], key=lambda i: i["codigo"]),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )
    esperado = "sha256:" + hashlib.sha256(serializado.encode("utf-8")).hexdigest()
    assert doc["hash"] == esperado
