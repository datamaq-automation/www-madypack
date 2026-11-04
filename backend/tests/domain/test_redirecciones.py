from __future__ import annotations

import pytest

from cotizaciones.domain.redirecciones import (
    PAGINAS_PROPIAS,
    PENDIENTES,
    REDIRECCIONES_301,
    RUTAS_410,
    Redireccion,
)
from cotizaciones.infrastructure.config import RAIZ_REPO

FRONTEND = RAIZ_REPO / "frontend"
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
    assert set(RUTAS_410) == {"/checkout/", "/mi-cuenta/", "/agradecimiento/", "/gracias/"}


def test_paginas_propias_no_estan_pendientes_ni_redirigen() -> None:
    assert set(PAGINAS_PROPIAS) == {"/terminos-y-condiciones/", "/contacto/", "/quienes-somos/"}
    assert PENDIENTES == ()
    assert not any(r.origen in PAGINAS_PROPIAS for r in REDIRECCIONES_301)
    assert not any(ruta in PAGINAS_PROPIAS for ruta in RUTAS_410)


def test_las_paginas_propias_existen_en_el_frontend() -> None:
    for ruta in PAGINAS_PROPIAS:
        assert (FRONTEND / ruta.strip("/") / "index.html").is_file(), ruta


def test_site_quienes_somos_redirige_a_la_pagina_propia() -> None:
    destinos = {r.origen: r.destino for r in REDIRECCIONES_301}
    assert destinos["/site/quienes-somos/"] == "/quienes-somos/"
    assert "/quienes-somos/" not in destinos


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
    assert anclas == {"cotizar", "catalogo"}


def test_las_rutas_410_no_tienen_destino_ni_pagina_en_el_frontend() -> None:
    for ruta in RUTAS_410:
        assert not (FRONTEND / ruta.strip("/")).exists(), ruta
        assert not any(r.origen == ruta for r in REDIRECCIONES_301), ruta
