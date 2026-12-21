# SPDX-License-Identifier: AGPL-3.0-or-later
# src/infrastructure/fastapi/routers/asistente/metricas.py
"""Ruta GET /api/asistente/metricas con los contadores del Agent Bot."""

from __future__ import annotations

import hmac

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from src.adapters.asistente.controllers.metricas import CONTADORES_AGENT_BOT, ContadoresController


def registrar_metricas(
    router: APIRouter, token: str, contadores: ContadoresController = CONTADORES_AGENT_BOT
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
