# SPDX-License-Identifier: AGPL-3.0-or-later
# src/adapters/asistente/gateways/chatwoot_http.py
"""Adaptador HTTP para la Public Client API de Chatwoot y verificación de webhooks."""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import urllib.request
from collections.abc import Callable, Mapping
from typing import Any

from src.adapters.asistente.gateways.chatwoot_memoria import BuzonChatwootMemoriaGateway
from src.domain.asistente.ports import EstadoChatwootRepository

log = logging.getLogger("asistente.chatwoot")
Transporte = Callable[[urllib.request.Request, float], tuple[int, bytes]]
# Cloudflare (zona de madypack) bloquea el User-Agent por defecto de urllib («Python-urllib/3.x»)
# con 403 y «error code 1010». Todas las requests del adaptador mandan este User-Agent propio.
USER_AGENT = "MadyPack-asistente (+https://madypack.com.ar)"
CABECERAS_BASE = {"User-Agent": USER_AGENT, "Accept": "application/json"}


def _transporte_urllib(req: urllib.request.Request, timeout: float) -> tuple[int, bytes]:
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return int(resp.status), resp.read()


def verificar_token_webhook(token: str, secreto: str) -> bool:
    """Compara el token de la URL del webhook con CHATWOOT_WEBHOOK_SECRET, en tiempo constante.

    Chatwoot 4.20.1 firma los webhooks de las bandejas API con el secreto del canal
    (`channel_api.secret`, sin mostrarlo en la UI) y un timestamp; nuestro receptor no lo
    usa, así que el secreto viaja en la URL del webhook que se configura en la bandeja.
    Secreto vacío o token vacío: rechazo.
    """
    if not secreto or not token:
        return False
    return hmac.compare_digest(token.encode("utf-8"), secreto.encode("utf-8"))


# Chatwoot firma cada webhook del Agent Bot con HMAC-SHA256 sobre "<timestamp>.<cuerpo>" y
# manda X-Chatwoot-Timestamp y X-Chatwoot-Signature: sha256=<hex> (lib/webhooks/trigger.rb:57-61).
TOLERANCIA_FIRMA_SEG = 300
INTENTOS = 2


def evento_legible(evento: object) -> bool:
    """El evento es un objeto, y también `conversation` y `sender` si vienen."""
    return isinstance(evento, dict) and all(
        isinstance(evento.get(campo) or {}, dict) for campo in ("conversation", "sender")
    )


def verificar_firma_agent_bot(
    cuerpo: bytes,
    timestamp: str,
    firma: str,
    secreto: str,
    ahora: int,
    *,
    tolerancia_seg: int = TOLERANCIA_FIRMA_SEG,
) -> bool:
    """Firma del Agent Bot de Chatwoot 4.20.1: HMAC-SHA256 del cuerpo crudo, con ventana de tiempo.

    Sin secreto, sin timestamp o sin firma: rechazo. La comparación es en tiempo constante.
    """
    if not secreto or not timestamp or not firma:
        return False
    try:
        instante = int(timestamp)
    except ValueError:
        return False
    if abs(ahora - instante) > tolerancia_seg:
        return False
    mac = hmac.new(secreto.encode("utf-8"), f"{timestamp}.".encode() + cuerpo, hashlib.sha256)
    return hmac.compare_digest(f"sha256={mac.hexdigest()}".encode(), firma.encode("utf-8"))


