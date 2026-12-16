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

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse


class Contadores:
    """Eventos recibidos, respondidos, ignorados por motivo y errores de Chatwoot del Agent Bot."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._eventos = 0
        self._respondidos = 0
        self._errores_chatwoot = 0
        self._ignorados: Counter[str] = Counter()

    def registrar(self, respondio: bool, motivo: str) -> None:
        with self._lock:
            self._eventos += 1
            if respondio:
                self._respondidos += 1
            else:
                self._ignorados[motivo] += 1
            if motivo == "error_chatwoot":
                self._errores_chatwoot += 1

    def snapshot(self) -> dict[str, object]:
        with self._lock:
            return {
                "eventos": self._eventos,
                "respondidos": self._respondidos,
                "errores_chatwoot": self._errores_chatwoot,
                "ignorados_por_motivo": dict(self._ignorados),
            }


# Contadores del proceso del Agent Bot (como el log: compartidos por el servicio, no por petición).
CONTADORES_AGENT_BOT = Contadores()


def registrar_metricas(router: APIRouter, token: str) -> None:
    """Si hay token, monta GET /api/asistente/metricas con los contadores del Agent Bot."""
    if not token:
        return

    @router.get("/metricas")
    def metricas(request: Request) -> JSONResponse:
        recibido = request.headers.get("x-metricas-token", "")
        if not hmac.compare_digest(recibido.encode("utf-8"), token.encode("utf-8")):
            return JSONResponse({"ok": False}, status_code=404)
        return JSONResponse(CONTADORES_AGENT_BOT.snapshot())
