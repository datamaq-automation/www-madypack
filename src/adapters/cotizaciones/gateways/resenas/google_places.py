# SPDX-License-Identifier: AGPL-3.0-or-later
# src/adapters/cotizaciones/gateways/resenas/google_places.py
"""Reseñas de Google desde Places API (New). Solo lectura, timeout corto y caché en memoria.

Pide `GET /v1/places/{id}?languageCode=es` con la máscara de campos mínima. La clave viaja en la
cabecera `X-Goog-Api-Key` (no en la URL, así no queda en ningún log). Nunca lanza: ante cualquier
error devuelve la última respuesta buena, o la lista vacía si nunca hubo una.

Costo (estimación, sin cifra verificada): pedir `reviews` activa el SKU Place Details Enterprise +
Atmosphere. Con caché de 6 h son como mucho 4 llamadas al día. El dueño confirma el SKU y fija un
tope de cuota en Google Cloud.
"""

from __future__ import annotations

import json
import logging
import re
import threading
import time
import urllib.request
from collections.abc import Callable, Mapping
from typing import Any

from src.domain.cotizaciones.value_objects import MAX_RESENAS, Resena, Resenas

log = logging.getLogger(__name__)

URL_BASE = "https://places.googleapis.com/v1/places"
CAMPOS = "rating,userRatingCount,googleMapsUri,reviews"
_PLACE_ID = re.compile(r"^[A-Za-z0-9_-]{10,200}$")
_MAX_TEXTO = 600
_MAX_AUTOR = 60
_MAX_FECHA = 40


class ErrorPlaces(Exception):
    """No se pudo leer el lugar. El mensaje es solo el tipo de error: sin clave ni URL."""


class ClientePlacesHttpGateway:
    def __init__(
        self,
        api_key: str,
        place_id: str,
        timeout: float = 3.0,
        abrir: Callable[..., Any] = urllib.request.urlopen,
    ) -> None:
        if not _PLACE_ID.match(place_id):
            raise ValueError("GOOGLE_PLACE_ID con formato inválido")
        self._key = api_key
        self._place_id = place_id
        self._timeout = timeout
        self._abrir = abrir

    def detalle(self) -> Mapping[str, Any]:
        pedido = urllib.request.Request(
            f"{URL_BASE}/{self._place_id}?languageCode=es",
            headers={
                "X-Goog-Api-Key": self._key,
                "X-Goog-FieldMask": CAMPOS,
                "Accept": "application/json",
            },
        )
        try:
            with self._abrir(pedido, timeout=self._timeout) as respuesta:
                datos = json.load(respuesta)
        except Exception as error:  # red, HTTP, JSON: todo es "sin datos", sin filtrar la clave
            raise ErrorPlaces(type(error).__name__) from None
        if not isinstance(datos, Mapping):
            raise ErrorPlaces("respuesta inesperada")
        return datos


class ResenasGooglePlacesGateway:
    def __init__(
        self,
        cliente: Any,
        ttl: float = 6 * 3600.0,
        ttl_error: float = 300.0,
        reloj: Callable[[], float] = time.monotonic,
    ) -> None:
        self._cliente = cliente
        self._ttl = ttl
        self._ttl_error = ttl_error
        self._reloj = reloj
        self._ultima = Resenas.vacia()
        self._vence = float("-inf")
        self._candado = threading.Lock()

    def obtener(self) -> Resenas:
        with self._candado:
            ahora = self._reloj()
            if ahora < self._vence:
                return self._ultima
            try:
                self._ultima = _resenas_de(self._cliente.detalle())
                self._vence = ahora + self._ttl
            except ErrorPlaces as error:
                log.warning("sin reseñas de Google Places: %s", error)
                self._vence = ahora + self._ttl_error  # se conserva la última buena, si hay
            return self._ultima


class SinResenasGateway:
    """Sin clave o sin lugar configurados: lista vacía."""

    def obtener(self) -> Resenas:
        return Resenas.vacia()


def _texto(valor: object, maximo: int) -> str:
    return " ".join(valor.split())[:maximo] if isinstance(valor, str) else ""


def _resenas_de(datos: Mapping[str, Any]) -> Resenas:
    items: list[Resena] = []
    for crudo in datos.get("reviews") or []:
        resena = _resena(crudo)
        if resena is None:
            continue
        items.append(resena)
        if len(items) == MAX_RESENAS:
            break
    promedio, total, url = _resumen(datos)
    return Resenas(promedio=promedio, total=total, url=url, resenas=tuple(items))


def _resena(crudo: Any) -> Resena | None:
    """Una reseña con autor y texto, o None si no sirve."""
    if not isinstance(crudo, Mapping):
        return None
    atribucion = crudo.get("authorAttribution")
    autor = _texto(
        atribucion.get("displayName") if isinstance(atribucion, Mapping) else "", _MAX_AUTOR
    )
    cuerpo = crudo.get("text") or crudo.get("originalText")
    texto = _texto(cuerpo.get("text") if isinstance(cuerpo, Mapping) else "", _MAX_TEXTO)
    if not autor or not texto:
        return None
    puntaje = crudo.get("rating")
    estrellas = round(puntaje) if isinstance(puntaje, (int, float)) else 0
    return Resena(
        autor=autor,
        estrellas=max(0, min(5, estrellas)),
        texto=texto,
        fecha=_texto(crudo.get("relativePublishTimeDescription"), _MAX_FECHA),
    )


def _resumen(datos: Mapping[str, Any]) -> tuple[float | None, int, str]:
    promedio, total, url = (
        datos.get("rating"),
        datos.get("userRatingCount"),
        datos.get("googleMapsUri"),
    )
    return (
        float(promedio) if isinstance(promedio, (int, float)) else None,
        total if isinstance(total, int) and total > 0 else 0,
        url if isinstance(url, str) and url.startswith("https://") else "",
    )
