# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/presupuestador/precios/test_valores_de_lista.py
"""Puerto de valores vigentes de la lista v2 (#289): lectura, pendientes y respaldo. Ficticios."""

from datetime import date
from decimal import Decimal

import pytest
from src.adapters.precios.gateways.valores_con_respaldo import ConRespaldoGateway as ConRespaldo
from src.adapters.precios.gateways.valores_lista import ValoresMemoriaGateway, valores_desde_yaml
from src.application.precios.use_cases.valores_de_lista import (
    CLAVE_IMPRESION,
    CLAVE_MANIJAS,
    CLAVE_MARGEN,
    CLAVE_MARGEN_PISO,
    CLAVE_MARGEN_TECHO,
    MargenDeLista,
    ValorDeListaInvalido,
    bases_del_catalogo,
    clave_base,
    leer_valores_de_lista,
    version_de_valores,
)

from tests.unit.catalogo.vigente import CATALOGO

FECHA = date(2026, 12, 1)
TERNAS = list(bases_del_catalogo(CATALOGO))
PRIMERA = TERNAS[0]


def test_las_ternas_del_catalogo_no_se_repiten() -> None:
    assert len(TERNAS) == len(set(TERNAS)) == 24


def test_sin_valores_todo_queda_pendiente_y_nunca_en_cero() -> None:
    valores = leer_valores_de_lista(ValoresMemoriaGateway(), FECHA, CATALOGO)
    assert set(valores.base) == set(TERNAS)
    assert all(costo is None for costo in valores.base.values())
    assert valores.manijas is None and valores.impresion is None and valores.margen is None
    assert len(valores.claves_pendientes) == len(TERNAS) + 3


def test_lee_costos_y_margen_cargados() -> None:
    fuente = ValoresMemoriaGateway(
        {
            clave_base(*PRIMERA): "12.5",
            CLAVE_MANIJAS: "3",
            CLAVE_IMPRESION: "5",
            CLAVE_MARGEN: "0.2",
            CLAVE_MARGEN_PISO: "0.1",
            CLAVE_MARGEN_TECHO: "0.3",
        }
    )
    valores = leer_valores_de_lista(fuente, FECHA, CATALOGO)
    assert valores.base[PRIMERA] == Decimal("12.5")
    assert valores.manijas == Decimal("3") and valores.impresion == Decimal("5")
    assert valores.margen == MargenDeLista(Decimal("0.2"), Decimal("0.1"), Decimal("0.3"))
    assert clave_base(*PRIMERA) not in valores.claves_pendientes


def test_el_margen_queda_pendiente_si_falta_el_piso_o_el_techo() -> None:
    fuente = ValoresMemoriaGateway({CLAVE_MARGEN: "0.2", CLAVE_MARGEN_TECHO: "0.3"})
    assert leer_valores_de_lista(fuente, FECHA, CATALOGO).margen is None


@pytest.mark.parametrize("contenido", ["doce", "-1", "NaN", "Infinity"])
def test_un_valor_invalido_es_error_y_el_mensaje_no_muestra_el_valor(contenido: str) -> None:
    fuente = ValoresMemoriaGateway({CLAVE_MANIJAS: contenido})
    with pytest.raises(ValorDeListaInvalido, match=CLAVE_MANIJAS) as error:
        leer_valores_de_lista(fuente, FECHA, CATALOGO)
    assert contenido not in str(error.value)


def test_el_respaldo_completa_solo_lo_que_falta_en_la_principal() -> None:
    principal = ValoresMemoriaGateway({CLAVE_MANIJAS: "3"})
    respaldo = ValoresMemoriaGateway({CLAVE_MANIJAS: "99", CLAVE_IMPRESION: "5"})
    valores = leer_valores_de_lista(ConRespaldo(principal, respaldo), FECHA, CATALOGO)
    assert valores.manijas == Decimal("3")
    assert valores.impresion == Decimal("5")


def test_el_yaml_lee_su_seccion_e_ignora_los_pendientes() -> None:
    fuente = valores_desde_yaml(
        {"valores_lista": {CLAVE_MANIJAS: 3, CLAVE_IMPRESION: "PENDIENTE", CLAVE_MARGEN: ""}}
    )
    assert fuente.contenido(CLAVE_MANIJAS, FECHA) == "3"
    assert fuente.contenido(CLAVE_IMPRESION, FECHA) is None
    assert fuente.contenido(CLAVE_MARGEN, FECHA) is None


def test_el_yaml_sin_seccion_no_tiene_valores() -> None:
    assert valores_desde_yaml({}).contenido(CLAVE_MANIJAS, FECHA) is None


@pytest.mark.parametrize(
    "datos",
    [{"valores_lista": ["no", "es", "mapa"]}, {"valores_lista": {CLAVE_MANIJAS: True}}],
)
def test_el_yaml_mal_formado_es_error(datos: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        valores_desde_yaml(datos)


MARGEN_COMPLETO = {CLAVE_MARGEN: "0.2", CLAVE_MARGEN_PISO: "0.1", CLAVE_MARGEN_TECHO: "0.3"}
HUELLA_FIJA = "ca3f612b3c9684e0"


def _con_manijas(valor: str) -> ValoresMemoriaGateway:
    return ValoresMemoriaGateway(
        {CLAVE_MANIJAS: valor, clave_base(*PRIMERA): "10", **MARGEN_COMPLETO}
    )


def _version(fuente: ValoresMemoriaGateway, fecha: date = FECHA) -> str:
    return version_de_valores(leer_valores_de_lista(fuente, fecha, CATALOGO), fecha)


def test_sin_valores_la_version_es_pendiente() -> None:
    assert _version(ValoresMemoriaGateway()) == "pendiente"


def test_el_mismo_conjunto_da_la_misma_huella_y_no_muestra_valores() -> None:
    version = _version(_con_manijas("3.5"))
    assert version == _version(_con_manijas("3.50"))  # mismo número, otra escritura
    assert version.startswith(f"valores;vigencia={FECHA.isoformat()};huella=")
    assert len(version.rsplit("=", 1)[1]) == 16 and "3.5" not in version


def test_un_valor_cambiado_da_otra_huella() -> None:
    assert _version(_con_manijas("3.5")) != _version(_con_manijas("3.6"))


def test_otra_vigencia_da_otra_huella() -> None:
    otra = date(2027, 1, 1)
    huella = _version(_con_manijas("3.5")).rsplit("=", 1)[1]
    assert huella != _version(_con_manijas("3.5"), otra).rsplit("=", 1)[1]


def test_la_huella_es_estable_entre_versiones_del_codigo() -> None:
    # Valor fijo: si cambia el formato canónico, cambia la huella y este test lo avisa.
    assert _version(_con_manijas("3.5")) == "valores;vigencia=2026-12-01;huella=" + HUELLA_FIJA
