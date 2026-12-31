# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/api/test_asistente_agent_bot_decisiones.py
"""Lo que hace hoy el Agent Bot al derivar, callar y reabrir: respuestas, etiquetas, avisos, orden,
motivo registrado y estado guardado.

Cada prueba compara el diario completo de efectos: un efecto de más, de menos o en otro orden falla.
Fijan el comportamiento actual, también el discutible (los casos «hoy»), para poder mover las reglas
de lugar sin cambiarlo.
"""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

import pytest
from src.adapters.asistente.controllers.estados_bot import EstadosBotMemoriaController
from src.domain.asistente.value_objects import PoliticaWhatsApp, Respuesta
from src.infrastructure.fastapi.routers.asistente.agent_bot import procesar_evento

REMOTA = "77"
TEXTOS = {
    "pregunta": "¿Qué medida?",
    "estado_contacto": "Dejame tus datos.",
    "derivar_pedido_del_cliente": "Te paso con ventas.",
    "derivar_fuera_de_catalogo": "Eso no lo hacemos.",
    "derivar_sin_precio": "No tengo el precio.",
    "derivar_no_entiende": "No te entendí.",
    "precio": "Sale {dato}.",
}
MOTIVOS = frozenset(
    {"pedido_cliente", "fuera_de_catalogo", "sin_precio", "no_entiende", "precio_con_datos"}
)


class _Turno:
    sigue = False
    pasos: tuple[str, ...] = ()

    def __init__(self, clave: str, estado: str = "pedido", dato: str | None = None) -> None:
        self.id, self.respuesta, self.estado = "t", Respuesta(clave, dato=dato), estado


class _Mundo:
    """Motor, bandeja, Chatwoot y widget de mentira. Todos anotan en el mismo diario."""

    def __init__(self, *turnos: _Turno | None, sesion: str | None = "s1") -> None:
        self.pasos_guardados: list[str] = []
        self.diario: list[tuple[str, ...]] = []
        self.turnos, self.sesion, self.motores = list(turnos), sesion, 0
        self.etiquetas: frozenset[str] | None = frozenset()
        self.publica, self.estado_motor = True, "pedido"
        self.estados, self.motivos = EstadosBotMemoriaController(), list[tuple[bool, str]]()

    # Motor
    def iniciar(self) -> Any:
        self.motores += 1
        turno = _Turno("bienvenida", "saludo")
        turno.id = f"m{self.motores}"
        self.diario.append(("iniciar", turno.id))
        return turno

    def deshacer(self, turno: _Turno) -> None:
        self.diario.append(("deshacer", turno.id))

    def estado_actual(self, _sesion: str) -> str | None:
        return self.estado_motor

    def mensaje(self, sesion: str, texto: str) -> _Turno | None:
        self.diario.append(("motor", sesion, texto))
        return self.turnos.pop(0)

    # Bandeja (`estado` es el puerto de vínculos)
    @property
    def estado(self) -> Any:
        return self

    def sesion_de(self, _remota: str) -> str | None:
        return self.sesion

    def registrar_mensaje_operador(
        self, remota: str, texto: str, *, mensaje_id: str, pasos: str = ""
    ) -> None:
        self.pasos_guardados.append(pasos)
        self.diario.append(("registrar", remota, texto, mensaje_id))

    # Chatwoot
    def responder(self, remota: str, texto: str) -> str | None:
        self.diario.append(("responder", remota, texto))
        return "x1" if self.publica else None

    def etiquetar(self, remota: str, etiqueta: str) -> None:
        self.diario.append(("etiquetar", remota, etiqueta))

    def tiene_persona(self, _remota: str, _limite: float) -> bool | None:
        return False

    def leer_etiquetas(self, _remota: str) -> frozenset[str] | None:
        self.diario.append(("leer_etiquetas",))
        return self.etiquetas

    # Contadores
    def registrar(self, respondio: bool, motivo: str, _pasos: tuple[str, ...] = ()) -> None:
        self.motivos.append((respondio, motivo))

    # Widget
    def notificar(self, sesion: str, payload: dict[str, str]) -> None:
        self.diario.append(("notificar", sesion, payload["id"], payload["texto"]))

    def recibir(
        self, evento: dict[str, Any], motivos: frozenset[str] | None = MOTIVOS
    ) -> tuple[bool, str, list[tuple[str, ...]]]:
        """Procesa el evento. Devuelve si respondió, el motivo y los efectos de este evento."""
        doble: Any = self
        politica = None
        if motivos is not None:
            politica = PoliticaWhatsApp(
                motivos,
                lambda ref, motivo, resumen="": ":".join(
                    filter(None, ["wa", ref, motivo, resumen])
                ),
            )
        self.diario, self.motivos = [], []
        decision = procesar_evento(
            evento,
            doble,
            doble,
            doble,
            TEXTOS,
            doble,
            politica,
            self.estados,
            contadores=doble,
        )
        ((contado, motivo),) = self.motivos  # una sola decisión por evento
        assert (contado, motivo) == (decision.respondio, decision.motivo)
        return decision.respondio, motivo, self.diario

    def guardado(self) -> dict[str, Any] | None:
        estado = self.estados.obtener(REMOTA)
        return None if estado is None else asdict(estado)


