# SPDX-License-Identifier: AGPL-3.0-or-later
# src/infrastructure/composicion/csp.py
"""Arma la ruta de informes de la CSP (#50). Sin CSP_INFORMES_HABILITADO no se monta."""

from __future__ import annotations

from fastapi import FastAPI
from src.application.csp.use_cases.registrar_informes import RegistrarInformesUseCase
from src.domain.compartido.ports import RelojGateway
from src.infrastructure.fastapi.routers.csp import crear_router_csp
from src.infrastructure.settings.config import Ajustes
from src.infrastructure.sqlite.repositories.csp import ConteosCspSQLite


def montar(app: FastAPI, ajustes: Ajustes, reloj: RelojGateway) -> None:
    if ajustes.csp_informes_habilitado:
        conteos = ConteosCspSQLite(ajustes.ruta_csp_informes)
        app.include_router(crear_router_csp(RegistrarInformesUseCase(conteos, reloj)))
