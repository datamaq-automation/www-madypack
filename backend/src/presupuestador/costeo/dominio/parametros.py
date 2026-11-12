"""Puerto de los parámetros de costeo. Los valores reales viven fuera del repo (configuración)."""

from __future__ import annotations

from decimal import Decimal
from typing import Protocol


class ParametrosDeCosteo(Protocol):
    def precio_del_kilo_de_papel(self, color: str) -> Decimal:
        """Precio de un kilo de papel del color dado."""
        ...

    def calidad(self) -> Decimal:
        """Q: fracción de papel comprado que termina en bolsas buenas, entre 0 (excluido) y 1."""
        ...

    def solapa_cm(self) -> Decimal:
        """Solapa por defecto para presupuestar (2 a 4 cm)."""
        ...
