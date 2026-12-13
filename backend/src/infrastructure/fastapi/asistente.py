# SPDX-License-Identifier: AGPL-3.0-or-later
"""Arma el asistente (SPEC 20) con las piezas del sitio: base, reloj, precios, Turnstile e IP.

Solo se monta con ASISTENTE_HABILITADO. Las conversaciones van a la misma base y entran en la
purga diaria (`purga.py`). El límite por IP usa la tabla de intentos del formulario, con una
clave aparte, así no se consumen los envíos de cotización.
"""

from __future__ import annotations

import logging
from collections.abc import Callable

from fastapi import APIRouter, Request

from adapters.asistente.api import crear_router_asistente
from adapters.asistente.faq_yaml import cargar_faq, cargar_textos
from adapters.asistente.sqlite import RepositorioConversacionesSQLite
from adapters.cotizaciones.api.ip_cliente import IpConfig, ip_del_cliente
from application.asistente.use_cases.conversar import Conversar
from application.cotizaciones.puertos import (
    FuentePrecios,
    Reloj,
    RepositorioCotizaciones,
    VerificadorHumano,
)
from application.cotizaciones.registrar_cotizacion import VENTANA_LIMITE
from domain.cotizaciones.services import clave_de_limite, sumar_meses
from domain.cotizaciones.value_objects import PLAZO_ASISTENTE_MESES
from infrastructure.fastapi.cotizador_asistente import CotizadorConFuentePrecios
from infrastructure.settings.config import Ajustes

log = logging.getLogger("asistente")
CLAVE_ASISTENTE = "|asistente"


def router_asistente(
    ajustes: Ajustes,
    repo: RepositorioCotizaciones,
    reloj: Reloj,
    precios: FuentePrecios,
    hash_ip: Callable[[str], str],
    verificador: VerificadorHumano | None,
    ip_config: IpConfig,
) -> APIRouter:
    conversaciones = RepositorioConversacionesSQLite(
        ajustes.ruta_base_datos, lambda momento: sumar_meses(momento, PLAZO_ASISTENTE_MESES)
    )
    conversar = Conversar(
        conversaciones, CotizadorConFuentePrecios(precios), reloj, faq=cargar_faq()
    )

    def admitir(request: Request, token: str) -> int | None:
        ip = ip_del_cliente(
            request.client.host if request.client else "",
            request.headers.get("x-forwarded-for"),
            ip_config.confiar_proxy,
            ip_config.proxies,
        )
        ahora = reloj.ahora()
        clave = hash_ip(clave_de_limite(ip)) + CLAVE_ASISTENTE
        intentos = repo.registrar_intento_y_contar(clave, ahora, ahora - VENTANA_LIMITE)
        if intentos > ajustes.limite_conversaciones_hora:
            log.warning("asistente: límite de conversaciones por hora superado")
            return 429
        if verificador is not None and verificador.verificar(token, ip) == "invalido":
            return 422
        return None

    return crear_router_asistente(conversar, admitir, cargar_textos())
