# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/domain/asistente/test_ir_grafos.py
"""Pruebas de ranking por grafos PageRank y HITS (#275)."""

from __future__ import annotations

import pytest
from src.domain.asistente.services.ir_grafos import (
    GrafoConocimiento,
    combinar_ranking,
    hits,
    pagerank,
)


def _grafo_ejemplo() -> GrafoConocimiento:
    nodos = ["guia_general", "faq_envios", "faq_plazos", "cat_kraft"]
    aristas = [
        ("guia_general", "cat_kraft"),
        ("faq_envios", "cat_kraft"),
        ("faq_plazos", "cat_kraft"),
        ("guia_general", "faq_envios"),
    ]
    return GrafoConocimiento.construir(nodos, aristas)


def test_pagerank_suma_uno_y_destaca_nodo_mas_referenciado() -> None:
    pr = pagerank(_grafo_ejemplo())
    assert sum(pr.values()) == pytest.approx(1.0, abs=1e-6)
    assert pr["cat_kraft"] > pr["faq_plazos"]


def test_hits_identifica_autoridad_y_hub() -> None:
    res = hits(_grafo_ejemplo())
    assert res.autoridades["cat_kraft"] > res.autoridades["faq_plazos"]
    assert res.hubs["guia_general"] > res.hubs["cat_kraft"]


def test_combinar_ranking_y_validaciones() -> None:
    pr = pagerank(_grafo_ejemplo())
    ranking = combinar_ranking({"faq_envios": 0.8, "cat_kraft": 0.7}, pr, peso_texto=0.7)
    assert ranking[0][0] in ("faq_envios", "cat_kraft")
    assert pagerank(GrafoConocimiento.construir([], [])) == {}
    with pytest.raises(ValueError, match="amortiguamiento"):
        pagerank(_grafo_ejemplo(), amortiguamiento=1.0)
