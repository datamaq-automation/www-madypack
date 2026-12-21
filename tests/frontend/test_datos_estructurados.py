# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/frontend/test_datos_estructurados.py
"""Los datos estructurados de la portada no declaran un `Product` sin oferta ni reseña.

Search Console marca como no válido cualquier `Product` del JSON-LD que no tenga `offers`,
`review` o `aggregateRating` («Fragmentos de productos»). Lo que MadyPack ofrece son bolsas
fabricadas a pedido, así que se describe como `Service`. Este test cuida que no vuelva un
`Product` sin esos campos.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

RAIZ_REPO = Path(__file__).resolve().parents[2]
HTML = (RAIZ_REPO / "public" / "index.html").read_text(encoding="utf-8")
CAMPOS_REQUERIDOS_PRODUCTO = ("offers", "review", "aggregateRating")


def _bloques_jsonld() -> list[Any]:
    bloques = re.findall(r'<script type="application/ld\+json">(.*?)</script>', HTML, re.S)
    return [json.loads(b) for b in bloques]


def _nodos(dato: Any) -> list[dict[str, Any]]:
    """Recorre el JSON-LD y devuelve todos los objetos con `@type`."""
    encontrados: list[dict[str, Any]] = []
    if isinstance(dato, dict):
        if "@type" in dato:
            encontrados.append(dato)
        for valor in dato.values():
            encontrados.extend(_nodos(valor))
    elif isinstance(dato, list):
        for valor in dato:
            encontrados.extend(_nodos(valor))
    return encontrados


def _tipos() -> list[str]:
    return [n["@type"] for bloque in _bloques_jsonld() for n in _nodos(bloque)]


def test_ningun_product_queda_sin_oferta_resena_ni_puntaje() -> None:
    for bloque in _bloques_jsonld():
        for nodo in _nodos(bloque):
            if nodo.get("@type") == "Product":
                tiene = [c for c in CAMPOS_REQUERIDOS_PRODUCTO if c in nodo]
                assert tiene, f"Product sin offers, review ni aggregateRating: {nodo.get('name')}"


def test_lo_ofrecido_se_describe_como_service() -> None:
    negocio = next(
        n
        for bloque in _bloques_jsonld()
        for n in _nodos(bloque)
        if n.get("@type") == "LocalBusiness"
    )
    ofertas = negocio["makesOffer"]
    tipos = [o["itemOffered"]["@type"] for o in ofertas]
    assert tipos == ["Service"] * 5


def test_localbusiness_y_faqpage_siguen_presentes() -> None:
    tipos = _tipos()
    assert "LocalBusiness" in tipos
    assert "FAQPage" in tipos