def _visitante(texto: str = "hola", **cambios: Any) -> dict[str, Any]:
    return {
        "event": "message_created",
        "message_type": "incoming",
        "content": texto,
        "sender": {"id": 7},
        "conversation": {"id": int(REMOTA)},
        **cambios,
    }


def _persona(**cambios: Any) -> dict[str, Any]:
    return _visitante("te atiendo yo", message_type="outgoing", sender={"type": "user"}, **cambios)


def _publica(texto: str, sesion: str = "s1", etiqueta: str = "") -> list[tuple[str, ...]]:
    return [
        ("responder", REMOTA, texto),
        *([("etiquetar", REMOTA, etiqueta)] if etiqueta else []),
        ("registrar", REMOTA, texto, "x1"),
        ("notificar", sesion, "x1", texto),
    ]


def _estado(motor: str = "s1", **cambios: Any) -> dict[str, Any]:
    base = {"motor": motor, "wa_enviado": False, "motivo_wa": "desconocido"}
    return {**base, "cerrada": False, "silenciada": False, **cambios}


# --- Responder y derivar


def test_un_mensaje_comun_se_responde_y_guarda_la_sesion_de_la_bandeja() -> None:
    mundo = _Mundo(_Turno("pregunta"))
    assert mundo.recibir(_visitante("  hola \n")) == (
        True,
        "respondio",
        [("leer_etiquetas",), ("motor", "s1", "hola"), *_publica("¿Qué medida?")],
    )
    assert mundo.guardado() == _estado()


@pytest.mark.parametrize(
    ("clave", "dato", "motivo", "texto"),
    [
        ("derivar_pedido_del_cliente", None, "pedido_cliente", "Te paso con ventas."),
        ("derivar_fuera_de_catalogo", None, "fuera_de_catalogo", "Eso no lo hacemos."),
        ("derivar_sin_precio", None, "sin_precio", "No tengo el precio."),
        ("derivar_no_entiende", None, "no_entiende", "No te entendí."),
        ("precio", "$ 10", "precio_con_datos", "Sale $ 10."),
    ],
)
def test_cada_motivo_deriva_con_su_enlace_y_etiqueta(
    clave: str, dato: str | None, motivo: str, texto: str
) -> None:
    mundo = _Mundo(_Turno(clave, "derivada", dato))
    respondio, decision, diario = mundo.recibir(_visitante())
    assert (respondio, decision) == (True, "derivado")
    enlace = f"{texto}\nwa:{REMOTA}:{motivo}"
    assert diario[2:] == _publica(enlace, etiqueta="derivado_whatsapp")
    assert mundo.guardado() == _estado(wa_enviado=True, motivo_wa=motivo, cerrada=True)


def test_un_motivo_fuera_de_la_lista_se_responde_sin_enlace_ni_etiqueta() -> None:
    mundo = _Mundo(_Turno("derivar_sin_precio", "derivada"))
    _, _, diario = mundo.recibir(_visitante(), frozenset({"pedido_cliente"}))
    assert diario[2:] == _publica("No tengo el precio.")
    assert mundo.guardado() == _estado(cerrada=True)


