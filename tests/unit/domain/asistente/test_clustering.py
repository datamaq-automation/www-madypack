# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/domain/asistente/test_clustering.py
"""Pruebas de clustering no supervisado (k-medias y aglomerativo) en Python puro."""

from __future__ import annotations

import pytest
from src.domain.asistente.services.clustering import clustering_aglomerativo, kmeans

TEXTOS = (
    "hacen envios a cordoba",
    "cuanto sale el envio a domicilio",
    "quiero cotizar bolsas kraft",
    "presupuesto de bolsas blancas",
)


def test_kmeans_agrupa_y_es_determinista() -> None:
    c1 = kmeans(TEXTOS, k=2)
    c2 = kmeans(TEXTOS, k=2)
    assert c1 == c2
    assert len(c1) == 2
    assert sum(len(c.textos) for c in c1) == len(TEXTOS)
    assert all(0.0 <= c.cohesion <= 1.0 for c in c1)


def test_clustering_aglomerativo_fusiona_hasta_k() -> None:
    clusters = clustering_aglomerativo(TEXTOS, k=2)
    assert len(clusters) == 2
    grupos = [set(c.textos) for c in clusters]
    assert {"hacen envios a cordoba", "cuanto sale el envio a domicilio"} in grupos


def test_clustering_bordes_y_errores() -> None:
    assert kmeans([]) == []
    assert clustering_aglomerativo([]) == []
    with pytest.raises(ValueError, match="k debe ser"):
        kmeans(TEXTOS, k=0)
    with pytest.raises(ValueError, match="k debe ser"):
        clustering_aglomerativo(TEXTOS, k=0)
