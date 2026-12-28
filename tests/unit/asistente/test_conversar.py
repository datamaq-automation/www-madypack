# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/asistente/test_conversar.py
"""Caso de uso del asistente (SPEC 20, etapa 3) con dobles en memoria."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

import pytest
from src.application.asistente.use_cases.conversar import Conversar
from src.domain.asistente.entities import Conversacion
from src.domain.asistente.value_objects import Slots

from tests.unit.application.fakes import RelojFijo
from tests.unit.catalogo.vigente import CATALOGO

COMPLETO = "2000 bolsas blancas 22x30 con manija sin logo"


class RepoEnMemoria:
    def __init__(self) -> None:
        self.conversaciones: dict[str, Conversacion] = {}
        self.no_entendidos: list[str] = []

    def guardar(self, id: str, conversacion: Conversacion, momento: datetime) -> None:
        self.conversaciones[id] = conversacion

    def obtener(self, id: str) -> Conversacion | None:
        return self.conversaciones.get(id)

    def registrar_no_entendido(self, texto: str, momento: datetime) -> None:
        self.no_entendidos.append(texto)


class CotizadorFijo:
    def __init__(self, precio: Decimal | None) -> None:
        self.valor = precio
        self.pedidos: list[Slots] = []

    def precio(self, slots: Slots) -> Decimal | None:
        self.pedidos.append(slots)
        return self.valor


def _caso(
    precio: Decimal | None = Decimal("98765.40"),
) -> tuple[Conversar, RepoEnMemoria, CotizadorFijo]:
    repo, cotizador = RepoEnMemoria(), CotizadorFijo(precio)
    ids = iter(f"conv-{i}" for i in range(10))
    return (
        Conversar(repo, cotizador, RelojFijo(), nuevo_id=lambda: next(ids), catalogo=CATALOGO),
        repo,
        cotizador,
    )


def test_iniciar_crea_y_guarda_una_conversacion() -> None:
    caso, repo, _ = _caso()
    turno = caso.iniciar()
    assert (turno.id, turno.respuesta.clave, turno.estado) == ("conv-0", "bienvenida", "saludo")
    assert repo.conversaciones["conv-0"] == Conversacion()


def test_un_id_desconocido_da_none() -> None:
    caso, _, _ = _caso()
    assert caso.mensaje("no-existe", "hola") is None


def test_al_confirmar_pide_contacto_y_luego_calcula_precio() -> None:
    caso, repo, cotizador = _caso()
    id_ = caso.iniciar().id
    caso.mensaje(id_, COMPLETO)
    contacto = caso.mensaje(id_, "si")
    assert contacto is not None
    assert (contacto.estado, contacto.respuesta.clave) == ("contacto", "estado_contacto")
    assert cotizador.pedidos == []
    turno = caso.mensaje(id_, "Ana 11 5555-0000")
    assert turno is not None
    assert (turno.estado, turno.respuesta.clave, turno.respuesta.dato) == (
        "cierre",
        "precio",
        "98765.40",
    )
    assert cotizador.pedidos[0].medida == "22 x 10 x 30 cm"
    assert repo.conversaciones[id_].precio == Decimal("98765.40")


@pytest.mark.parametrize("precio", [Decimal("0"), Decimal("-1"), Decimal("NaN")])
def test_un_precio_no_utilizable_del_motor_deriva_y_no_se_muestra(precio: Decimal) -> None:
    # R11: el diálogo nunca muestra un precio nulo, negativo o no numérico.
    caso, repo, _ = _caso(precio=precio)
    id_ = caso.iniciar().id
    caso.mensaje(id_, COMPLETO)
    caso.mensaje(id_, "si")
    turno = caso.mensaje(id_, "Ana 11 5555-0000")
    assert turno is not None
    assert turno.respuesta.clave == "derivar_sin_precio"
    assert repo.conversaciones[id_].precio is None


def test_sin_precio_deriva() -> None:
    caso, _, _ = _caso(precio=None)
    id_ = caso.iniciar().id
    caso.mensaje(id_, COMPLETO)
    caso.mensaje(id_, "si")
    turno = caso.mensaje(id_, "Ana 11 5555-0000")
    assert turno is not None and turno.respuesta.clave == "derivar_sin_precio"


def test_los_mensajes_no_entendidos_se_guardan_enmascarados_y_sin_id() -> None:
    caso, repo, _ = _caso()
    id_ = caso.iniciar().id
    caso.mensaje(id_, "2000 bolsas")
    turno = caso.mensaje(id_, "mi numero es 11 5555 0000 o ana@ejemplo.test")
    assert turno is not None and turno.respuesta.clave == "preguntar_medida"
    assert repo.no_entendidos == ["mi numero es <telefono> o <correo>"]
    assert all(id_ not in t for t in repo.no_entendidos)


def test_un_mensaje_entendido_no_se_guarda_como_no_entendido() -> None:
    caso, repo, _ = _caso()
    id_ = caso.iniciar().id
    caso.mensaje(id_, "hola")
    caso.mensaje(id_, COMPLETO)
    assert repo.no_entendidos == []


def test_la_conversacion_guardada_no_tiene_texto_libre() -> None:
    caso, repo, _ = _caso()
    id_ = caso.iniciar().id
    caso.mensaje(id_, "soy Ana, quiero 2000 bolsas, mi correo es ana@ejemplo.test")
    guardada = repr(repo.conversaciones[id_])
    assert "Ana" not in guardada and "ejemplo.test" not in guardada
