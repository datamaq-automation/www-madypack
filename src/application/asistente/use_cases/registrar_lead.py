# SPDX-License-Identifier: AGPL-3.0-or-later
"""Caso de uso: registrar el lead capturado en MadyBot como cotización formal (Opción A)."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass

from application.asistente.gateways.cotizador import CotizadorDePedido
from application.asistente.gateways.reloj import Reloj
from application.asistente.use_cases.conversar import Turno
from domain.asistente.entities import Conversacion, con_precio, contacto_recibido, resumen
from domain.asistente.repositories import RepositorioConversaciones
from domain.asistente.value_objects import Slots

_CAMPOS_CONTACTO = (
    "nombre",
    "email",
    "celular",
    "empresa",
    "novedades",
    "utm_source",
    "utm_medium",
    "utm_campaign",
    "utm_term",
    "utm_content",
    "gclid",
)


@dataclass(frozen=True, slots=True)
class ResultadoCotizacionExterna:
    ok: bool
    codigo: int = 200
    id: int | None = None
    errores: tuple[str, ...] = ()


RegistradorCotizacion = Callable[[Mapping[str, str], str], ResultadoCotizacionExterna]


@dataclass(frozen=True, slots=True)
class ResultadoLead:
    estado_http: int
    turno: Turno | None = None
    errores: tuple[str, ...] = ()
    cotizacion_id: int | None = None
    resumen_pedido: str = ""


def _slots_completos(slots: Slots) -> bool:
    return None not in (
        slots.cantidad,
        slots.medida,
        slots.papel,
        slots.manija,
        slots.logo,
    )


def _armar_datos(contacto: Mapping[str, str], conv: Conversacion) -> dict[str, str]:
    datos = {k: str(contacto.get(k, "")).strip() for k in _CAMPOS_CONTACTO}
    if _slots_completos(conv.slots):
        datos["bolsas[0][papel]"] = str(conv.slots.papel)
        datos["bolsas[0][manija]"] = str(conv.slots.manija)
        datos["bolsas[0][medida]"] = str(conv.slots.medida)
        datos["bolsas[0][logo]"] = str(conv.slots.logo)
        datos["bolsas[0][cantidad]"] = str(conv.slots.cantidad)
    datos["mensaje"] = f"Pedido vía MadyBot: {resumen(conv.slots)}"
    return datos


class RegistrarLeadAsistente:
    """Registra el lead del chat en `cotizaciones` (con mails) y avanza el estado del bot."""

    def __init__(
        self,
        repositorio: RepositorioConversaciones,
        cotizador: CotizadorDePedido,
        reloj: Reloj,
        registrar_cotizacion: RegistradorCotizacion,
    ) -> None:
        self._repo = repositorio
        self._cotizador = cotizador
        self._reloj = reloj
        self._registrar = registrar_cotizacion

    def ejecutar(
        self,
        sesion_id: str,
        contacto: Mapping[str, str],
        ip: str,
    ) -> ResultadoLead:
        conv = self._repo.obtener(sesion_id)
        if conv is None:
            return ResultadoLead(estado_http=404)
        if conv.estado not in ("contacto", "derivada"):
            return ResultadoLead(estado_http=409)

        cotizacion_id: int | None = None
        if _slots_completos(conv.slots):
            res = self._registrar(_armar_datos(contacto, conv), ip)
            if not res.ok:
                return ResultadoLead(estado_http=res.codigo, errores=res.errores)
            cotizacion_id = res.id

        paso = contacto_recibido(conv)
        if paso.conversacion.estado == "precio":
            precio = self._cotizador.precio(paso.conversacion.slots)
            paso = con_precio(paso.conversacion, precio)
        self._repo.guardar(sesion_id, paso.conversacion, self._reloj.ahora())
        return ResultadoLead(
            estado_http=200,
            turno=Turno(sesion_id, paso.respuesta, paso.conversacion.estado),
            cotizacion_id=cotizacion_id,
            resumen_pedido=resumen(conv.slots),
        )