def test_un_motivo_sin_texto_manda_solo_el_enlace(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delitem(TEXTOS, "precio")
    mundo = _Mundo(_Turno("precio", "confirmacion"))
    _, _, diario = mundo.recibir(_visitante())
    assert diario[2:] == _publica(f"wa:{REMOTA}:precio_con_datos", etiqueta="derivado_whatsapp")
    assert mundo.guardado() == _estado(wa_enviado=True, motivo_wa="precio_con_datos")


# --- Reabrir


@pytest.mark.parametrize("final", ["derivada", "cierre"])
def test_tras_un_final_el_siguiente_mensaje_reabre_en_un_motor_nuevo(final: str) -> None:
    mundo = _Mundo(_Turno("pregunta", final), _Turno("pregunta"), _Turno("pregunta"))
    mundo.recibir(_visitante())
    assert mundo.guardado() == _estado(cerrada=True)
    # El aviso sigue yendo a la sesión del widget; lo nuevo es solo el motor.
    esperado = [("iniciar", "m1"), ("motor", "m1", "hola"), *_publica("¿Qué medida?")]
    assert mundo.recibir(_visitante()) == (True, "respondio", esperado)
    assert mundo.guardado() == _estado("m1")
    assert mundo.recibir(_visitante())[2][0] == ("motor", "m1", "hola")


def test_si_ya_derivo_no_pide_datos_y_repite_el_enlace_del_mismo_motivo() -> None:
    mundo = _Mundo(
        _Turno("derivar_sin_precio", "derivada"),
        _Turno("estado_contacto", "contacto"),
        _Turno("estado_contacto", "contacto"),
    )
    mundo.recibir(_visitante())
    for motor in ("m1", "m2"):  # queda cerrada otra vez: cada pedido de datos reabre
        assert mundo.recibir(_visitante()) == (
            True,
            "respondio",
            [
                ("iniciar", motor),
                ("motor", motor, "hola"),
                *_publica(f"wa:{REMOTA}:sin_precio"),
            ],
        )
        assert mundo.guardado() == _estado(
            motor, wa_enviado=True, motivo_wa="sin_precio", cerrada=True
        )


def test_si_no_derivo_antes_pide_los_datos() -> None:
    mundo = _Mundo(_Turno("estado_contacto", "contacto"))
    assert mundo.recibir(_visitante())[2][2:] == _publica("Dejame tus datos.")
    assert mundo.guardado() == _estado()


# --- Callar


def test_cuando_escribe_una_persona_el_bot_calla_y_etiqueta_una_sola_vez() -> None:
    mundo = _Mundo()
    etiqueta = [("etiquetar", REMOTA, "atiende_agente")]
    assert mundo.recibir(_persona()) == (False, "agente_humano", etiqueta)
    assert mundo.guardado() == _estado("", silenciada=True)
    assert mundo.recibir(_persona()) == (False, "agente_humano", [])
    assert mundo.recibir(_visitante()) == (False, "atiende_agente", [])


def test_callar_conserva_lo_que_ya_se_sabia_de_la_conversacion() -> None:
    mundo = _Mundo(_Turno("derivar_sin_precio", "derivada"))
    mundo.recibir(_visitante())
    mundo.recibir(_persona())
    assert mundo.guardado() == _estado(
        wa_enviado=True, motivo_wa="sin_precio", cerrada=True, silenciada=True
    )
    # Callada y cerrada a la vez: no reabre.
    assert mundo.recibir(_visitante()) == (False, "atiende_agente", [])


def test_una_persona_sin_conversacion_no_deja_nada() -> None:
    mundo = _Mundo()
    assert mundo.recibir(_persona(conversation=None)) == (False, "agente_humano", [])
    assert mundo.guardado() is None


# --- Tras un reinicio: el estado sale de las etiquetas de Chatwoot


def test_reinicio_sin_sesion_conocida_usa_un_motor_nuevo_y_avisa_a_ese() -> None:
    mundo = _Mundo(_Turno("pregunta"), sesion=None)
    esperado = [("leer_etiquetas",), ("iniciar", "m1"), ("motor", "m1", "hola")]
    assert mundo.recibir(_visitante())[2] == [*esperado, *_publica("¿Qué medida?", "m1")]
    assert mundo.guardado() == _estado("m1")


def test_reinicio_derivado_repite_el_enlace_con_motivo_desconocido() -> None:
    mundo = _Mundo(_Turno("estado_contacto", "contacto"))
    mundo.etiquetas = frozenset({"derivado_whatsapp", "otra"})
    assert mundo.recibir(_visitante())[2][2:] == _publica(f"wa:{REMOTA}:desconocido")
    assert mundo.guardado() == _estado(wa_enviado=True, cerrada=True)


def test_reinicio_con_una_persona_atendiendo_calla_y_no_vuelve_a_leer_etiquetas() -> None:
    mundo = _Mundo()
    mundo.etiquetas = frozenset({"atiende_agente"})
    assert mundo.recibir(_visitante()) == (False, "atiende_agente", [("leer_etiquetas",)])
    assert mundo.guardado() == _estado(silenciada=True)
    assert mundo.recibir(_visitante()) == (False, "atiende_agente", [])


def test_sin_poder_leer_etiquetas_no_contesta_ni_guarda() -> None:
    mundo = _Mundo()
    mundo.etiquetas = None
    esperado = (False, "error_chatwoot", [("leer_etiquetas",)])
    assert mundo.recibir(_visitante()) == esperado
    assert mundo.guardado() is None


# --- Fallas


def test_si_no_se_sabe_si_el_enlace_salio_vuelve_al_paso_anterior() -> None:
    mundo = _Mundo(_Turno("derivar_sin_precio", "derivada"))
    mundo.publica = False
    respondio, motivo, diario = mundo.recibir(_visitante())
    assert (respondio, motivo) == (False, "error_chatwoot")
    assert diario[2:] == [
        ("responder", REMOTA, f"No tengo el precio.\nwa:{REMOTA}:sin_precio"),
        ("deshacer", "t"),
    ]
    assert mundo.guardado() == _estado()


def test_una_clave_sin_texto_no_publica_nada() -> None:
    mundo = _Mundo(_Turno("clave_sin_texto", "derivada"))
    respondio, motivo, diario = mundo.recibir(_visitante())
    assert (respondio, motivo, diario[2:]) == (False, "sin_texto", [])
    assert mundo.guardado() == _estado(cerrada=True)


def test_si_el_motor_no_da_turno_al_reabrir_queda_abierta_en_el_motor_nuevo() -> None:
    mundo = _Mundo(_Turno("pregunta", "cierre"), None)
    mundo.recibir(_visitante())
    esperado = [("iniciar", "m1"), ("motor", "m1", "hola")]
    assert mundo.recibir(_visitante()) == (False, "sin_turno", esperado)
    assert mundo.guardado() == _estado("m1")


# --- Eventos que no se atienden


@pytest.mark.parametrize(
    ("cambios", "motivo"),
    [
        ({"event": "conversation_created"}, "ignorado_evento"),
        ({"message_type": "outgoing"}, "ignorado_outgoing"),
        ({"sender": {"type": "agent_bot"}}, "ignorado_remitente_equipo"),
        ({"sender": {"type": "user"}}, "ignorado_remitente_equipo"),
        ({"content": " \n "}, "sin_texto"),
        ({"content": None}, "sin_texto"),
        ({"conversation": None}, "sin_texto"),
    ],
)
def test_los_eventos_que_no_se_atienden_solo_cuentan_su_motivo(
    cambios: dict[str, Any], motivo: str
) -> None:
    mundo = _Mundo()
    assert mundo.recibir(_visitante(**cambios)) == (False, motivo, [])
    assert mundo.guardado() is None


# --- Sin política de WhatsApp


def test_sin_politica_responde_en_la_sesion_sin_enlace_ni_estado() -> None:
    mundo = _Mundo(_Turno("derivar_sin_precio", "derivada"))
    esperado = [("motor", "s1", "hola"), *_publica("No tengo el precio.")]
    assert mundo.recibir(_visitante(), None) == (True, "respondio", esperado)
    assert mundo.guardado() is None


@pytest.mark.parametrize(
    ("sesion", "estado_motor", "motivo", "diario"),
    [
        (None, "pedido", "sin_sesion", []),
        ("s1", None, "sin_estado", []),
        ("s1", "derivada", "derivada", []),
        ("s1", "cierre", "sin_turno", [("motor", "s1", "hola")]),
    ],
)
def test_sin_politica_cuando_no_responde(
    sesion: str | None, estado_motor: Any, motivo: str, diario: list[tuple[str, ...]]
) -> None:
    mundo = _Mundo(None, sesion=sesion)
    mundo.estado_motor = estado_motor
    assert mundo.recibir(_visitante(), None) == (False, motivo, diario)


def test_hoy_sin_politica_el_bot_etiqueta_pero_no_calla_cuando_atiende_una_persona() -> None:
    mundo = _Mundo(_Turno("pregunta"))
    etiqueta = [("etiquetar", REMOTA, "atiende_agente")]
    assert mundo.recibir(_persona(), None) == (False, "agente_humano", etiqueta)
    assert mundo.recibir(_visitante(), None)[0] is True
