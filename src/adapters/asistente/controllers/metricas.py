# SPDX-License-Identifier: AGPL-3.0-or-later
"""Contadores en memoria del Agent Bot y su ruta interna de solo lectura (T8c).

Sin datos personales: solo cuentas por motivo. La ruta no se monta sin `ASISTENTE_METRICAS_TOKEN`
y, con token incorrecto, responde 404 (no revela que existe). Es un proceso: los contadores se
reinician al reiniciar el servicio.
"""

from __future__ import annotations

import hmac
import threading
from collections import Counter
from typing import Protocol

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse


class AlmacenContadores(Protocol):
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


class Contadores:
    """Eventos recibidos, respondidos, ignorados por motivo y errores de Chatwoot del Agent Bot.
    Con un almacén compartido (SQLite), los números suman todos los procesos."""

    def __init__(self, almacen: AlmacenContadores | None = None) -> None:
        self._almacen: AlmacenContadores = almacen if almacen is not None else _ContadoresMemoria()

    def registrar(self, respondio: bool, motivo: str) -> None:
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
        return {
            "eventos": cuentas.get("eventos", 0),
            "respondidos": cuentas.get("respondidos", 0),
            "errores_chatwoot": cuentas.get("errores_chatwoot", 0),
            "ignorados_por_motivo": {
                clave[len(prefijo) :]: valor
                for clave, valor in cuentas.items()
                if clave.startswith(prefijo)
            },
        }


# Contadores del proceso (memoria). En producción se pasa un almacén SQLite compartido.
CONTADORES_AGENT_BOT = Contadores()


def registrar_metricas(
    router: APIRouter, token: str, contadores: Contadores = CONTADORES_AGENT_BOT
) -> None:
    """Si hay token, monta GET /api/asistente/metricas con los contadores del Agent Bot."""
    if not token:
        return

    @router.get("/metricas")
    def metricas(request: Request) -> JSONResponse:
        recibido = request.headers.get("x-metricas-token", "")
        if not hmac.compare_digest(recibido.encode("utf-8"), token.encode("utf-8")):
            return JSONResponse({"ok": False}, status_code=404)
        return JSONResponse(contadores.snapshot())
