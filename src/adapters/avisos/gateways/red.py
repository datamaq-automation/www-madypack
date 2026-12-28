# SPDX-License-Identifier: AGPL-3.0-or-later
# src/adapters/avisos/gateways/red.py
"""Sitios, Telegram y monitor externo. Los errores son propios: la excepción original puede llevar
la URL, y la URL lleva el token."""

from __future__ import annotations

import http.client
import json
import urllib.parse
import urllib.request
from collections.abc import Callable
from typing import Any, Final

from src.domain.avisos.exceptions import ErrorDeAviso

_ESPERA_S: Final = 10
_LARGO_MAXIMO: Final = 4000  # Telegram admite 4096
_AGENTE: Final = {"User-Agent": "madypack-aviso"}
# urllib deja pasar errores de http.client (respuesta cortada, URL inválida) sin envolverlos.
_FALLAS_DE_RED: Final = (OSError, ValueError, http.client.HTTPException)

Abrir = Callable[..., Any]


class SitiosHttpGateway:
    def __init__(self, abrir: Abrir = urllib.request.urlopen) -> None:
        self._abrir = abrir

    def responde(self, url: str) -> bool:
        try:
            pedido = urllib.request.Request(url, headers=_AGENTE)
            with self._abrir(pedido, timeout=_ESPERA_S) as respuesta:
                return bool(respuesta.status == 200)
        except _FALLAS_DE_RED:
            return False


class TelegramMensajeroGateway:
    def __init__(self, token: str, chat: str, abrir: Abrir = urllib.request.urlopen) -> None:
        self._url = f"https://api.telegram.org/bot{token}/sendMessage"
        self._chat = chat
        self._abrir = abrir

    def enviar(self, texto: str) -> None:
        campos = {"chat_id": self._chat, "text": texto[:_LARGO_MAXIMO]}
        try:
            pedido = urllib.request.Request(self._url, urllib.parse.urlencode(campos).encode())
            with self._abrir(pedido, timeout=_ESPERA_S) as respuesta:
                datos = json.loads(respuesta.read())
        except _FALLAS_DE_RED:
            raise ErrorDeAviso("no se pudo enviar el mensaje a Telegram") from None
        if not (isinstance(datos, dict) and datos.get("ok") is True):
            raise ErrorDeAviso("Telegram no aceptó el mensaje")


class MonitorLatidoGateway:
    def __init__(self, url: str, abrir: Abrir = urllib.request.urlopen) -> None:
        self._url = url
        self._abrir = abrir

    def latir(self) -> None:
        try:
            pedido = urllib.request.Request(self._url, headers=_AGENTE)
            with self._abrir(pedido, timeout=_ESPERA_S):
                return
        except _FALLAS_DE_RED:
            raise ErrorDeAviso("no se pudo avisar al monitor externo") from None
