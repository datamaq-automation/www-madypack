# SPDX-License-Identifier: AGPL-3.0-or-later
"""Envío de los mails de una cotización: el aviso a MadyPack y la confirmación al cliente.

Lo usa RegistrarCotizacionUseCase en el despachador (fuera de la respuesta, #179) y no conoce HTTP.
Un mail que falla deja la fila "pendiente" y se reenvía con reenviar-pendientes.
"""

from __future__ import annotations

import logging
import time
from dataclasses import replace
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Literal

from application.cotizaciones.mappers.mensajes import (
    RenderizadorPlantilla,
    mensaje_al_cliente,
    mensaje_madypack,
)
from domain.catalogo.ports import RelojGateway
from domain.cotizaciones.entities import Mensaje, Registro
from domain.cotizaciones.exceptions import ErrorDeEnvio
from domain.cotizaciones.ports import CorreoGateway
from domain.cotizaciones.repositories import CotizacionesRepository

if TYPE_CHECKING:
    from application.cotizaciones.use_cases.registrar_cotizacion import Politica

log = logging.getLogger("cotizaciones")

# Un reclamo de envío vence si el proceso que lo tomó cae: después otro puede tomarlo.
LEASE_ENVIO = timedelta(minutes=5)
# El aviso a MadyPack (lo que ve ventas) se intenta dos veces, en el mismo hilo, antes de dejarlo
# pendiente. La espera se lee al construir el objeto, así las pruebas la pueden anular.
INTENTOS_MAIL = 2
ESPERA_REINTENTO_SEG = 2.0


# Tope de confirmaciones al visitante por dirección de correo y por día. Las cotizaciones de más
# igual se guardan y MadyPack recibe su mail; solo se omite el mail de confirmación.
LIMITE_CONFIRMACIONES_POR_DIA = 3
VENTANA_CONFIRMACIONES = timedelta(hours=24)


def confirmacion_permitida(repo: CotizacionesRepository, email: str, ahora: datetime) -> bool:
    """True si esa dirección todavía no alcanzó el tope de confirmaciones de las últimas 24 h.
    Cuenta cotizaciones (incluida la actual), no mails enviados: así el tope también frena a quien
    manda muchas cotizaciones con la misma dirección."""
    recientes = repo.contar_cotizaciones_de(email, ahora - VENTANA_CONFIRMACIONES)
    return recientes <= LIMITE_CONFIRMACIONES_POR_DIA


class EnviadorDeMailsUseCase:
    def __init__(
        self,
        repositorio: CotizacionesRepository,
        correo: CorreoGateway | None,
        reloj: RelojGateway,
        politica: Politica,
        *,
        renderizar_plantilla: RenderizadorPlantilla | None = None,
    ) -> None:
        self._repo = repositorio
        self._correo = correo
        self._reloj = reloj
        self._politica = politica
        self._espera = ESPERA_REINTENTO_SEG
        self._renderizar = renderizar_plantilla

    def execute(self, registro: Registro) -> None:
        """Mail a MadyPack y, si salió, la confirmación al cliente. Corre en el despachador. Un
        error no esperado no llega a la respuesta: queda en el log y la fila sigue pendiente."""
        try:
            if registro.estado_mail != "enviado":
                # "en_curso": otro proceso ya lo está enviando; no se manda dos veces.
                if self._enviar_madypack(registro) != "enviado":
                    return
                registro = replace(registro, estado_mail="enviado")
            self._enviar_confirmacion(registro)
        except Exception as exc:
            log.error(
                "falló el envío en segundo plano id=%s tipo=%s",
                registro.id,
                type(exc).__name__,
            )

    def _enviar_madypack(
        self, registro: Registro
    ) -> Literal["enviado", "deshabilitado", "en_curso", "fallo"]:
        assert registro.id is not None
        if not self._politica.mail_habilitado or self._correo is None:
            log.warning("mail no enviado (MAIL_HABILITADO=false) id=%s", registro.id)
            return "deshabilitado"
        ahora = self._reloj.ahora()
        if not self._repo.reclamar(registro.id, "mail", ahora + LEASE_ENVIO, ahora):
            return "en_curso"
        t0 = time.perf_counter()
        try:
            self._enviar_con_reintento(
                self._correo,
                mensaje_madypack(registro, self._politica.destino, renderizar=self._renderizar),
            )
        except ErrorDeEnvio as exc:
            self._repo.terminar(registro.id, "mail", exito=False)
            log.error(
                "falló el envío del mail a MadyPack tras %s intentos, queda pendiente id=%s "
                "tipo=%s codigo=%s detalle=%s",
                INTENTOS_MAIL,
                registro.id,
                exc.tipo,
                exc.codigo,
                exc.detalle or "-",
            )
            return "fallo"
        self._repo.terminar(registro.id, "mail", exito=True)
        log.info(
            "mail a MadyPack enviado id=%s ms=%.1f",
            registro.id,
            (time.perf_counter() - t0) * 1000,
        )
        return "enviado"

    def _enviar_con_reintento(self, correo: CorreoGateway, mensaje: Mensaje) -> None:
        """Hasta INTENTOS_MAIL envíos con espera entre ellos; si todos fallan, sube el error."""
        for intento in range(1, INTENTOS_MAIL + 1):
            try:
                correo.enviar(mensaje)
                return
            except ErrorDeEnvio:
                if intento == INTENTOS_MAIL:
                    raise
                time.sleep(self._espera)

    def _enviar_confirmacion(self, registro: Registro) -> None:
        assert registro.id is not None
        if registro.estado_confirmacion in ("enviada", "no_aplica"):
            return
        # Con MAIL_CONFIRMACION=false no se envía nada, tampoco en una repetición cuya fila ya
        # estaba en "pendiente" (creada antes del cambio de la variable).
        if not self._politica.confirma_al_cliente(registro.canal_entrada == "correo"):
            return
        if not self._politica.mail_habilitado or self._correo is None:
            return
        ahora = self._reloj.ahora()
        if not confirmacion_permitida(self._repo, registro.cotizacion.email, ahora):
            log.warning("tope de confirmaciones por dirección alcanzado id=%s", registro.id)
            return
        if not self._repo.reclamar(registro.id, "confirmacion", ahora + LEASE_ENVIO, ahora):
            return
        t0 = time.perf_counter()
        try:
            self._correo.enviar(
                mensaje_al_cliente(registro, self._politica.respuestas, renderizar=self._renderizar)
            )
        except ErrorDeEnvio as exc:
            self._repo.terminar(registro.id, "confirmacion", exito=False)
            log.error(
                "falló la confirmación al cliente id=%s tipo=%s codigo=%s detalle=%s",
                registro.id,
                exc.tipo,
                exc.codigo,
                exc.detalle or "-",
            )
            return
        self._repo.terminar(registro.id, "confirmacion", exito=True)
        log.info(
            "confirmación al cliente enviada id=%s ms=%.1f",
            registro.id,
            (time.perf_counter() - t0) * 1000,
        )
