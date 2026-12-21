# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/deploy/test_redirecciones_apache.py
"""Las reglas de Apache del ejemplo tienen que dar los códigos del mapa de dominio.

El ejemplo (`deploy/redirecciones-apache.conf.ejemplo`) es para un VirtualHost. En ese contexto
Apache compara cada `RewriteRule` contra la ruta completa, con la barra inicial (`/gracias/`). Con
patrones sin barra (`^gracias/?$`, lo correcto en un `.htaccess`) ninguna regla coincide y todo da
404, sin ningún error a la vista.

El intérprete de abajo imita lo justo de `mod_rewrite` para este archivo: la primera regla cuyo
patrón coincide gana (todas llevan `L`), `G` da 410 y `R=301` redirige. Está comprobado a mano
contra un Apache 2.4 real; este test evita que el archivo vuelva a salir sin la barra.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from src.domain.cotizaciones.value_objects import (
    EXTENSIONES_410,
    PREFIJOS_410,
    REDIRECCIONES_301,
    RUTAS_410,
    Redireccion,
)
from src.infrastructure.settings.config import RAIZ_REPO

EJEMPLO = RAIZ_REPO / "deploy" / "redirecciones-apache.conf.ejemplo"
FRONTEND = RAIZ_REPO / "public"

_REGLA = re.compile(
    r"^\s*RewriteRule\s+(?P<patron>\S+)\s+(?P<destino>\S+)\s+\[(?P<flags>[^\]]*)\]\s*$"
)


def _reglas() -> list[tuple[str, str, frozenset[str]]]:
    reglas: list[tuple[str, str, frozenset[str]]] = []
    for linea in EJEMPLO.read_text(encoding="utf-8").splitlines():
        coincide = _REGLA.match(linea)
        if coincide:
            flags = frozenset(coincide["flags"].split(","))
            reglas.append((coincide["patron"], coincide["destino"], flags))
    return reglas


def _resolver(ruta: str) -> tuple[int, str | None]:
    """(código, destino) que daría Apache para una ruta; (200, None) si ninguna regla la toca."""
    for patron, destino, flags in _reglas():
        if re.search(patron, ruta):
            if "G" in flags:
                return 410, None
            if "R=301" in flags:
                # Las reglas con consulta la ponen antes del ancla; sin ella, es el del mapa.
                return 301, destino.replace("?%{QUERY_STRING}", "")
    return 200, None


_CONDICION_CONSULTA = "RewriteCond %{QUERY_STRING} ."


def _reglas_con_condicion() -> list[tuple[bool, str, str, frozenset[str]]]:
    """(¿con condición de consulta justo antes?, patrón, destino, flags) de cada RewriteRule."""
    reglas: list[tuple[bool, str, str, frozenset[str]]] = []
    con_condicion = False
    for linea in EJEMPLO.read_text(encoding="utf-8").splitlines():
        if linea.strip() == _CONDICION_CONSULTA:
            con_condicion = True
            continue
        coincide = _REGLA.match(linea)
        if coincide:
            flags = frozenset(coincide["flags"].split(","))
            reglas.append((con_condicion, coincide["patron"], coincide["destino"], flags))
            con_condicion = False
    return reglas


def test_el_ejemplo_tiene_reglas() -> None:
    assert len(_reglas()) >= 20


def test_todos_los_patrones_llevan_la_barra_inicial() -> None:
    sin_barra = [patron for patron, _, _ in _reglas() if not patron.startswith("^/")]
    assert sin_barra == [], f"en un VirtualHost el patrón empieza con ^/ : {sin_barra}"


@pytest.mark.parametrize("ruta", RUTAS_410)
def test_las_rutas_410_del_dominio_dan_410(ruta: str) -> None:
    assert _resolver(ruta) == (410, None)


# Divergencias conocidas entre el mapa del dominio y el ejemplo de Apache. Son decisión del dueño
# (qué ve el público): el test no las resuelve ni las esconde. Es un xfail estricto, que avisa
# cuando la divergencia se cierre.
_DIVERGENCIAS: dict[str, str] = {
    "/productos/servicio-de-confeccion-de-bolsas-de-papel/": (
        "el dominio (23/10) manda a /#cotizar; "
        "el ejemplo y docs/referencia/redirecciones.md (26/10) a /#catalogo"
    ),
}


def _caso_301(redireccion: Redireccion) -> object:
    motivo = _DIVERGENCIAS.get(redireccion.origen)
    marcas = [pytest.mark.xfail(strict=True, reason=motivo)] if motivo else []
    return pytest.param(redireccion, id=redireccion.origen, marks=marcas)


@pytest.mark.parametrize("redireccion", [_caso_301(r) for r in REDIRECCIONES_301])
def test_las_redirecciones_301_del_dominio_dan_el_destino_del_dominio(
    redireccion: Redireccion,
) -> None:
    assert _resolver(redireccion.origen) == (301, redireccion.destino)


@pytest.mark.parametrize(
    "ruta", ["/prize123", "/wp-json/wp/v2/posts", "/wp-content/uploads/x.jpg", "/feed/"]
)
def test_el_spam_y_los_restos_de_wordpress_dan_410(ruta: str) -> None:
    assert _resolver(ruta) == (410, None)


@pytest.mark.parametrize("prefijo", PREFIJOS_410)
def test_los_prefijos_410_del_dominio_dan_410(prefijo: str) -> None:
    assert _resolver(prefijo) == (410, None)
    assert _resolver(f"{prefijo}una/ruta/cualquiera") == (410, None)


@pytest.mark.parametrize("extension", EXTENSIONES_410)
@pytest.mark.parametrize("base", ["/xmlrpc", "/wp-login", "/enviar", "/wp-admin/install", "/a/b/c"])
def test_las_extensiones_410_del_dominio_dan_410(extension: str, base: str) -> None:
    """Cualquier URL con la extensión (el sitio nuevo no tiene PHP) da 410, no el 503 del panel."""
    assert _resolver(f"{base}{extension}") == (410, None)


def test_cada_redireccion_con_ancla_tiene_su_gemela_que_conserva_la_consulta() -> None:
    """Apache pega la consulta después del ancla (/#x?gclid=1) y las campañas pierden el parámetro.

    Cada 301 con ancla tiene, antes que ella, una regla con la condición de consulta que la pone
    antes del ancla (/?gclid=1#x), con el mismo patrón y el mismo destino.
    """
    reglas = _reglas_con_condicion()
    con_ancla = [(i, p, d) for i, (cond, p, d, _) in enumerate(reglas) if not cond and "#" in d]
    assert len(con_ancla) >= 8
    gemelas = {p: (i, d, f) for i, (cond, p, d, f) in enumerate(reglas) if cond}
    assert set(gemelas) == {p for _, p, _ in con_ancla}, "hay gemelas de más o de menos"
    for indice, patron, destino in con_ancla:
        posicion, destino_gemela, flags = gemelas[patron]
        assert destino_gemela == destino.replace("/#", "/?%{QUERY_STRING}#", 1), patron
        assert {"R=301", "NE", "QSD", "L"} <= flags, patron
        assert posicion < indice, (
            f"la gemela de {patron} tiene que ir antes que la regla sin consulta"
        )


def test_el_icono_pwa_512_legacy_redirige_al_icono_del_front() -> None:
    """Regla de producción que el ejemplo no tenía: el manifiesto viejo pide el PNG de 512 px."""
    assert _resolver("/web-app-manifest-512x512.png") == (301, "/icon-512.png")
    assert _resolver("/icon-512.png") == (200, None)
    assert _resolver("/web-app-manifest-192x192.png") == (200, None)


def test_un_nombre_que_solo_contiene_php_no_se_confunde_con_la_extension() -> None:
    assert _resolver("/php/")[0] == 200
    assert _resolver("/phpinfo")[0] == 200


def _rutas_del_frontend() -> list[str]:
    archivos = [p for p in FRONTEND.rglob("*") if p.is_file()]
    return ["/" + p.relative_to(FRONTEND).as_posix() for p in archivos] + ["/"]


@pytest.mark.parametrize("ruta", _rutas_del_frontend())
def test_ninguna_regla_captura_un_archivo_real_del_front(ruta: str) -> None:
    assert _resolver(ruta) == (200, None), f"la regla tapa un archivo que existe: {ruta}"


def test_el_helper_ve_el_archivo_del_repo() -> None:
    assert isinstance(EJEMPLO, Path) and EJEMPLO.is_file()
