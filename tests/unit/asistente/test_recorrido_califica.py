# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/asistente/test_recorrido_califica.py
"""Recorrido que califica el pedido, sin contacto ni precio (#598). Frases sintéticas."""

from __future__ import annotations

from decimal import Decimal

import pytest
from src.adapters.asistente.gateways.faq_yaml import cargar_faq
from src.application.asistente.use_cases.conversar import MAXIMO_MENSAJES, Conversar
from src.domain.asistente.entities import Conversacion
from src.domain.asistente.services.califica import ReglaCalifica
from src.domain.asistente.value_objects import Slots

from tests.unit.application.fakes import RelojFijo
from tests.unit.asistente.test_conversar import CotizadorFijo, RepoEnMemoria
from tests.unit.catalogo.vigente import CATALOGO

PEDIDO = "bolsas blancas 22x30 con manija sin logo"
REGLA = ReglaCalifica(1000)


class _Chat:
    def __init__(self, regla: ReglaCalifica | None = REGLA) -> None:
        self.repo, self.cotizador = RepoEnMemoria(), CotizadorFijo(Decimal("1"))
        self.caso = Conversar(
            self.repo,
            self.cotizador,
            RelojFijo(),
            catalogo=CATALOGO,
            faq=cargar_faq(),
            regla=regla,
        )
        self.id = self.caso.iniciar().id

    def decir(self, *mensajes: str) -> tuple[str, str]:
        for texto in mensajes:
            turno = self.caso.mensaje(self.id, texto)
        assert turno is not None
        self.respuesta = turno.respuesta
        return turno.respuesta.clave, turno.estado

    @property
    def conversacion(self) -> Conversacion:
        return self.repo.conversaciones[self.id]


@pytest.mark.parametrize("cantidad", ["1000", "1001", "cuatro mil"])
def test_desde_el_minimo_califica_sin_pedir_datos_ni_calcular_precio(cantidad: str) -> None:
    chat = _Chat()
    assert chat.decir(f"{cantidad} {PEDIDO}") == ("confirmar", "confirmacion")
    assert chat.decir("sí") == ("califica", "cierre")
    assert chat.respuesta.dato and "bolsas" in chat.respuesta.dato
    assert chat.cotizador.pedidos == []


def test_con_999_no_califica_y_puede_cambiar_la_cantidad() -> None:
    chat = _Chat()
    assert chat.decir(f"999 {PEDIDO}") == ("no_califica_minimo", "pedido")
    assert (chat.respuesta.dato, chat.conversacion.slots.cantidad) == ("1.000", None)
    assert chat.decir("1000") == ("confirmar", "confirmacion")


def test_bajar_la_cantidad_al_confirmar_quita_la_anterior() -> None:
    chat = _Chat()
    chat.decir(f"2000 {PEDIDO}")
    assert chat.decir("mejor quiero 500") == ("no_califica_minimo", "pedido")
    assert chat.conversacion.slots.cantidad is None


def test_una_medida_fuera_del_catalogo_no_califica_y_ofrece_las_que_hay() -> None:
    chat = _Chat()
    assert chat.decir("2000 bolsas 50x60") == ("no_califica_medida", "pedido")
    assert chat.respuesta.opciones == CATALOGO.medidas
    assert (chat.conversacion.slots.cantidad, chat.conversacion.slots.medida) == (2000, None)
    assert chat.decir("22x30") == ("preguntar_papel", "pedido")


def test_si_la_regla_acepta_cualquier_medida_sigue_el_recorrido() -> None:
    chat = _Chat(ReglaCalifica(1000, solo_catalogo=False))
    chat.decir("2000 bolsas blancas 50x60 con manija sin logo")
    assert chat.decir("sí") == ("califica", "cierre")
    # La medida escrita a mano no viaja en el enlace.
    assert chat.respuesta.dato and "50" not in chat.respuesta.dato.replace("2000", "")


def test_dos_medidas_del_catalogo_piden_elegir_una() -> None:
    chat = _Chat()
    assert chat.decir("2000 bolsas 22x30 y 30x41") == ("aclarar_varias_medidas", "pedido")
    assert chat.respuesta.opciones == CATALOGO.medidas
    assert (chat.conversacion.slots.cantidad, chat.conversacion.slots.medida) == (2000, None)
    assert chat.decir("22x30") == ("preguntar_papel", "pedido")


@pytest.mark.parametrize("solo_catalogo", [True, False])
def test_varias_medidas_fuera_del_catalogo_no_ofrecen_un_asesor(solo_catalogo: bool) -> None:
    chat = _Chat(ReglaCalifica(1000, solo_catalogo))
    clave, estado = chat.decir("2000 bolsas 22x30, 50x60 y 70x80")
    assert (clave, estado) == ("preguntar_papel", "pedido")


def test_el_minimo_sale_de_la_configuracion() -> None:
    chat = _Chat(ReglaCalifica(5000))
    assert chat.decir(f"4999 {PEDIDO}") == ("no_califica_minimo", "pedido")
    assert chat.respuesta.dato == "5.000"


@pytest.mark.parametrize(
    ("texto", "clave"),
    [("quiero hablar con un asesor", "sin_asesor"), ("asdf qwer", "sin_entender")],
)
def test_ni_pedir_una_persona_ni_no_entender_derivan(texto: str, clave: str) -> None:
    chat = _Chat()
    chat.decir("2000 bolsas 22x30")
    for _ in range(4):
        assert chat.decir(texto) == (clave, "pedido")
    assert chat.respuesta.pendiente is not None
    assert chat.respuesta.pendiente.clave == "preguntar_papel"


def test_a_quien_pide_una_persona_se_le_dice_el_minimo_vigente() -> None:
    chat = _Chat(ReglaCalifica(5000))
    assert chat.decir("quiero hablar con un asesor")[0] == "sin_asesor"
    assert chat.respuesta.dato == "5.000"


def test_los_datos_personales_no_se_repiten_ni_se_guardan() -> None:
    chat = _Chat()
    chat.decir("2000")
    antes = chat.conversacion.slots
    chat.decir("soy Ana Prueba, ana@ejemplo.test, 11 5555 0000")
    assert chat.conversacion.slots == antes == Slots(cantidad=2000)
    assert chat.repo.no_entendidos == []
    assert "Ana" not in repr(chat.respuesta) + repr(chat.conversacion)
    assert "ejemplo" not in repr(chat.respuesta) + repr(chat.conversacion)


def test_el_limite_de_mensajes_no_promete_un_asesor() -> None:
    chat = _Chat()
    for _ in range(MAXIMO_MENSAJES):
        chat.decir("hola")
    assert chat.decir("hola")[0] == "califica_limite"


@pytest.mark.parametrize(
    ("mensajes", "esperado"),
    [
        ((f"999 {PEDIDO}",), ("derivar_bajo_el_minimo", "derivada")),
        ((f"2000 {PEDIDO}", "sí"), ("estado_contacto", "contacto")),
        (("quiero hablar con un asesor",), ("derivar_pedido_del_cliente", "derivada")),
    ],
)
def test_apagado_no_cambia_nada(mensajes: tuple[str, ...], esperado: tuple[str, str]) -> None:
    assert _Chat(regla=None).decir(*mensajes) == esperado
