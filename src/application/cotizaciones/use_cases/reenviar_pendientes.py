# SPDX-License-Identifier: AGPL-3.0-or-later
# src/application/cotizaciones/use_cases/reenviar_pendientes.py
"""Reenvío de mails pendientes o fallidos. Usa el mismo reclamo que el envío de la petición, así
que un reenvío y una petición (o dos reenvíos) no mandan el mismo mail dos veces.

Solo cuenta ids, nunca datos personales: ni en el resultado ni en el log."""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import datetime, timedelta

from src.application.cotizaciones.dtos.cotizacion import Resumen as Resumen
from src.application.cotizaciones.mappers.confirmacion import (
    confirmacion_permitida,
    errores_de_un_correo,
)
from src.application.cotizaciones.mappers.mensajes import (
    RenderizadorPlantilla,
    mensaje_al_cliente,
    mensaje_madypack,
)
from src.domain.compartido.ports import RelojGateway
from src.domain.cotizaciones.entities import Registro, TipoEnvio, correo_al_cliente
from src.domain.cotizaciones.exceptions import ErrorDeEnvio
from src.domain.cotizaciones.ports import CorreoGateway, CotizacionesRepository

log = logging.getLogger("cotizaciones.reenvio")

LEASE = timedelta(minutes=5)


class ReenviarPendientesUseCase:
    def __init__(
        self,
        repositorio: CotizacionesRepository,
        correo: CorreoGateway | None,
        reloj: RelojGateway,
        destino: str,
        respuestas: str,
        mail_confirmacion: bool,
        lote: int,
        pausa: float,
        pausar: Callable[[float], None],
        *,
        entrega_whatsapp: bool = False,
        renderizar_plantilla: RenderizadorPlantilla | None = None,
        enlace_respondida: Callable[[int, datetime], str] | None = None,
    ) -> None:
        self._repo = repositorio
        self._correo = correo
        self._reloj = reloj
        self._destino = destino
        self._respuestas = respuestas
        self._mail_confirmacion = mail_confirmacion
        self._lote = lote
        self._pausa = pausa
        self._enlace_respondida = enlace_respondida
        self._pausar = pausar
        # Correo con el WhatsApp a las consultas de «Escribinos» (ES_WHATSAPP=false, #477).
        self._entrega_whatsapp = entrega_whatsapp
        self._renderizar = renderizar_plantilla

    def execute(self, confirmar: bool) -> Resumen:
        if not confirmar:
            # Simulación: cuenta lo que haría y no toca nada.
            ids_mail = self._repo.listar_reenviables("mail", self._lote)
            ids_conf = self._confirmaciones_reenviables()
            return Resumen(False, len(ids_mail), len(ids_conf))
        if self._correo is None:
            raise ValueError("para enviar hace falta un correo configurado")

        # Primero los mails a MadyPack, y después las confirmaciones: un mail reenviado aquí
        # habilita su confirmación en la misma corrida.
        enviados = fallidos = omitidos = 0
        ids_mail = self._repo.listar_reenviables("mail", self._lote)
        pendientes_mail = len(ids_mail)
        primera = True
        for id_ in ids_mail:
            primera = self._pausar_si_corresponde(primera)
            resultado = self._enviar_uno(id_, "mail")
            enviados, fallidos, omitidos = _sumar(resultado, enviados, fallidos, omitidos)
        ids_conf = self._confirmaciones_reenviables()
        for id_ in ids_conf:
            primera = self._pausar_si_corresponde(primera)
            resultado = self._enviar_uno(id_, "confirmacion")
            enviados, fallidos, omitidos = _sumar(resultado, enviados, fallidos, omitidos)
        log.info(
            "reenvío terminado: enviados=%s fallidos=%s omitidos=%s", enviados, fallidos, omitidos
        )
        return Resumen(True, pendientes_mail, len(ids_conf), enviados, fallidos, omitidos)

    def _confirmaciones_reenviables(self) -> list[int]:
        if not (self._mail_confirmacion or self._entrega_whatsapp):
            return []
        return self._repo.listar_reenviables("confirmacion", self._lote)

    def _confirmacion_activa(self, registro: Registro) -> bool:
        """Correo al cliente según el canal: WhatsApp (Escribinos) o confirmación del formulario."""
        habilitados = {"whatsapp": self._entrega_whatsapp, "confirmacion": self._mail_confirmacion}
        return habilitados.get(correo_al_cliente(registro.canal_entrada), False)

    def _pausar_si_corresponde(self, primera: bool) -> bool:
        if not primera and self._pausa > 0:
            self._pausar(self._pausa)
        return False

    def _enviar_uno(self, id_: int, tipo: TipoEnvio) -> str:
        """Un error con una cotización, por ejemplo una fila ilegible, no frena a las demás."""
        try:
            return self._reclamar_y_enviar(id_, tipo)
        except Exception as exc:
            log.error("falló el reenvío tipo=%s id=%s tipo_error=%s", tipo, id_, type(exc).__name__)
            return "fallido"

    def _reclamar_y_enviar(self, id_: int, tipo: TipoEnvio) -> str:
        registro = self._repo.obtener(id_)
        if registro is None:
            return "omitido"
        ahora = self._reloj.ahora()
        if tipo == "confirmacion" and not confirmacion_permitida(
            self._repo, registro.cotizacion.email, ahora
        ):
            return "omitido"  # mismo tope que al registrar: no se reenvía lo que se omitió
        if tipo == "confirmacion" and not self._confirmacion_activa(registro):
            return "omitido"  # ese correo está apagado: no se reenvía
        if not self._repo.reclamar(id_, tipo, ahora + LEASE, ahora):
            return "omitido"
        try:
            with errores_de_un_correo():
                self._enviar_mensaje(registro, tipo)
        except ErrorDeEnvio as exc:
            self._repo.terminar(id_, tipo, exito=False)
            log.error(
                "falló el reenvío tipo=%s id=%s tipo_error=%s codigo=%s detalle=%s",
                tipo,
                id_,
                exc.tipo,
                exc.codigo,
                exc.detalle or "-",
            )
            return "fallido"
        self._repo.terminar(id_, tipo, exito=True)
        log.info("reenviado tipo=%s id=%s", tipo, id_)
        return "enviado"

    def _enviar_mensaje(self, registro: Registro, tipo: TipoEnvio) -> None:
        assert self._correo is not None
        enlace = ""
        if self._enlace_respondida is not None and registro.id is not None:
            enlace = self._enlace_respondida(registro.id, self._reloj.ahora())
        self._correo.enviar(
            mensaje_madypack(
                registro, self._destino, renderizar=self._renderizar, enlace_respondida=enlace
            )
            if tipo == "mail"
            else mensaje_al_cliente(registro, self._respuestas, renderizar=self._renderizar)
        )


def _sumar(resultado: str, enviados: int, fallidos: int, omitidos: int) -> tuple[int, int, int]:
    if resultado == "enviado":
        return enviados + 1, fallidos, omitidos
    if resultado == "fallido":
        return enviados, fallidos + 1, omitidos
    return enviados, fallidos, omitidos + 1
