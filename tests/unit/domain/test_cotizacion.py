# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/domain/test_cotizacion.py
from __future__ import annotations

import pytest
from src.domain.cotizaciones.exceptions import ErroresDeValidacion
from src.domain.cotizaciones.services import validar_cotizacion
from src.domain.cotizaciones.value_objects import LineaBolsa

from tests.unit.catalogo.vigente import CATALOGO, MEDIDAS

# Cómo se lee la cantidad. La prueba del navegador usa los mismos casos
# (tests/frontend/test_cantidades_compartidas_js.py).
CANTIDADES_VALIDAS: dict[str, int] = {
    "1500": 1500,
    "1.500": 1500,
    " 12.000 ": 12000,
    "1.250.000": 1250000,
    "001500": 1500,
    "10.000.000": 10000000,
}
CANTIDADES_RECHAZADAS: list[str] = [
    "1.5",
    "1,5",
    "1,500",
    "1500,50",
    "1.50",
    "15.00",
    "1.5000",
    "1500.000",
    "0.500",
    "1.500,00",
    ".",
    "0",
    "-5",
    "mil",
    "1500 u",
    "1 500",
    "1e3",
    "\uff11\uff15\uff10\uff10",
    "1e+22",
    "1E22",
]
CANTIDADES_SOBRE_EL_TOPE: list[str] = ["10.000.001", "9999999999999999999999"]

BASE: dict[str, str] = {
    "nombre": "Ana Ficticia",
    "email": "ana@ejemplo.test",
    "bolsas[0][cantidad]": "2.000",
    "bolsas[0][medida]": MEDIDAS[0],
    "bolsas[0][manija]": "Con manija",
    "bolsas[0][papel]": "Kraft marrón",
    "bolsas[0][logo]": "Sin logo",
    "mensaje": "Entrega en Pilar",
    "novedades": "Sí",
}


def _con(**cambios: str) -> dict[str, str]:
    return {**BASE, **cambios}


def _linea(i: int, **cambios: str) -> dict[str, str]:
    return {f"bolsas[{i}][{campo}]": valor for campo, valor in cambios.items()}


def test_datos_validos_se_normalizan() -> None:
    cot = validar_cotizacion(BASE, CATALOGO)
    assert cot.bolsas == (LineaBolsa("Kraft marrón", "Con manija", MEDIDAS[0], "Sin logo", 2000),)
    assert cot.total == 2000
    assert cot.acepta_promociones is True
    assert cot.comentarios == "Entrega en Pilar"


def test_varias_bolsas_suman_el_total() -> None:
    cot = validar_cotizacion(
        {
            **BASE,
            **_linea(1, papel="Kraft blanco", manija="Sin manija", cantidad="1.500"),
            **_linea(9, medida=MEDIDAS[1], logo="Con logo", cantidad="50"),
        },
        CATALOGO,
    )
    assert [linea.cantidad for linea in cot.bolsas] == [2000, 1500, 50]
    assert cot.bolsas[1].papel == "Kraft blanco"
    assert cot.bolsas[2].medida == MEDIDAS[1]
    assert cot.total == 3550


def test_total_menor_a_mil_se_rechaza_con_minimo() -> None:
    """Regla de MadyPack sin excepciones (dueño, 13/11/2026): el mínimo es sobre el total."""
    for cantidad in ("1", "50", "999"):
        with pytest.raises(ErroresDeValidacion) as info:
            validar_cotizacion(_con(**_linea(0, cantidad=cantidad)), CATALOGO)
        assert info.value.campos == ["minimo"]


def test_total_de_exactamente_mil_se_acepta() -> None:
    assert validar_cotizacion(_con(**_linea(0, cantidad="1.000")), CATALOGO).total == 1000


def test_el_minimo_se_calcula_sobre_la_suma_de_las_lineas() -> None:
    """Dos líneas de 500 suman 1.000 y pasan; 500 + 499 no."""
    pasa = _con(**_linea(0, cantidad="500"), **_linea(1, cantidad="500"))
    assert validar_cotizacion(pasa, CATALOGO).total == 1000
    with pytest.raises(ErroresDeValidacion) as info:
        validar_cotizacion(_con(**_linea(0, cantidad="500"), **_linea(1, cantidad="499")), CATALOGO)
    assert info.value.campos == ["minimo"]


