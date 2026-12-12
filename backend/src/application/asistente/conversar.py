# SPDX-License-Identifier: AGPL-3.0-or-later
"""Caso de uso del asistente (SPEC 20): recibe un mensaje y devuelve la respuesta.

Analiza el texto (normalización, léxico, gramática e intención), avanza la máquina de estados,
pide el precio al motor cuando el pedido está confirmado y guarda la conversación. Los mensajes
que no aportan nada se guardan enmascarados, sin vínculo con la conversación, para mejorar las
reglas.
"""

from __future__ import annotations

import secrets
from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Final

from application.asistente.puertos import CotizadorDePedido, Reloj, RepositorioConversaciones
from domain.asistente.dialogo import Conversacion, Paso, Respuesta, con_precio, responder
from domain.asistente.enmascarado import enmascarar
from domain.asistente.faq import IndiceFaq
from domain.asistente.gramatica import extraer
from domain.asistente.intencion import clasificar
from domain.asistente.lexico import Lexico
from domain.asistente.normalizacion import normalizar

MAXIMO_MENSAJES: Final = 30
# Estados en los que una pregunta frecuente se responde sin cambiar el estado.
_CON_FAQ: Final = frozenset({"saludo", "pedido", "confirmacion"})


@dataclass(frozen=True, slots=True)
class Turno:
    id: str
    respuesta: Respuesta
    estado: str


class Conversar:
    def __init__(
        self,
        repositorio: RepositorioConversaciones,
        cotizador: CotizadorDePedido,
        reloj: Reloj,
        *,
        lexico: Lexico | None = None,
        faq: IndiceFaq | None = None,
        nuevo_id: Callable[[], str] = lambda: secrets.token_urlsafe(16),
    ) -> None:
        self._repo = repositorio
        self._cotizador = cotizador
        self._reloj = reloj
        self._lexico = lexico or Lexico()
        self._faq = faq or IndiceFaq([])
        self._nuevo_id = nuevo_id

    def iniciar(self) -> Turno:
        id_ = self._nuevo_id()
        conversacion = Conversacion()
        self._repo.guardar(id_, conversacion, self._reloj.ahora())
        return Turno(id_, Respuesta("bienvenida"), conversacion.estado)

    def mensaje(self, id_: str, texto: str) -> Turno | None:
        """None si la conversación no existe (id desconocido o ya borrado por retención)."""
        conversacion = self._repo.obtener(id_)
        if conversacion is None:
            return None
        if conversacion.mensajes >= MAXIMO_MENSAJES:
            return Turno(id_, Respuesta("limite_mensajes"), conversacion.estado)
        paso = self._avanzar(conversacion, texto)
        siguiente = replace(paso.conversacion, mensajes=conversacion.mensajes + 1)
        self._repo.guardar(id_, siguiente, self._reloj.ahora())
        return Turno(id_, paso.respuesta, siguiente.estado)

    def _avanzar(self, conversacion: Conversacion, texto: str) -> Paso:
        analizado = normalizar(enmascarar(texto))
        slots = extraer(analizado, self._lexico)
        intencion = clasificar(analizado, slots)
        if slots.vacio() and intencion != "persona" and conversacion.estado in _CON_FAQ:
            coincidencia = self._faq.buscar(analizado)
            if coincidencia is not None:
                return Paso(conversacion, Respuesta(f"faq_{coincidencia.id}"))
        paso = responder(conversacion, analizado, slots, intencion)
        if paso.conversacion.fallos > conversacion.fallos:
            self._repo.registrar_no_entendido(enmascarar(analizado.original), self._reloj.ahora())
        if paso.conversacion.estado == "precio":
            paso = con_precio(paso.conversacion, self._cotizador.precio(paso.conversacion.slots))
        return paso
