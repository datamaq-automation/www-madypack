# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/domain/test_redirecciones.py
from __future__ import annotations

import pytest
from src.domain.cotizaciones.value_objects import (
    EXTENSIONES_410,
    PAGINAS_PROPIAS,
    PENDIENTES,
    PREFIJOS_410,
    REDIRECCIONES_301,
    RUTAS_410,
    Redireccion,
)
from src.infrastructure.settings.config import RAIZ_REPO

FRONTEND = RAIZ_REPO / "public"
INDEX = (FRONTEND / "index.html").read_text(encoding="utf-8")

# Rutas de WordPress que existían en producción (inventario del 22/10).
RUTAS_WORDPRESS: frozenset[str] = frozenset(
    {
        "/terminos-y-condiciones/",
        "/contacto/",
        "/productos/",
        "/checkout/",
        "/mi-cuenta/",
        "/quienes-somos/",
        "/politica-de-privacidad/",
        "/cotizacion/",
        "/agradecimiento/",
        "/gracias/",
        "/site/quienes-somos/",
        "/product-category/bolsas-papel/",
        "/productos/servicio-de-confeccion-de-bolsas-de-papel/",
        "/productos/1833/",
        "/productos/bolsa-de-papel-16x10x24/",
        "/productos/bolsa-de-papel-12x08x19-marron-100gr/",
        "/productos/bolsa-de-papel-26x12x36-marron-100gr/",
        "/productos/bolsa-de-papel-30x12x41-marron-100gr/",
        "/productos/bolsa-de-papel-12x08x19-blancas-100gr/",
        "/productos/bolsa-de-papel-22x10x30-blancas-80-gr/",
        "/productos/bolsa-de-papel-28-x-12-x-41-marron-80gr/",
        "/productos/bolsa-de-papel-22x10x30-marron100gr/",
    }
)


def test_cada_ruta_de_wordpress_queda_clasificada_una_sola_vez() -> None:
    origenes_301 = [r.origen for r in REDIRECCIONES_301]
    clasificadas = [*origenes_301, *RUTAS_410, *PAGINAS_PROPIAS, *PENDIENTES]
    assert len(clasificadas) == len(set(clasificadas)), "una ruta aparece en más de una lista"
    assert set(clasificadas) == RUTAS_WORDPRESS


def test_410_son_exactamente_las_pedidas() -> None:
    assert set(RUTAS_410) == {
        "/checkout/",
        "/mi-cuenta/",
        "/agradecimiento/",
        "/gracias/",
        "/terminos-y-condiciones/",
    }


def test_los_prefijos_410_son_familias_de_wordpress_bien_formadas() -> None:
    assert PREFIJOS_410 == ("/wp-content/plugins/", "/wp-content/themes/", "/wp-json/")
    for prefijo in PREFIJOS_410:
        assert prefijo.startswith("/") and prefijo.endswith("/"), prefijo
        assert not (FRONTEND / prefijo.strip("/")).exists(), prefijo


def test_el_sitio_nuevo_no_tiene_php_y_esa_extension_es_410() -> None:
    assert EXTENSIONES_410 == (".php",)
    assert not list(FRONTEND.rglob("*.php")), "hay un .php en el frontend"


def test_no_quedan_paginas_propias_ni_pendientes() -> None:
    assert PAGINAS_PROPIAS == ()
    assert PENDIENTES == ()


def test_paginas_que_el_front_ya_no_tiene_redirigen_a_la_portada() -> None:
    destinos = {r.origen: r.destino for r in REDIRECCIONES_301}
    assert destinos["/contacto/"] == "/#contacto"
    assert destinos["/quienes-somos/"] == "/"
    assert destinos["/site/quienes-somos/"] == "/"


def test_la_pagina_vieja_de_confeccion_lleva_al_catalogo() -> None:
    destinos = {r.origen: r.destino for r in REDIRECCIONES_301}
    assert destinos["/productos/servicio-de-confeccion-de-bolsas-de-papel/"] == "/#catalogo"


@pytest.mark.parametrize("redireccion", REDIRECCIONES_301, ids=lambda r: r.origen)
def test_301_apunta_a_un_destino_que_existe(redireccion: Redireccion) -> None:
    assert redireccion.codigo == 301
    destino = redireccion.destino
    ruta, _, ancla = destino.partition("#")
    if ruta in ("", "/"):
        assert (FRONTEND / "index.html").is_file()
    elif ruta.endswith("/"):
        assert (FRONTEND / ruta.strip("/") / "index.html").is_file(), destino
    else:
        assert (FRONTEND / ruta.lstrip("/")).is_file(), destino
    if ancla:
        assert f'id="{ancla}"' in INDEX, f"no existe la sección #{ancla}"


def test_los_destinos_con_ancla_son_secciones_reales() -> None:
    anclas = {r.destino.partition("#")[2] for r in REDIRECCIONES_301 if "#" in r.destino}
    assert anclas == {"cotizar", "catalogo", "contacto"}


def test_las_rutas_410_no_tienen_destino_ni_pagina_en_el_frontend() -> None:
    for ruta in RUTAS_410:
        assert not (FRONTEND / ruta.strip("/")).exists(), ruta
        assert not any(r.origen == ruta for r in REDIRECCIONES_301), ruta
