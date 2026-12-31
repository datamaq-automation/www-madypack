# SPDX-License-Identifier: AGPL-3.0-or-later
# src/application/asistente/use_cases/conversar.py
"""Caso de uso del asistente (SPEC 20): recibe un mensaje y devuelve la respuesta.

Analiza el texto (normalización, léxico, gramática e intención), avanza la máquina de estados,
pide el precio al motor cuando el pedido está confirmado y guarda la conversación. Los mensajes
que no aportan nada se guardan enmascarados, sin vínculo con la conversación, para mejorar las
reglas.
"""

from __future__ import annotations

import secrets
from collections.abc import Callable, Mapping
from dataclasses import fields, replace
from typing import Final

from src.application.asistente.dtos.conversacion import Turno as Turno
from src.domain.asistente.entities import Conversacion, Paso, contestar
from src.domain.asistente.ports import ConversacionesRepository, CotizadorDePedidoGateway
from src.domain.asistente.services.califica import (
    ReglaCalifica,
    pasos_del_turno,
    responder_calificando,
)
from src.domain.asistente.services.cantidad import cantidad_clara, con_cantidad_dada
from src.domain.asistente.services.dcg import parsear_dcg
from src.domain.asistente.services.dialogo import (
    IndiceFaq,
    Lexico,
    clasificar,
    con_precio,
    enmascarar,
    extraer,
    normalizar,
    responder,
)
from src.domain.asistente.services.ir_grafos import combinar_ranking
from src.domain.asistente.services.ir_vectorial import MotorVectorial
from src.domain.asistente.services.ngrams import ClasificadorNGrams
from src.domain.asistente.services.segmentacion import segmentar_oraciones
from src.domain.asistente.value_objects import (
    _PREGUNTAS_FRECUENTES,
    REQUERIDOS,
    Respuesta,
    Slots,
    TextoNormalizado,
)
from src.domain.compartido.ports import RelojGateway
from src.domain.compartido.value_objects import Catalogo

MAXIMO_MENSAJES: Final = 30
# Estados en los que una pregunta frecuente se responde sin cambiar el estado.
_CON_FAQ: Final = frozenset({"saludo", "pedido", "confirmacion"})


