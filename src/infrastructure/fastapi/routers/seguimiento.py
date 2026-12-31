# SPDX-License-Identifier: AGPL-3.0-or-later
# src/infrastructure/fastapi/routers/seguimiento.py
"""Página «Ya respondí» (#556): abrirla no cambia nada; marca el botón. Sin datos de la consulta.

Sin SEGUIMIENTO_SECRETO no se monta.
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, FastAPI
from fastapi.responses import HTMLResponse
from src.application.cotizaciones.use_cases.marcar_respondida import MarcarRespondidaUseCase
from src.domain.compartido.ports import RelojGateway
from src.domain.cotizaciones.entities import FirmaRespondida
from src.infrastructure.plantillas.entorno import renderizar
from src.infrastructure.settings.config import Ajustes
from src.infrastructure.sqlite.repositories.seguimiento import SeguimientoSQLite

log = logging.getLogger("cotizaciones")
LARGO_MINIMO_SECRETO = 32
_CABECERAS = {"X-Robots-Tag": "noindex, nofollow", "Referrer-Policy": "no-referrer"}


def firma_de(ajustes: Ajustes) -> FirmaRespondida | None:
    secreto = ajustes.seguimiento_secreto.get_secret_value()
    if not secreto:
        return None
    if len(secreto) < LARGO_MINIMO_SECRETO:
        log.error("SEGUIMIENTO_SECRETO corto (mínimo %d): no se activa", LARGO_MINIMO_SECRETO)
        return None
    return FirmaRespondida(secreto)


def _pagina(estado: str) -> HTMLResponse:
    html = renderizar("seguimiento/respondida.html.j2", {"estado": estado})
    return HTMLResponse(html, headers=_CABECERAS)


def montar_seguimiento(app: FastAPI, ajustes: Ajustes, reloj: RelojGateway) -> None:
    firma = firma_de(ajustes)
    if firma is None:
        return
    repo = SeguimientoSQLite(ajustes.ruta_base_datos)
    caso = MarcarRespondidaUseCase(repo, firma, reloj)
    router = APIRouter(prefix="/api/consultas")

    @router.get("/{id_}/respondida")
    def preguntar(id_: str, v: str = "", f: str = "") -> HTMLResponse:
        return _pagina("preguntar" if caso.consulta(id_, v, f) is not None else "sin_enlace")

    @router.post("/{id_}/respondida")
    def marcar(id_: str, v: str = "", f: str = "") -> HTMLResponse:
        return _pagina("listo" if caso.execute(id_, v, f) else "sin_enlace")

    app.include_router(router)
