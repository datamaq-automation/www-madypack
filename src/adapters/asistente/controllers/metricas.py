# SPDX-License-Identifier: AGPL-3.0-or-later
# src/adapters/asistente/controllers/metricas.py
"""Contadores en memoria del Agent Bot y su ruta interna de solo lectura (T8c).

Sin datos personales: solo cuentas por motivo. La ruta no se monta sin `ASISTENTE_METRICAS_TOKEN`
y, con token incorrecto, responde 404 (no revela que existe). Es un proceso: los contadores se
reinician al reiniciar el servicio.
"""

from __future__ import annotations

import threading
from collections import Counter
from collections.abc import Callable
from datetime import date, datetime
from typing import Protocol
from zoneinfo import ZoneInfo


def _hoy() -> date:
    return datetime.now(ZoneInfo("America/Argentina/Buenos_Aires")).date()


class AlmacenContadoresController(Protocol):
    """Cuentas que pueden compartir todos los procesos del servicio (T9a)."""

    def sumar(self, clave: str) -> None: ...

    def leer(self) -> dict[str, int]: ...


class _ContadoresMemoria:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._cuentas: Counter[str] = Counter()

    def sumar(self, clave: str) -> None:
        with self._lock:
            self._cuentas[clave] += 1

    def leer(self) -> dict[str, int]:
        with self._lock:
            return dict(self._cuentas)


class ContadoresController:
    """Eventos recibidos, respondidos, ignorados por motivo y errores de Chatwoot del Agent Bot.
    Con un almacén compartido (SQLite), los números suman todos los procesos."""

    def __init__(
        self,
        almacen: AlmacenContadoresController | None = None,
        hoy: Callable[[], date] = _hoy,
    ) -> None:
        self._hoy = hoy
        self._almacen: AlmacenContadoresController = (
            almacen if almacen is not None else _ContadoresMemoria()
        )

    def registrar(self, respondio: bool, motivo: str, pasos: tuple[str, ...] = ()) -> None:
        # Cuántas veces se cumplió cada paso del recorrido en el día, sin conversaciones.
        for paso in pasos:
            self._almacen.sumar(f"paso:{self._hoy().isoformat()}:{paso}")
        self._almacen.sumar("eventos")
        if respondio:
            self._almacen.sumar("respondidos")
        else:
            self._almacen.sumar(f"ignorado:{motivo}")
        if motivo == "error_chatwoot":
            self._almacen.sumar("errores_chatwoot")

    def snapshot(self) -> dict[str, object]:
        cuentas = self._almacen.leer()
        prefijo = "ignorado:"
        pasos: dict[str, dict[str, int]] = {}
        for clave, valor in cuentas.items():
            if clave.startswith("paso:"):
                _, dia, paso = clave.split(":", 2)
                pasos.setdefault(dia, {})[paso] = valor
        return {
            **({"pasos": pasos} if pasos else {}),
            "eventos": cuentas.get("eventos", 0),
            "respondidos": cuentas.get("respondidos", 0),
            "errores_chatwoot": cuentas.get("errores_chatwoot", 0),
            "ignorados_por_motivo": {
                clave[len(prefijo) :]: valor
                for clave, valor in cuentas.items()
                if clave.startswith(prefijo)
            },
        }


# ContadoresController del proceso (memoria). En producción se pasa un almacén SQLite compartido.
CONTADORES_AGENT_BOT = ContadoresController()
