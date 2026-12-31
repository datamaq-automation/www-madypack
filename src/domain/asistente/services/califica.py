# SPDX-License-Identifier: AGPL-3.0-or-later
# src/domain/asistente/services/califica.py
"""Recorrido que califica el pedido y pasa el WhatsApp de ventas, sin datos de contacto ni precio.

Nadie atiende el chat: a quien no califica no se le da el enlace ni se le promete una respuesta.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Final

from src.domain.asistente.entities import Conversacion, Paso, contestar, responder, resumen
from src.domain.asistente.value_objects import (
    _NO,
    _PREGUNTAS_FRECUENTES,
    _SI,
    FALLOS_PARA_DERIVAR,
    REQUERIDOS,
    Respuesta,
    Slots,
    TextoNormalizado,
)
from src.domain.compartido.value_objects import Catalogo

_SIN_AVANCE: Final = ("cierre", "derivada", "precio")
# Respuestas de una palabra a «¿con manija?» y «¿con logo?», con la cortesía que las acompaña.
_AFIRMA: Final = _SI | {"con"}
_NIEGA: Final = frozenset({"no", "sin"})
_CORTESIA: Final = frozenset({"por", "favor", "gracias"})
_HABLA_DE_MEDIDAS: Final = frozenset({"medida", "medidas", "tamano", "tamanos", "talle", "talles"})


_PASO_DE_LA_RESPUESTA: Final = {
    "califica": "califico",
    "no_califica_minimo": "no_califico_minimo",
    "no_califica_medida": "no_califico_medida",
}


def pasos_del_turno(antes: str, despues: str, clave: str) -> tuple[str, ...]:
    """Pasos del recorrido que cumplió este turno, para contarlos. Sin datos de la persona."""
    pasos = []
    if antes in ("saludo", "cierre") and despues not in ("saludo", "cierre"):
        pasos.append("empezo")
    if antes != "confirmacion" and despues == "confirmacion":
        pasos.append("termino")  # corregir un dato y volver a confirmar lo cuenta otra vez
    repetido = antes == despues == "cierre"  # el enlace otra vez no es otro que califica
    if clave in _PASO_DE_LA_RESPUESTA and not repetido:
        pasos.append(_PASO_DE_LA_RESPUESTA[clave])
    return tuple(pasos)


@dataclass(frozen=True, slots=True)
class ReglaCalifica:
    """Qué pedido califica. Los valores salen de la configuración."""

    minimo: int
    solo_catalogo: bool = True

    def califica(self, slots: Slots, catalogo: Catalogo) -> bool:
        suficiente = slots.cantidad is not None and slots.cantidad >= self.minimo
        return suficiente and (not self.solo_catalogo or slots.medida in catalogo.medidas)


def responder_calificando(
    conv: Conversacion,
    texto: TextoNormalizado,
    nuevos: Slots,
    intencion: str,
    catalogo: Catalogo,
    regla: ReglaCalifica,
) -> Paso:
    """Como `responder`, pero termina en «califica» y nunca deriva."""
    catalogo = replace(catalogo, cantidad_minima=regla.minimo)
    if conv.estado == "cierre" and not nuevos.vacio():  # trae datos: es otro pedido
        conv = replace(conv, estado="pedido", slots=Slots(), fallos=0)
    elif conv.estado == "cierre":
        # No se saluda ni se pide nada de nuevo (#517). Se repite el enlace: pudo no haber llegado.
        if regla.califica(conv.slots, catalogo):
            return _resultado(conv, catalogo, regla)
        return Paso(conv, contestar(conv, "ya_tenes_enlace", catalogo))
    return _en_curso(conv, texto, nuevos, intencion, catalogo, regla)


def _en_curso(
    conv: Conversacion,
    texto: TextoNormalizado,
    nuevos: Slots,
    intencion: str,
    catalogo: Catalogo,
    regla: ReglaCalifica,
) -> Paso:
    """Un mensaje que no es el de después del enlace."""
    if conv.estado in _SIN_AVANCE:
        return responder(conv, texto, nuevos, intencion, catalogo)
    if intencion == "persona":
        persona = contestar(conv, "sin_asesor", catalogo, _miles(regla.minimo))
        return Paso(conv, replace(persona, formulario=True))
    if conv.estado == "contacto":  # quedó pidiendo datos antes de activar este recorrido
        return _resultado(conv, catalogo, regla)
    if intencion in _PREGUNTAS_FRECUENTES and nuevos.vacio():
        return responder(conv, texto, nuevos, intencion, catalogo)
    if nuevos.vacio():
        return _sin_datos(conv, texto, intencion, catalogo, regla)
    return _con_datos(conv, texto, nuevos, intencion, catalogo, regla)


def _miles(numero: int) -> str:
    return f"{numero:,}".replace(",", ".")


def _sin_datos(
    conv: Conversacion,
    texto: TextoNormalizado,
    intencion: str,
    catalogo: Catalogo,
    regla: ReglaCalifica,
) -> Paso:
    palabras = set(texto.palabras)
    if conv.estado == "confirmacion" and palabras & _SI and not palabras & _NO:
        return _resultado(conv, catalogo, regla)
    pendiente = _falta(conv)
    contestado = _si_o_no(pendiente, palabras, catalogo)
    if contestado is not None:
        return responder(conv, texto, contestado, intencion, catalogo)
    medidas = _las_medidas(conv, pendiente, palabras, catalogo)
    if medidas is not None:
        return medidas
    if conv.estado == "saludo" or (conv.estado == "confirmacion" and palabras & _NO):
        return responder(conv, texto, Slots(), intencion, catalogo)
    return _no_entendido(conv, contestar(conv, "sin_entender", catalogo))


def _las_medidas(
    conv: Conversacion, pendiente: str | None, palabras: set[str], catalogo: Catalogo
) -> Paso | None:
    """La lista, si preguntan por ella o si no se entiende la respuesta a la medida."""
    preguntan = bool(palabras & _HABLA_DE_MEDIDAS)
    if conv.estado not in ("saludo", "pedido") or not (preguntan or pendiente == "medida"):
        return None
    lista = contestar(conv, "medidas_disponibles", catalogo, ", ".join(catalogo.medidas))
    return Paso(conv, lista) if preguntan else _no_entendido(conv, lista)


def _no_entendido(conv: Conversacion, respuesta: Respuesta) -> Paso:
    """A la segunda vez se ofrece el formulario. No se deriva a nadie."""
    conv = replace(conv, fallos=conv.fallos + 1)
    ofrecer = conv.fallos >= FALLOS_PARA_DERIVAR
    return Paso(conv, replace(respuesta, formulario=ofrecer))


def _falta(conv: Conversacion) -> str | None:
    """El dato que se está preguntando."""
    if conv.estado != "pedido":
        return None
    return next((c for c in REQUERIDOS if getattr(conv.slots, c) is None), None)


def _si_o_no(pendiente: str | None, palabras: set[str], catalogo: Catalogo) -> Slots | None:
    """«Sí» o «no» a la manija o al logo, solo si es la pregunta pendiente y no dice otra cosa."""
    dichas = palabras - _CORTESIA
    si = bool(dichas) and dichas <= _AFIRMA
    if not si and not (dichas and dichas <= _NIEGA):
        return None
    if pendiente == "manija":
        con, sin = catalogo.manijas
        return Slots(manija=con if si else sin)
    if pendiente == "logo":
        sin, con = catalogo.logos
        return Slots(logo=con if si else sin)
    return None


def _con_datos(
    conv: Conversacion,
    texto: TextoNormalizado,
    nuevos: Slots,
    intencion: str,
    catalogo: Catalogo,
    regla: ReglaCalifica,
) -> Paso:
    fuera = nuevos.medida_fuera_de_catalogo
    # Su aclaración ofrece un asesor: en este recorrido no se usa.
    conflictos = tuple(c for c in nuevos.conflictos if c != "medida_fuera_de_catalogo")
    nuevos = replace(nuevos, conflictos=conflictos)
    if fuera is not None and not regla.solo_catalogo:
        nuevos = replace(nuevos, medida=nuevos.medida or fuera, medida_fuera_de_catalogo=None)
    elif fuera is not None:
        nuevos = replace(nuevos, medida_fuera_de_catalogo=None)
        if nuevos.medida is None:
            medidas = ", ".join(catalogo.medidas)
            rechazo = Respuesta("no_califica_medida", catalogo.medidas, medidas, formulario=True)
            return _rechazar(conv, nuevos, "medida", rechazo)
    return _con_un_pedido(conv, texto, nuevos, intencion, catalogo, regla)


def _con_un_pedido(
    conv: Conversacion,
    texto: TextoNormalizado,
    nuevos: Slots,
    intencion: str,
    catalogo: Catalogo,
    regla: ReglaCalifica,
) -> Paso:
    """Con la medida ya revisada contra el catálogo: varias medidas o cantidad que no califica."""
    if "medida" in nuevos.conflictos:  # dos del catálogo: no se elige por la persona
        varias = Respuesta("aclarar_varias_medidas", catalogo.medidas)
        return _rechazar(conv, nuevos, "medida", varias)
    if "cantidad" in nuevos.conflictos:  # dos cantidades: ninguna vale hasta que la aclare
        nuevos = replace(nuevos, cantidad=None)
    elif nuevos.cantidad is not None and nuevos.cantidad < regla.minimo:
        rechazo = Respuesta("no_califica_minimo", dato=_miles(regla.minimo))
        return _rechazar(conv, nuevos, "cantidad", rechazo)
    return responder(conv, texto, nuevos, intencion, catalogo)


def _rechazar(conv: Conversacion, nuevos: Slots, campo: str, respuesta: Respuesta) -> Paso:
    """Guarda los demás datos y deja sin cargar el que no califica, para que pueda cambiarlo."""
    cambios = {
        nombre: getattr(nuevos, nombre)
        for nombre in ("cantidad", "medida", "papel", "manija", "logo", "colores")
        if getattr(nuevos, nombre) is not None
    }
    slots = replace(conv.slots, **{**cambios, campo: None})
    return Paso(replace(conv, estado="pedido", slots=slots, fallos=0), respuesta)


def _resultado(conv: Conversacion, catalogo: Catalogo, regla: ReglaCalifica) -> Paso:
    if not regla.califica(conv.slots, catalogo):  # pedido anterior a la regla vigente
        nuevo = replace(conv, estado="pedido", slots=Slots(), fallos=0)
        return Paso(nuevo, contestar(nuevo, "sin_entender", catalogo))
    cerrada = replace(conv, estado="cierre")
    # El resumen viaja en el enlace: solo valores del catálogo, nada de lo que escribió.
    medida = conv.slots.medida if conv.slots.medida in catalogo.medidas else None
    return Paso(cerrada, Respuesta("califica", dato=resumen(replace(conv.slots, medida=medida))))
