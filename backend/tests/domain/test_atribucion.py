from __future__ import annotations

from cotizaciones.domain.atribucion import (
    LARGO_CAMPANA,
    LARGO_GCLID,
    LARGO_PAGINA,
    Atribucion,
    atribucion_desde,
)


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
    assert atribucion_desde({"referrer": "facebook.com"}).fuente == "facebook.com"


def test_utm_source_tiene_prioridad_sobre_el_sitio_de_referencia() -> None:
    datos = {"utm_source": "newsletter", "referrer": "facebook.com"}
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
