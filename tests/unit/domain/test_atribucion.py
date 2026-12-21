# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/domain/test_atribucion.py
from __future__ import annotations

import pytest
from src.domain.cotizaciones.entities import Atribucion
from src.domain.cotizaciones.services import atribucion_desde, canal_de, normalizar_referrer
from src.domain.cotizaciones.value_objects import LARGO_CAMPANA, LARGO_GCLID, LARGO_PAGINA


def test_visita_con_campana_de_google_ads_guarda_los_cinco_campos() -> None:
    datos = {
        "gclid": "Cj0KCQ_abc-123",
        "utm_source": "google",
        "utm_medium": "cpc",
        "utm_campaign": "bolsas-pilar",
        "pagina_entrada": "/",
    }
    assert atribucion_desde(datos) == Atribucion(
        fuente="google",
        medio="cpc",
        campana="bolsas-pilar",
        pagina_entrada="/",
        gclid="Cj0KCQ_abc-123",
    )


def test_sin_parametros_ni_referencia_la_fuente_es_directo() -> None:
    assert atribucion_desde({}) == Atribucion(fuente="directo")


def test_sin_utm_la_fuente_es_el_sitio_de_referencia() -> None:
    assert (
        atribucion_desde({"referrer": "newsletter.example.com"}).fuente == "newsletter.example.com"
    )


def test_utm_source_tiene_prioridad_sobre_el_sitio_de_referencia() -> None:
    datos = {"utm_source": "newsletter", "referrer": "facebook.com"}
    assert atribucion_desde(datos).medio == ""
    assert atribucion_desde(datos).fuente == "newsletter"


def test_gclid_solo_conserva_caracteres_validos() -> None:
    assert atribucion_desde({"gclid": "ab<script>12 3"}).gclid == "abscript123"


def test_valores_largos_se_recortan() -> None:
    datos = {
        "utm_campaign": "c" * 500,
        "pagina_entrada": "/" + "p" * 500,
        "gclid": "g" * 500,
    }
    origen = atribucion_desde(datos)
    assert len(origen.campana) == LARGO_CAMPANA
    assert len(origen.pagina_entrada) == LARGO_PAGINA
    assert len(origen.gclid) == LARGO_GCLID


def test_caracteres_de_control_se_quitan_y_el_html_se_guarda_como_texto() -> None:
    origen = atribucion_desde({"utm_campaign": "a\x00b\nc<b>d</b>"})
    assert origen.campana == "abc<b>d</b>"


def test_espacios_alrededor_se_quitan() -> None:
    assert atribucion_desde({"utm_medium": "  cpc  "}).medio == "cpc"


@pytest.mark.parametrize(
    ("crudo", "esperado"),
    [
        ("www.google.com", ("google", "organic")),
        ("google.com.ar", ("google", "organic")),
        ("WWW.Google.es.", ("google", "organic")),
        ("www.bing.com", ("bing", "organic")),
        ("duckduckgo.com", ("duckduckgo", "organic")),
        ("lm.facebook.com", ("facebook", "social")),
        ("l.facebook.com", ("facebook", "social")),
        ("m.facebook.com", ("facebook", "social")),
        ("l.instagram.com", ("instagram", "social")),
        ("chatgpt.com", ("chatgpt.com", "ia")),
        ("www.perplexity.ai", ("perplexity.ai", "ia")),
        ("gemini.google.com", ("gemini.google.com", "ia")),
        ("www.ejemplo.com.ar", ("ejemplo.com.ar", "")),
        ("notgoogle.com", ("notgoogle.com", "")),
        ("", ("", "")),
    ],
)
def test_normalizar_referrer(crudo: str, esperado: tuple[str, str]) -> None:
    assert normalizar_referrer(crudo) == esperado


def test_referrer_crudo_completa_fuente_y_medio() -> None:
    a = atribucion_desde({"referrer": "www.google.com"})
    assert (a.fuente, a.medio) == ("google", "organic")


def test_utm_medium_tiene_prioridad_sobre_el_medio_del_referrer() -> None:
    a = atribucion_desde({"referrer": "lm.facebook.com", "utm_medium": "paid_social"})
    assert (a.fuente, a.medio) == ("facebook", "paid_social")


@pytest.mark.parametrize(
    ("crudo", "canal"),
    [
        ("www.google.com", "organico"),
        ("lm.facebook.com", "meta"),
        ("chatgpt.com", "ia"),
        ("www.ejemplo.com", "otro"),
        ("", "directo"),
    ],
)
def test_el_canal_no_cambia_al_normalizar(crudo: str, canal: str) -> None:
    a = atribucion_desde({"referrer": crudo})
    assert canal_de(a.fuente, a.medio, a.gclid) == canal