def test_el_minimo_no_tapa_otros_errores() -> None:
    with pytest.raises(ErroresDeValidacion) as info:
        validar_cotizacion(_con(email="sin-arroba", **_linea(0, cantidad="50")), CATALOGO)
    assert info.value.campos == ["email", "minimo"]


def test_opciones_sin_elegir_son_validas() -> None:
    datos = {"nombre": "Ana", "email": "ana@ejemplo.test", **_linea(0, cantidad="1000")}
    cot = validar_cotizacion(datos, CATALOGO)
    assert cot.bolsas == (LineaBolsa("", "", "", "", 1000),)
    assert cot.acepta_promociones is False


@pytest.mark.parametrize("cantidad", ["", "abc", "0"])
def test_cantidad_obligatoria_en_una_linea_con_opciones(cantidad: str) -> None:
    with pytest.raises(ErroresDeValidacion) as info:
        validar_cotizacion(_con(**_linea(0, cantidad=cantidad)), CATALOGO)
    assert info.value.campos == ["bolsas[0][cantidad]"]


@pytest.mark.parametrize(("escrita", "unidades"), CANTIDADES_VALIDAS.items())
def test_la_cantidad_admite_punto_de_miles(escrita: str, unidades: int) -> None:
    cot = validar_cotizacion(_con(**_linea(0, cantidad=escrita)), CATALOGO)
    assert cot.bolsas[0].cantidad == unidades


@pytest.mark.parametrize("escrita", CANTIDADES_RECHAZADAS + CANTIDADES_SOBRE_EL_TOPE)
def test_la_cantidad_ambigua_o_excesiva_se_rechaza(escrita: str) -> None:
    with pytest.raises(ErroresDeValidacion) as info:
        validar_cotizacion(_con(**_linea(0, cantidad=escrita)), CATALOGO)
    assert info.value.campos == ["bolsas[0][cantidad]"]


@pytest.mark.parametrize("escrita", ["1.5", "mil"])
def test_una_linea_con_solo_una_cantidad_ilegible_no_se_descarta(escrita: str) -> None:
    with pytest.raises(ErroresDeValidacion) as info:
        validar_cotizacion({**BASE, **_linea(1, cantidad=escrita)}, CATALOGO)
    assert info.value.campos == ["bolsas[1][cantidad]"]


def test_el_error_indica_la_linea() -> None:
    datos = {**BASE, **_linea(1, papel="Kraft blanco")}
    with pytest.raises(ErroresDeValidacion) as info:
        validar_cotizacion(datos, CATALOGO)
    assert info.value.campos == ["bolsas[1][cantidad]"]


def test_linea_totalmente_vacia_se_ignora() -> None:
    datos = {**BASE, **_linea(1, papel="", manija="", medida="", logo="", cantidad="")}
    assert len(validar_cotizacion(datos, CATALOGO).bolsas) == 1


def test_sin_ninguna_bolsa_falla_el_pedido() -> None:
    with pytest.raises(ErroresDeValidacion) as info:
        validar_cotizacion({"nombre": "Ana", "email": "ana@ejemplo.test"}, CATALOGO)
    assert info.value.campos == ["pedido"]


def test_linea_fuera_de_rango_no_cuenta() -> None:
    datos = {"nombre": "Ana", "email": "ana@ejemplo.test", **_linea(10, cantidad="2000")}
    with pytest.raises(ErroresDeValidacion) as info:
        validar_cotizacion(datos, CATALOGO)
    assert info.value.campos == ["pedido"]


@pytest.mark.parametrize(
    "cantidad", ["10000001", "99999999999", "9" * 5000], ids=["tope", "enorme", "miles-de-digitos"]
)
def test_cantidad_maxima_absurda_se_rechaza(cantidad: str) -> None:
    with pytest.raises(ErroresDeValidacion) as info:
        validar_cotizacion(_con(**_linea(0, cantidad=cantidad)), CATALOGO)
    assert info.value.campos == ["bolsas[0][cantidad]"]