class ConversarUseCase:
    def __init__(
        self,
        repositorio: ConversacionesRepository,
        cotizador: CotizadorDePedidoGateway,
        reloj: RelojGateway,
        *,
        catalogo: Catalogo,
        lexico: Lexico | None = None,
        faq: IndiceFaq | None = None,
        nuevo_id: Callable[[], str] = lambda: secrets.token_urlsafe(16),
        usar_segmentacion: bool = False,
        usar_dcg: bool = False,
        clasificador_ngrams: ClasificadorNGrams | None = None,
        umbral_ngrams: float = 0.0,
        motor_vectorial: MotorVectorial | None = None,
        autoridad_faq: Mapping[str, float] | None = None,
        regla: ReglaCalifica | None = None,
    ) -> None:
        self._repo = repositorio
        self._cotizador = cotizador
        self._reloj = reloj
        self._catalogo = catalogo
        self._lexico = lexico or Lexico(catalogo)
        self._faq = faq or IndiceFaq([])
        self._nuevo_id = nuevo_id
        self._usar_segmentacion = usar_segmentacion
        self._usar_dcg = usar_dcg
        self._clasificador_ngrams = clasificador_ngrams
        self._umbral_ngrams = umbral_ngrams
        self._motor_vectorial = motor_vectorial
        self._autoridad_faq = autoridad_faq
        self._regla = regla
        # Con el recorrido que califica, la conversación sigue después del enlace.
        self._con_faq = _CON_FAQ if regla is None else _CON_FAQ | {"cierre"}

    def iniciar(self) -> Turno:
        id_ = self._nuevo_id()
        conversacion = Conversacion()
        self._repo.guardar(id_, conversacion, self._reloj.ahora())
        return Turno(id_, Respuesta("bienvenida"), conversacion.estado)

    def estado_actual(self, id_: str) -> str | None:
        """Devuelve el estado actual de la conversación o None si no existe."""
        conv = self._repo.obtener(id_)
        return conv.estado if conv is not None else None

    def mensaje(self, id_: str, texto: str) -> Turno | None:
        """None si la conversación no existe (id desconocido o ya borrado por retención)."""
        conversacion = self._repo.obtener(id_)
        if conversacion is None:
            return None
        if conversacion.mensajes >= MAXIMO_MENSAJES:
            limite = "limite_mensajes" if self._regla is None else "califica_limite"
            return Turno(id_, Respuesta(limite), conversacion.estado)
        paso = self._avanzar(conversacion, texto)
        siguiente = replace(paso.conversacion, mensajes=conversacion.mensajes + 1)
        self._repo.guardar(id_, siguiente, self._reloj.ahora())
        sigue = self._regla is not None and siguiente.estado == "cierre"
        pasos: tuple[str, ...] = ()
        if self._regla is not None:
            pasos = pasos_del_turno(conversacion.estado, siguiente.estado, paso.respuesta.clave)
        return Turno(id_, paso.respuesta, siguiente.estado, sigue, pasos, conversacion)

    def deshacer(self, turno: Turno) -> None:
        """La respuesta no llegó: la conversación vuelve a como estaba antes del mensaje."""
        if turno.previa is not None:
            self._repo.guardar(turno.id, turno.previa, self._reloj.ahora())

    def execute(self, id_: str, texto: str) -> Turno | None:
        return self.mensaje(id_, texto)

    def _extraer_slots(self, enmascarado: str, analizado: TextoNormalizado) -> Slots:
        if not self._usar_segmentacion:
            slots = extraer(analizado, self._lexico)
            if self._usar_dcg:
                return _fusionar_slots(slots, parsear_dcg(enmascarado, self._lexico))
            return slots
        clausulas = segmentar_oraciones(enmascarado) or (enmascarado,)
        acumulado = Slots()
        for clausula in clausulas:
            norm = normalizar(clausula)
            parcial = extraer(norm, self._lexico)
            if self._usar_dcg:
                parcial = _fusionar_slots(parcial, parsear_dcg(clausula, self._lexico))
            acumulado = _fusionar_slots(acumulado, parcial)
        return acumulado

    def _clasificar_intencion(
        self, enmascarado: str, analizado: TextoNormalizado, slots: Slots
    ) -> str:
        intencion = clasificar(analizado, slots)
        if intencion == "otro" and slots.vacio() and self._clasificador_ngrams is not None:
            return self._clasificador_ngrams.predecir_con_umbral(
                enmascarado, umbral=self._umbral_ngrams
            )
        return intencion

    def _buscar_faq(self, enmascarado: str, analizado: TextoNormalizado) -> str | None:
        if self._motor_vectorial is not None:
            resultados = self._motor_vectorial.buscar(enmascarado, k=5, umbral=0.1)
            if resultados:
                if self._autoridad_faq:
                    puntajes = {r.id: r.similitud for r in resultados}
                    return combinar_ranking(puntajes, self._autoridad_faq)[0][0]
                return resultados[0].id
        coincidencia = self._faq.buscar(analizado)
        return coincidencia.id if coincidencia is not None else None

    def _responder(
        self, conversacion: Conversacion, texto: TextoNormalizado, slots: Slots, intencion: str
    ) -> Paso:
        if self._regla is None:
            return responder(conversacion, texto, slots, intencion, self._catalogo)
        return responder_calificando(
            conversacion, texto, slots, intencion, self._catalogo, self._regla
        )

    def _tema_con_numero_suelto(
        self,
        conversacion: Conversacion,
        enmascarado: str,
        analizado: TextoNormalizado,
        slots: Slots,
    ) -> str | None:
        """El tema que pregunta un mensaje cuyo número no es claramente una cantidad."""
        if slots.cantidad is None or conversacion.estado not in self._con_faq:
            return None
        if cantidad_clara(analizado, self._catalogo.cantidad_minima):
            return None
        intencion = clasificar(analizado, Slots())
        if intencion in _PREGUNTAS_FRECUENTES:
            return intencion
        return self._buscar_faq(enmascarado, analizado)

    def _solo_cantidad_dada(
        self, conversacion: Conversacion, analizado: TextoNormalizado, slots: Slots
    ) -> Slots:
        """El número de una dirección o un código postal no es la cantidad."""
        faltan = (c for c in REQUERIDOS if getattr(conversacion.slots, c) is None)
        preguntada = conversacion.estado == "pedido" and next(faltan, None) == "cantidad"
        return con_cantidad_dada(slots, analizado, self._lexico, preguntada)

    def _avanzar(self, conversacion: Conversacion, texto: str) -> Paso:
        enmascarado = enmascarar(texto)
        analizado = normalizar(enmascarado)
        slots = self._extraer_slots(enmascarado, analizado)
        tema = self._tema_con_numero_suelto(conversacion, enmascarado, analizado, slots)
        if tema is not None:
            sin_cantidad = tuple(c for c in slots.conflictos if c != "cantidad")
            slots = replace(slots, cantidad=None, conflictos=sin_cantidad)
        else:
            slots = self._solo_cantidad_dada(conversacion, analizado, slots)
        intencion = self._clasificar_intencion(enmascarado, analizado, slots)
        if slots.vacio() and intencion != "persona" and conversacion.estado in self._con_faq:
            faq_id = self._buscar_faq(enmascarado, analizado) or tema
            if faq_id is not None:
                respuesta = contestar(conversacion, f"faq_{faq_id}", self._catalogo)
                return Paso(conversacion, respuesta)
        paso = self._responder(conversacion, analizado, slots, intencion)
        # El recorrido que califica cuenta los fallos, pero no guarda lo que escribió.
        if self._regla is None and paso.conversacion.fallos > conversacion.fallos:
            self._repo.registrar_no_entendido(enmascarado, self._reloj.ahora())
        if paso.conversacion.estado == "precio":
            paso = con_precio(paso.conversacion, self._cotizador.precio(paso.conversacion.slots))
        return paso


def _fusionar_slots(base: Slots, extra: Slots | None) -> Slots:
    if extra is None:
        return base
    cambios = {
        f.name: getattr(extra, f.name)
        for f in fields(Slots)
        if f.name != "conflictos"
        and getattr(base, f.name) is None
        and getattr(extra, f.name) is not None
    }
    if not base.conflictos and extra.conflictos:
        cambios["conflictos"] = extra.conflictos
    return replace(base, **cambios) if cambios else base


Conversar = ConversarUseCase