class ChatwootHttpGateway(BuzonChatwootMemoriaGateway):
    """Conecta sesiones anónimas del asistente con la Public Client API de Chatwoot."""

    def __init__(
        self,
        base_url: str,
        inbox_identifier: str,
        *,
        transporte: Transporte = _transporte_urllib,
        timeout_seg: float = 5.0,
        estado: EstadoChatwootRepository | None = None,
    ) -> None:
        super().__init__(estado)
        self._base = base_url.rstrip("/")
        self._inbox = inbox_identifier
        self._transporte = transporte
        self._timeout = timeout_seg

    def _solicitar(self, metodo: str, ruta: str, payload: dict[str, Any]) -> dict[str, Any]:
        url = f"{self._base}/public/api/v1/inboxes/{self._inbox}{ruta}"
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={**CABECERAS_BASE, "Content-Type": "application/json"},
            method=metodo,
        )
        _, cuerpo = self._transporte(req, self._timeout)
        datos: dict[str, Any] = json.loads(cuerpo.decode("utf-8"))
        return datos

    def _post(self, ruta: str, payload: dict[str, Any]) -> dict[str, Any]:
        return self._solicitar("POST", ruta, payload)

    def iniciar_conversacion(self, sesion_id: str) -> str | None:
        if not self._base or not self._inbox:
            return None
        try:
            contacto = self._post("/contacts", {"identifier": sesion_id, "name": "Visitante"})
            source_id = str(contacto["source_id"])
            conv = self._post(f"/contacts/{source_id}/conversations", {"custom_attributes": {}})
            remota_id = str(conv["id"])
        except Exception:
            log.exception("chatwoot: no se pudo iniciar la conversación remota")
            return None
        self._estado.vincular(sesion_id, remota_id, source_id)
        return remota_id

    def _conversacion_de(self, sesion_id: str) -> tuple[str, str] | None:
        """(source_id, remota_id); si la sesión todavía no tiene conversación, la crea."""
        for _ in range(INTENTOS):
            source_id = self._estado.source_de(sesion_id)
            remota_id = self._estado.remota_de(sesion_id)
            if source_id and remota_id:
                return source_id, remota_id
            self.iniciar_conversacion(sesion_id)
        source_id = self._estado.source_de(sesion_id)
        remota_id = self._estado.remota_de(sesion_id)
        return (source_id, remota_id) if source_id and remota_id else None

    def _entregar(self, envio: Callable[[], object], remota_id: str) -> bool:
        for intento in range(1, INTENTOS + 1):
            try:
                envio()
                return True
            except Exception:
                log.exception("chatwoot: envío %s fallido a la conversación %s", intento, remota_id)
        return False

    def enviar_mensaje(self, sesion_id: str, contenido: str, *, tipo: str = "incoming") -> bool:
        if not contenido:
            return True
        destino = self._conversacion_de(sesion_id)
        if destino is None:
            return False
        source_id, remota_id = destino
        ruta = f"/contacts/{source_id}/conversations/{remota_id}/messages"
        payload = {"content": contenido, "echo_id": f"{tipo}:{sesion_id}"}
        return self._entregar(lambda: self._post(ruta, payload), remota_id)

    def enviar_audio(self, sesion_id: str, audio_wav: bytes, nombre: str = "consulta.wav") -> bool:
        if not audio_wav:
            return True
        destino = self._conversacion_de(sesion_id)
        if destino is None:
            return False
        source_id, remota_id = destino
        frontera = "----MadyPackAudioBoundary"
        cuerpo = (
            (
                f"--{frontera}\r\n"
                f'Content-Disposition: form-data; name="attachments[]"; filename="{nombre}"\r\n'
                "Content-Type: audio/wav\r\n\r\n"
            ).encode()
            + audio_wav
            + f"\r\n--{frontera}--\r\n".encode()
        )
        ruta = f"/contacts/{source_id}/conversations/{remota_id}/messages"
        url = f"{self._base}/public/api/v1/inboxes/{self._inbox}{ruta}"
        req = urllib.request.Request(
            url,
            data=cuerpo,
            headers={
                **CABECERAS_BASE,
                "Content-Type": f"multipart/form-data; boundary={frontera}",
            },
            method="POST",
        )
        return self._entregar(lambda: self._transporte(req, self._timeout), remota_id)

    def actualizar_contacto(
        self,
        sesion_id: str,
        *,
        nombre: str,
        email: str,
        celular: str,
        atributos: Mapping[str, object] | None = None,
    ) -> None:
        super().actualizar_contacto(
            sesion_id, nombre=nombre, email=email, celular=celular, atributos=atributos
        )
        if not self._base or not self._inbox:
            return
        source_id = self._estado.source_de(sesion_id)
        if not source_id:
            self.iniciar_conversacion(sesion_id)
            source_id = self._estado.source_de(sesion_id)
        if not source_id:
            return
        payload: dict[str, Any] = {
            "name": nombre,
            "email": email,
            "phone_number": celular,
            "custom_attributes": dict(atributos or {}),
        }
        try:
            self._solicitar("PATCH", f"/contacts/{source_id}", payload)
        except Exception:
            log.exception("chatwoot: error al actualizar contacto de la sesión %s", sesion_id)