def test_cantidad_con_caracteres_no_decimales_se_rechaza_sin_romper() -> None:
    with pytest.raises(ErroresDeValidacion) as info:
        validar_cotizacion(_con(**_linea(0, cantidad="1000²")), CATALOGO)
    assert info.value.campos == ["bolsas[0][cantidad]"]


@pytest.mark.parametrize(
    ("campo", "valor"),
    [
        ("papel", "Kraft"),
        ("papel", "Blanco"),
        ("papel", "Mixto"),
        ("manija", "Mixto"),
        ("logo", "Mixto"),
    ],
)
def test_valores_anteriores_ya_no_existen(campo: str, valor: str) -> None:
    with pytest.raises(ErroresDeValidacion) as info:
        validar_cotizacion(_con(**_linea(0, **{campo: valor})), CATALOGO)
    assert info.value.campos == [f"bolsas[0][{campo}]"]


def test_nombre_obligatorio() -> None:
    with pytest.raises(ErroresDeValidacion) as info:
        validar_cotizacion(_con(nombre="   "), CATALOGO)
    assert info.value.campos == ["nombre"]


@pytest.mark.parametrize(
    "email",
    [
        "ana@ejemplo.test",
        "ana.perez+bolsas@compras.ejemplo.com.ar",
        "o'hara_1-2@ejemplo-uno.test",
        "123@9ejemplo.test",
    ],
)
def test_email_valido(email: str) -> None:
    assert validar_cotizacion(_con(email=f" {email} "), CATALOGO).email == email


@pytest.mark.parametrize(
    "email",
    [
        "",
        "sin-arroba",
        "a@b",
        "a b@c.d",
        "x" * 150 + "@ejemplo.test",
        "a@b@ejemplo.test",
        "ana@ejemplo..test",
        "ana@-ejemplo.test",
        "ana@ejemplo.test.",
        "ana@ejem_plo.test",
        "ana,luis@ejemplo.test",
        "añá@ejemplo.test",
        "<ana@ejemplo.test>",
    ],
)
def test_email_invalido(email: str) -> None:
    with pytest.raises(ErroresDeValidacion) as info:
        validar_cotizacion(_con(email=email), CATALOGO)
    assert info.value.campos == ["email"]


def test_celular_opcional_pero_si_viene_tiene_8_digitos() -> None:
    assert validar_cotizacion(_con(celular=""), CATALOGO).celular == ""
    assert (
        validar_cotizacion(_con(celular="+54 9 11 1234-5678"), CATALOGO).celular
        == "+54 9 11 1234-5678"
    )
    with pytest.raises(ErroresDeValidacion) as info:
        validar_cotizacion(_con(celular="123"), CATALOGO)
    assert info.value.campos == ["celular"]


def test_valor_fuera_de_catalogo_responde_error_de_campo() -> None:
    with pytest.raises(ErroresDeValidacion) as info:
        validar_cotizacion(_con(**_linea(0, medida="99 x 99 x 99 cm", manija="Dorada")), CATALOGO)
    assert info.value.campos == ["bolsas[0][manija]", "bolsas[0][medida]"]


def test_consentimiento_solo_si_viene_si() -> None:
    assert validar_cotizacion(_con(novedades=""), CATALOGO).acepta_promociones is False
    assert validar_cotizacion(_con(novedades="No"), CATALOGO).acepta_promociones is False


def test_linea_de_texto_no_admite_saltos_para_inyeccion() -> None:
    cot = validar_cotizacion(_con(nombre="Ana\r\nBcc: alguien@ejemplo.test"), CATALOGO)
    assert "\n" not in cot.nombre and "\r" not in cot.nombre


def test_comentarios_se_recortan_y_respetan_saltos() -> None:
    cot = validar_cotizacion(_con(mensaje="linea 1\r\n\r\n\r\n\r\nlinea 2"), CATALOGO)
    assert cot.comentarios == "linea 1\n\nlinea 2"
    assert len(validar_cotizacion(_con(mensaje="x" * 2000), CATALOGO).comentarios) == 1000


def test_todos_los_errores_se_reportan_juntos() -> None:
    with pytest.raises(ErroresDeValidacion) as info:
        validar_cotizacion({"bolsas[0][cantidad]": "0", "email": "mal"}, CATALOGO)
    assert info.value.campos == ["bolsas[0][cantidad]", "email", "nombre"]
