# SPDX-License-Identifier: AGPL-3.0-or-later
# src/adapters/cotizaciones/gateways/verificacion/turnstile.py
"""Verificación anti-robots con Cloudflare Turnstile (siteverify). Solo lectura, timeout corto.

Envía a Cloudflare el token del widget, la clave secreta y la IP del visitante
(`POST https://challenges.cloudflare.com/turnstile/v0/siteverify`, formulario). Nunca lanza.

Resultado:
- "valido": Cloudflare confirmó el token.
- "invalido": Cloudflare lo rechazó (falso, vencido, ya usado o con formato inválido).
- "no_disponible": no se pudo decidir (timeout, red, HTTP 5xx, respuesta ilegible, error interno de
  Cloudflare o clave secreta mal configurada). Quien llama deja pasar el envío y lo cuenta aparte.

La clave secreta y el token no se escriben en ningún log ni excepción: solo el tipo de error.
"""

from __future__ import annotations

import json
import logging
import urllib.parse
import urllib.request
from collections.abc import Callable, Mapping
from typing import Any, Literal

log = logging.getLogger(__name__)

URL_SITEVERIFY = "https://challenges.cloudflare.com/turnstile/v0/siteverify"
MAX_TOKEN = 2048  # el largo máximo que documenta Cloudflare; más que eso no es un token real

Veredicto = Literal["valido", "invalido", "no_disponible"]

# Códigos de error que no dicen nada del visitante sino de la configuración o de Cloudflare.
_ERRORES_NO_DECIDEN = frozenset({"missing-input-secret", "invalid-input-secret", "internal-error"})


class TurnstileHttpGateway:
    def __init__(
        self,
        secreto: str,
        timeout: float = 3.0,
        abrir: Callable[..., Any] = urllib.request.urlopen,
    ) -> None:
        self._secreto = secreto
        self._timeout = timeout
        self._abrir = abrir

    def verificar(self, token: str, ip: str) -> Veredicto:
        if not token or len(token) > MAX_TOKEN:
            return "invalido"
        campos = {"secret": self._secreto, "response": token}
        if ip:
            campos["remoteip"] = ip
        pedido = urllib.request.Request(
            URL_SITEVERIFY,
            data=urllib.parse.urlencode(campos).encode(),
            headers={"Accept": "application/json"},
            method="POST",
        )
        try:
            with self._abrir(pedido, timeout=self._timeout) as respuesta:
                datos = json.load(respuesta)
        except Exception as error:  # red, timeout, HTTP 4xx/5xx, JSON: sin filtrar secreto ni token
            log.warning("Turnstile no disponible: %s", type(error).__name__)
            return "no_disponible"
        return _veredicto(datos)


def _veredicto(datos: object) -> Veredicto:
    if not isinstance(datos, Mapping):
        log.warning("Turnstile no disponible: respuesta inesperada")
        return "no_disponible"
    if datos.get("success") is True:
        return "valido"
    if datos.get("success") is not False:
        log.warning("Turnstile no disponible: respuesta inesperada")
        return "no_disponible"
    codigos = datos.get("error-codes")
    lista = [c for c in codigos if isinstance(c, str)] if isinstance(codigos, list) else []
    if any(c in _ERRORES_NO_DECIDEN for c in lista):
        log.error("Turnstile no pudo decidir: %s", ",".join(lista))
        return "no_disponible"
    return "invalido"
