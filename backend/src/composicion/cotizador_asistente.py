"""Implementación del puerto `CotizadorDePedido` del asistente (SPEC 20, T6).

Vive en la raíz de composición porque une dos contextos: traduce los slots del asistente a una
combinación del catálogo y le pide el precio a la `FuentePrecios` del sitio, la misma que usa
el formulario. El asistente no conoce los precios ni este módulo.
"""

from __future__ import annotations

import logging
from decimal import Decimal

from catalogo.valores import Cantidad, Combinacion, Medida
from cotizaciones.application.puertos import FuentePrecios
from cotizaciones.domain.valor import redondear_a_centena
from domain.asistente.gramatica import Slots

log = logging.getLogger("asistente")


class CotizadorConFuentePrecios:
    def __init__(self, precios: FuentePrecios) -> None:
        self._precios = precios

    def precio(self, slots: Slots) -> Decimal | None:
        """Total sin IVA redondeado a la centena, como el formulario. Nunca lanza."""
        if None in (slots.cantidad, slots.medida, slots.papel, slots.manija, slots.logo):
            return None
        try:
            combinacion = Combinacion(
                papel=str(slots.papel),
                manija=str(slots.manija),
                medida=Medida(str(slots.medida)),
                logo=str(slots.logo),
            )
            cantidad = Cantidad(int(slots.cantidad or 0))
            unitario = self._precios.precio_unitario(combinacion, cantidad)
        except Exception:
            log.exception("el asistente no pudo calcular el precio")
            return None
        if unitario is None:
            return None
        return redondear_a_centena(unitario * cantidad.unidades)
