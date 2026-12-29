# SPDX-License-Identifier: AGPL-3.0-or-later
# src/infrastructure/fastapi/dependencies/cotizador_asistente.py
"""Implementación del puerto `CotizadorDePedidoGateway` del asistente (SPEC 20, T6).

Vive donde la SPEC lo pide (T6): en la composición de la app, junto a la `FuentePrecios` del
sitio, la misma que usa el formulario. Traduce el pedido del asistente a una combinación del
catálogo. No importa el dominio del asistente: recibe cualquier objeto con los cinco datos
(`Pedido`), y `Slots` cumple. El asistente no conoce los precios ni este módulo.
"""

from __future__ import annotations

import logging
from decimal import Decimal
from typing import Protocol

from src.domain.compartido.value_objects import Cantidad, Catalogo
from src.domain.cotizaciones.ports import FuentePreciosGateway
from src.domain.cotizaciones.services import es_precio_utilizable, redondear_a_centena
from src.infrastructure.fastapi.dependencies.medicion_turno import medir

log = logging.getLogger("asistente")


class Pedido(Protocol):
    @property
    def cantidad(self) -> int | None: ...
    @property
    def medida(self) -> str | None: ...
    @property
    def papel(self) -> str | None: ...
    @property
    def manija(self) -> str | None: ...
    @property
    def logo(self) -> str | None: ...


class CotizadorConFuentePrecios:
    def __init__(self, precios: FuentePreciosGateway, catalogo: Catalogo) -> None:
        self._precios = precios
        self._catalogo = catalogo

    def precio(self, slots: Pedido) -> Decimal | None:
        """Total sin IVA redondeado a la centena, como el formulario. Nunca lanza."""
        if None in (slots.cantidad, slots.medida, slots.papel, slots.manija, slots.logo):
            return None
        try:
            combinacion = self._catalogo.combinacion(
                papel=str(slots.papel),
                manija=str(slots.manija),
                medida=str(slots.medida),
                logo=str(slots.logo),
            )
            cantidad = Cantidad(int(slots.cantidad or 0))
            unitario = medir(
                "precios", lambda: self._precios.precio_unitario(combinacion, cantidad)
            )
        except Exception:
            log.exception("el asistente no pudo calcular el precio")
            return None
        # R11: solo se muestra un precio unitario utilizable (positivo y en centavos).
        if unitario is None or not es_precio_utilizable(unitario):
            log.warning("el asistente recibió un precio unitario no utilizable")
            return None
        return redondear_a_centena(unitario * cantidad.unidades)
