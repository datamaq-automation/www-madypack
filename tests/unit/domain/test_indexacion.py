# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/domain/test_indexacion.py
from __future__ import annotations

import pytest
from src.domain.cotizaciones.services import robots_txt, sitemap_xml
from src.domain.cotizaciones.value_objects import BOTS_BLOQUEADOS, BOTS_PERMITIDOS


def test_listas_de_bots_no_se_repiten_ni_se_cruzan() -> None:
    assert len(set(BOTS_PERMITIDOS)) == len(BOTS_PERMITIDOS)
    assert len(set(BOTS_BLOQUEADOS)) == len(BOTS_BLOQUEADOS)
    assert not set(BOTS_PERMITIDOS) & set(BOTS_BLOQUEADOS)


def test_buscadores_comerciales_no_se_bloquean() -> None:
    comerciales = {"Baiduspider", "SemrushBot-SWA", "AwarioSmartBot", "AwarioRssBot", "GoogleOther"}
    assert not comerciales & set(BOTS_BLOQUEADOS)


def test_con_true_cada_bot_permitido_tiene_allow_y_cada_bloqueado_disallow() -> None:
    robots = robots_txt(indexable=True)
    for bot in BOTS_PERMITIDOS:
        assert f"User-agent: {bot}\nAllow: /\n" in robots, bot
    for bot in BOTS_BLOQUEADOS:
        assert f"User-agent: {bot}\nDisallow: /\n" in robots, bot
    assert "Sitemap: https://madypack.com.ar/sitemap.xml\n" in robots


def test_politica_a_bloquea_entrenamiento_y_permite_busqueda() -> None:
    # Política A (07/11/2026): entrenamiento bloqueado; búsqueda y respuesta de IA permitidas.
    entrenamiento = {
        "GPTBot",
        "ClaudeBot",
        "MistralAI-Training",
        "Google-Extended",
        "Applebot-Extended",
    }
    busqueda = {
        "OAI-SearchBot",
        "ChatGPT-User",
        "PerplexityBot",
        "Perplexity-User",
        "Claude-SearchBot",
        "Claude-User",
        "Amzn-SearchBot",
        "Applebot",
    }
    assert entrenamiento <= set(BOTS_BLOQUEADOS)
    assert not entrenamiento & set(BOTS_PERMITIDOS)
    assert busqueda <= set(BOTS_PERMITIDOS)
    assert not busqueda & set(BOTS_BLOQUEADOS)


def test_con_false_no_hay_allow_de_bots() -> None:
    robots = robots_txt(indexable=False)
    assert robots == "User-agent: *\nDisallow: /\n"
    assert "Allow" not in robots
    assert "Sitemap:" not in robots


def test_nombres_no_confirmados_no_estan_en_las_listas() -> None:
    # No confirmados en documentación oficial, o deprecados: fuera de la lista hasta confirmarlos.
    no_confirmados = {
        "CitibotSiteCrawler",
        "QualifiedBot",
        "Cotoyogi",
        "FishBot",
        "BorderxBot",
        "NavuBot",
        "WARDBot",
        "cohere-ai",
        "atlassian-bot",
        "PetalBot",
        "Claude-Web",
        "anthropic-ai",
        "omgili",
    }
    assert not no_confirmados & set(BOTS_PERMITIDOS)
    assert not no_confirmados & set(BOTS_BLOQUEADOS)


def test_sitemap_con_fechas_agrega_lastmod_solo_donde_hay_fecha() -> None:
    xml = sitemap_xml({"/": "2026-11-26"})
    assert "<loc>https://madypack.com.ar/</loc>\n    <lastmod>2026-11-26</lastmod>" in xml
    assert xml.count("<lastmod>") == 1


def test_sitemap_sin_fechas_no_inventa_lastmod() -> None:
    assert "lastmod" not in sitemap_xml()


def test_sitemap_rechaza_fechas_mal_formadas() -> None:
    with pytest.raises(ValueError, match="fecha inválida"):
        sitemap_xml({"/": "ayer"})
