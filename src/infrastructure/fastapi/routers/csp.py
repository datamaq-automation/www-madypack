# SPDX-License-Identifier: AGPL-3.0-or-later
# src/infrastructure/fastapi/routers/csp.py
"""POST de informes de la CSP (#50). Responde 204 aunque descarte: no dice qué procesa."""

from __future__ import annotations

import json
import logging
import sqlite3

from fastapi import APIRouter, Request
from fastapi.responses import Response
from src.application.csp.use_cases.registrar_informes import RegistrarInformesUseCase
from src.infrastructure.fastapi.dependencies.trabajos import SinTurnoError, TrabajosEnHilos

RUTA = "/api/csp-informe"
TIPOS = frozenset({"application/csp-report", "application/reports+json"})
MAX_BYTES = 16 * 1024
log = logging.getLogger("csp")


def crear_router_csp(caso: RegistrarInformesUseCase) -> APIRouter:
    router = APIRouter()
    hilos = TrabajosEnHilos(1)

    @router.post(RUTA, status_code=204, response_class=Response)
    async def recibir(request: Request) -> Response:
        tipo = request.headers.get("content-type", "").split(";")[0].strip().lower()
        if tipo not in TIPOS:
            return Response(status_code=415)
        cuerpo = await request.body()
        if len(cuerpo) > MAX_BYTES:
            return Response(status_code=413)
        if not caso.admitir():
            return Response(status_code=204)
        try:
            datos = json.loads(cuerpo)
            await hilos.ejecutar(lambda: caso.execute(datos), espera_seg=0.5)
        except (ValueError, RecursionError):
            pass  # no es JSON: se descarta
        except (SinTurnoError, sqlite3.Error, OSError) as exc:
            log.warning("informe de CSP sin contar: %s", type(exc).__name__)
        return Response(status_code=204)

    return router
