"""Puerto de los parámetros de costeo. Los valores reales viven fuera del repo (configuración)."""

from __future__ import annotations

from decimal import Decimal
from typing import Protocol


class ParametrosDeCosteo(Protocol):
    def precio_del_kilo_de_papel(self, color: str) -> Decimal:
        """Precio de un kilo de papel del color dado."""
        ...

    def calidad(self, bolsas: int) -> Decimal:
        """Q de una tirada de `bolsas` buenas: fracción de papel que termina en bolsas buenas.

        Va de 0 (excluido) a 1 y depende de la tirada: las chicas pierden más papel.
        """
        ...

    def solapa_cm(self) -> Decimal:
        """Solapa por defecto para presupuestar (2 a 4 cm)."""
        ...
