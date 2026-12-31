# SPDX-License-Identifier: AGPL-3.0-or-later
# src/adapters/asistente/gateways/agent_bot_http.py
"""Application API de Chatwoot para responder como Agent Bot (T6b)."""

from __future__ import annotations

import json
import logging
import socket
import urllib.error
import urllib.request
from typing import Any

from src.adapters.asistente.gateways.chatwoot_http import (
    CABECERAS_BASE,
    Transporte,
    _transporte_urllib,
)
from src.domain.asistente.entities import la_atiende_una_persona
from src.domain.asistente.exceptions import PublicacionRechazada

log = logging.getLogger("asistente.agent_bot")


def _no_llego(error: Exception) -> bool:
    """Un 4xx o no haber podido conectar. Vencer la espera, un 5xx o un corte dejan la duda."""
    if isinstance(error, urllib.error.HTTPError):
        return 400 <= error.code < 500
    if isinstance(error, urllib.error.URLError):
        return isinstance(error.reason, ConnectionRefusedError | socket.gaierror)
    return False


class AgentBotHttpGateway:
    """Publica mensajes de salida con el access token del bot (api_access_token).

    Chatwoot 4.20.1: el encabezado legado `api_access_token` lo lee AccessTokenAuthHelper
    (app/controllers/concerns/access_token_auth_helper.rb:18-20); el bot entra con
    `allowed_current_user_type?` (…:48-52) y solo a los endpoints de BOT_ACCESSIBLE_ENDPOINTS
    (…:2-5), que incluye `conversations/messages#create`.
    """

    def __init__(
        self,
        base_url: str,
        cuenta_id: str,
        token: str,
        *,
        transporte: Transporte = _transporte_urllib,
        timeout_seg: float = 5.0,
    ) -> None:
        self._base = base_url.rstrip("/")
        self._cuenta = cuenta_id
        self._token = token
        self._transporte = transporte
        self._timeout = timeout_seg

    def etiquetar(self, conversacion_remota_id: str, etiqueta: str) -> None:
        """POST .../conversations/{id}/labels (config/routes.rb:219, label_concern.rb:2-4).

        Chatwoot reemplaza la lista entera: se manda junto con las que ya tiene. Si no se pueden
        leer, no se manda nada: es mejor que falte una etiqueta a borrar las del equipo."""
        actuales = self.leer_etiquetas(conversacion_remota_id)
        if actuales is None:
            log.warning(
                "agent bot: conversación %s sin la etiqueta %s: no se pudieron leer las que tiene",
                conversacion_remota_id,
                etiqueta,
            )
            return
        if etiqueta in actuales:
            return
        url = (
            f"{self._base}/api/v1/accounts/{self._cuenta}"
            f"/conversations/{conversacion_remota_id}/labels"
        )
        cuerpo = json.dumps({"labels": sorted(actuales | {etiqueta})}).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=cuerpo,
            headers={
                **CABECERAS_BASE,
                "Content-Type": "application/json",
                "api_access_token": self._token,
            },
            method="POST",
        )
        try:
            estado_http, _ = self._transporte(req, self._timeout)
            log.info(
                "agent bot: chatwoot http=%s op=etiquetar conversacion=%s",
                estado_http,
                conversacion_remota_id,
            )
        except Exception:
            log.exception(
                "agent bot: no se pudo etiquetar la conversación %s", conversacion_remota_id
            )

    def leer_etiquetas(self, conversacion_remota_id: str) -> frozenset[str] | None:
        """GET .../conversations/{id}: el detalle trae `labels` (Chatwoot 4.20.1)."""
        try:
            datos = self._detalle(conversacion_remota_id, "leer_etiquetas")
            # Sin la lista no se sabe qué tiene: tomarla por vacía haría borrar las demás.
            if not isinstance(datos["labels"], list):
                raise TypeError("labels no es una lista")
            return frozenset(str(e) for e in datos["labels"])
        except Exception:
            log.exception(
                "agent bot: no se pudieron leer las etiquetas de la conversación %s",
                conversacion_remota_id,
            )
            return None

    def tiene_persona(self, conversacion_remota_id: str, limite_seg: float) -> bool | None:
        """El mismo detalle trae `status` y `meta.assignee_type` (Chatwoot 4.20.1)."""
        try:
            limite = min(self._timeout, limite_seg)
            datos = self._detalle(conversacion_remota_id, "leer_asignacion", limite)
            return la_atiende_una_persona(datos["status"], datos["meta"].get("assignee_type"))
        except Exception:
            log.exception(
                "agent bot: no se pudo leer la asignación de la conversación %s",
                conversacion_remota_id,
            )
            return None

    def _detalle(
        self, conversacion_remota_id: str, operacion: str, limite_seg: float | None = None
    ) -> dict[str, Any]:
        url = f"{self._base}/api/v1/accounts/{self._cuenta}/conversations/{conversacion_remota_id}"
        req = urllib.request.Request(
            url,
            headers={**CABECERAS_BASE, "api_access_token": self._token},
            method="GET",
        )
        estado_http, respuesta = self._transporte(req, limite_seg or self._timeout)
        log.info(
            "agent bot: chatwoot http=%s op=%s conversacion=%s",
            estado_http,
            operacion,
            conversacion_remota_id,
        )
        detalle: dict[str, Any] = json.loads(respuesta.decode("utf-8"))
        return detalle

    def responder(self, conversacion_remota_id: str, contenido: str) -> str | None:
        if not contenido:
            return None
        url = (
            f"{self._base}/api/v1/accounts/{self._cuenta}"
            f"/conversations/{conversacion_remota_id}/messages"
        )
        cuerpo = json.dumps(
            {"content": contenido, "message_type": "outgoing", "private": False}
        ).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=cuerpo,
            headers={
                **CABECERAS_BASE,
                "Content-Type": "application/json",
                "api_access_token": self._token,
            },
            method="POST",
        )
        try:
            estado_http, respuesta = self._transporte(req, self._timeout)
            log.info(
                "agent bot: chatwoot http=%s op=responder conversacion=%s",
                estado_http,
                conversacion_remota_id,
            )
            datos = json.loads(respuesta.decode("utf-8"))
            return str(datos["id"])
        except Exception as error:
            log.exception(
                "agent bot: no se pudo responder en la conversación %s", conversacion_remota_id
            )
            if _no_llego(error):
                raise PublicacionRechazada from error
            return None
