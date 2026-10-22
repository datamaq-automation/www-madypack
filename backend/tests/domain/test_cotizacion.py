from __future__ import annotations

import pytest

from cotizaciones.domain.catalogo import MEDIDAS
from cotizaciones.domain.cotizacion import ErroresDeValidacion, validar_cotizacion

BASE: dict[str, str] = {
    "nombre": "Ana Ficticia",
    "email": "ana@ejemplo.test",
    "cantidad": "2.000",
    "tamano": MEDIDAS[0],
    "manija": "Con manija",
    "papel": "Kraft",
    "logo": "Sin logo",
    "mensaje": "Entrega en Pilar",
    "novedades": "Sí",
}


def _con(**cambios: str) -> dict[str, str]:
    return {**BASE, **cambios}


def test_datos_validos_se_normalizan() -> None:
    cot = validar_cotizacion(BASE)
    assert cot.cantidad == 2000
    assert cot.acepta_promociones is True
    assert cot.comentarios == "Entrega en Pilar"


def test_cantidad_se_lee_con_separadores() -> None:
    assert validar_cotizacion(_con(cantidad="10.500")).cantidad == 10500


@pytest.mark.parametrize("cantidad", ["", "999", "abc", "0"])
def test_cantidad_obligatoria_y_minimo_mil(cantidad: str) -> None:
    with pytest.raises(ErroresDeValidacion) as info:
        validar_cotizacion(_con(cantidad=cantidad))
    assert info.value.campos == ["cantidad"]


def test_cantidad_maxima_absurda_se_rechaza() -> None:
    with pytest.raises(ErroresDeValidacion):
        validar_cotizacion(_con(cantidad="99999999999"))


def test_nombre_obligatorio() -> None:
    with pytest.raises(ErroresDeValidacion) as info:
        validar_cotizacion(_con(nombre="   "))
    assert info.value.campos == ["nombre"]


@pytest.mark.parametrize("email", ["", "sin-arroba", "a@b", "a b@c.d", "x" * 150 + "@ejemplo.test"])
def test_email_invalido(email: str) -> None:
    with pytest.raises(ErroresDeValidacion) as info:
        validar_cotizacion(_con(email=email))
    assert info.value.campos == ["email"]


def test_celular_opcional_pero_si_viene_tiene_8_digitos() -> None:
    assert validar_cotizacion(_con(celular="")).celular == ""
    assert validar_cotizacion(_con(celular="+54 9 11 1234-5678")).celular == "+54 9 11 1234-5678"
    with pytest.raises(ErroresDeValidacion) as info:
        validar_cotizacion(_con(celular="123"))
    assert info.value.campos == ["celular"]


def test_valor_fuera_de_catalogo_responde_error_de_campo() -> None:
    with pytest.raises(ErroresDeValidacion) as info:
        validar_cotizacion(_con(tamano="99 x 99 x 99 cm", manija="Dorada"))
    assert info.value.campos == ["manija", "tamano"]


def test_campos_opcionales_vacios_son_validos() -> None:
    datos = {"nombre": "Ana", "email": "ana@ejemplo.test", "cantidad": "1000"}
    cot = validar_cotizacion(datos)
    assert cot.tamano == "" and cot.manija == "" and cot.papel == "" and cot.logo == ""
    assert cot.acepta_promociones is False


def test_consentimiento_solo_si_viene_si() -> None:
    assert validar_cotizacion(_con(novedades="")).acepta_promociones is False
    assert validar_cotizacion(_con(novedades="No")).acepta_promociones is False


def test_linea_de_texto_no_admite_saltos_para_inyeccion() -> None:
    cot = validar_cotizacion(_con(nombre="Ana\r\nBcc: alguien@ejemplo.test"))
    assert "\n" not in cot.nombre and "\r" not in cot.nombre


def test_comentarios_se_recortan_y_respetan_saltos() -> None:
    cot = validar_cotizacion(_con(mensaje="linea 1\r\n\r\n\r\n\r\nlinea 2"))
    assert cot.comentarios == "linea 1\n\nlinea 2"
    assert len(validar_cotizacion(_con(mensaje="x" * 2000)).comentarios) == 1000


def test_todos_los_errores_se_reportan_juntos() -> None:
    with pytest.raises(ErroresDeValidacion) as info:
        validar_cotizacion({"cantidad": "5", "email": "mal"})
    assert info.value.campos == ["cantidad", "email", "nombre"]
