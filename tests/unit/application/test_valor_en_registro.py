# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/application/test_valor_en_registro.py
"""El valor estimado al crear la cotización (SPEC 09). El envío nunca falla por la estimación."""

import logging
from decimal import Decimal

import pytest
from src.adapters.cotizaciones.gateways.estrategia_formulario import EstrategiaFormularioGateway
from src.application.cotizaciones.use_cases.estimar_valor import EstimarValorConversionUseCase
from src.application.cotizaciones.use_cases.registrar_cotizacion import (
    Entrada,
    Politica,
    RegistrarCotizacionUseCase,
)
from src.domain.compartido.value_objects import Combinacion
from src.domain.cotizaciones.entities import CANAL_FORMULARIO

from tests.unit.application.fakes import (
    PreciosFalsos,
    RelojFijo,
    RepositorioEnMemoria,
    hash_ip_de_prueba,
)
from tests.unit.catalogo.vigente import CATALOGO, LOGOS, MANIJAS, MEDIDAS, PAPELES

DATOS: dict[str, str] = {
    "nombre": "Ana Ficticia",
    "empresa": "Empresa Ficticia SA",
    "email": "ana@ejemplo.test",
    "celular": "+54 11 5555-0000",
    "bolsas[0][cantidad]": "2000",
    "bolsas[0][medida]": MEDIDAS[1],
    "bolsas[0][manija]": "Sin manija",
    "bolsas[0][papel]": "Kraft blanco",
    "bolsas[0][logo]": "Con logo",
    "mensaje": "Entrega en Pilar",
    "novedades": "Sí",
}
COMBINACION = CATALOGO.combinacion(PAPELES[1], MANIJAS[1], MEDIDAS[1], LOGOS[1])
POLITICA = Politica(
    limite_por_hora=5,
    tiempo_minimo_ms=3000,
    ventana_idempotencia_seg=600,
    mail_habilitado=False,
    mail_confirmacion=False,
    destino="destino@ejemplo.test",
    respuestas="respuestas@ejemplo.test",
    consentimiento_version="v-prueba",
)


class PreciosRotos:
    origen = "roto"

    def precio_unitario(self, combinacion: Combinacion, cantidad: object) -> Decimal | None:
        raise RuntimeError("fallo con ana@ejemplo.test adentro")


def _caso(repo: RepositorioEnMemoria, precios: object | None) -> RegistrarCotizacionUseCase:
    estimador = (
        None
        if precios is None
        else EstimarValorConversionUseCase(
            {CANAL_FORMULARIO: EstrategiaFormularioGateway()},
            precios,  # type: ignore[arg-type]
        )
    )
    return RegistrarCotizacionUseCase(
        repo, None, RelojFijo(), hash_ip_de_prueba, POLITICA, estimador=estimador, catalogo=CATALOGO
    )


def _entrada() -> Entrada:
    return Entrada(datos=DATOS, ip="203.0.113.7", tiempo_relleno_ms=5000)


def test_guarda_el_valor_con_la_fuente_falsa() -> None:
    repo = RepositorioEnMemoria()
    precios = PreciosFalsos({COMBINACION: Decimal("100")})

    resultado = _caso(repo, precios).execute(_entrada())

    assert resultado.ok
    (guardado,) = repo.registros.values()
    assert guardado.valor_estimado == Decimal("200000")


def test_sin_estimador_la_cotizacion_se_guarda_sin_valor() -> None:
    repo = RepositorioEnMemoria()

    resultado = _caso(repo, None).execute(_entrada())

    assert resultado.ok
    (guardado,) = repo.registros.values()
    assert guardado.valor_estimado is None


def test_una_excepcion_en_la_fuente_igual_guarda_y_no_filtra_datos(
    caplog: pytest.LogCaptureFixture,
) -> None:
    repo = RepositorioEnMemoria()

    with caplog.at_level(logging.WARNING):
        resultado = _caso(repo, PreciosRotos()).execute(_entrada())

    assert resultado.ok
    (guardado,) = repo.registros.values()
    assert guardado.valor_estimado is None
    assert "RuntimeError" in caplog.text
    assert "ana@ejemplo.test" not in caplog.text


def test_la_repeticion_no_recalcula_el_valor_guardado() -> None:
    repo = RepositorioEnMemoria()
    primera = _caso(repo, PreciosFalsos({COMBINACION: Decimal("100")})).execute(_entrada())
    segunda = _caso(repo, PreciosFalsos({COMBINACION: Decimal("500")})).execute(_entrada())

    assert primera.id == segunda.id
    (guardado,) = repo.registros.values()
    assert guardado.valor_estimado == Decimal("200000")


def test_bolsa_incompleta_registra_causa_en_info_sin_warning_ni_datos_personales(
    caplog: pytest.LogCaptureFixture,
) -> None:
    repo = RepositorioEnMemoria()
    datos_incompletos = {
        **DATOS,
        "bolsas[0][cantidad]": "1000",
        "bolsas[0][papel]": "",
        "bolsas[0][medida]": "",
    }
    entrada = Entrada(datos=datos_incompletos, ip="203.0.113.7", tiempo_relleno_ms=5000)

    with caplog.at_level(logging.INFO):
        resultado = _caso(repo, PreciosFalsos({COMBINACION: Decimal("100")})).execute(entrada)

    assert resultado.ok
    (guardado,) = repo.registros.values()
    assert guardado.valor_estimado is None
    assert not any(r.levelno >= logging.WARNING and "estimar" in r.message for r in caplog.records)
    assert any(
        r.levelno == logging.INFO and "fuera de catálogo" in r.message for r in caplog.records
    )
    assert "ana@ejemplo.test" not in caplog.text
