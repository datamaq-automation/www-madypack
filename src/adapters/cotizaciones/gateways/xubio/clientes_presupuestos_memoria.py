# SPDX-License-Identifier: AGPL-3.0-or-later
# src/adapters/cotizaciones/gateways/xubio/clientes_presupuestos_memoria.py
"""Adaptadores en memoria de ClientesPort y PresupuestosPort (pruebas y ensayo local, sin red)."""

from __future__ import annotations

from src.domain.cotizaciones.entities import Cliente, Presupuesto


class ClientesMemoriaGateway:
    def __init__(self) -> None:
        self._por_id: dict[str, Cliente] = {}
        self._id_por_identificacion: dict[str, str] = {}

    def crear(self, cliente: Cliente) -> str:
        if cliente.identificacion in self._id_por_identificacion:
            return self._id_por_identificacion[cliente.identificacion]
        id_nuevo = f"cli-{len(self._por_id) + 1}"
        self._por_id[id_nuevo] = cliente
        self._id_por_identificacion[cliente.identificacion] = id_nuevo
        return id_nuevo

    def buscar(self, identificacion: str) -> str | None:
        return self._id_por_identificacion.get(identificacion)


class PresupuestosMemoriaGateway:
    """Idempotente por referencia: repetir la misma referencia devuelve el mismo id.

    Con la misma referencia y otro contenido es un conflicto: no se reemplaza nada.
    """

    def __init__(self) -> None:
        self._por_referencia: dict[str, tuple[Presupuesto, str]] = {}

    def crear(self, presupuesto: Presupuesto) -> str:
        existente = self._por_referencia.get(presupuesto.referencia)
        if existente is not None:
            previo, id_previo = existente
            if previo != presupuesto:
                raise ConflictoDePresupuesto(presupuesto.referencia)
            return id_previo
        id_nuevo = f"pre-{len(self._por_referencia) + 1}"
        self._por_referencia[presupuesto.referencia] = (presupuesto, id_nuevo)
        return id_nuevo


class ConflictoDePresupuesto(ValueError):
    """La misma referencia llegó con otro contenido."""
