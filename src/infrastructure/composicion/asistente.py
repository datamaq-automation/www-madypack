# SPDX-License-Identifier: AGPL-3.0-or-later
"""Composición del asistente (SPEC 20): cruce de piezas entre asistente y cotizaciones."""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from pathlib import Path

from fastapi import APIRouter, Request

from adapters.asistente.controllers.api import crear_router_asistente
from adapters.asistente.gateways.chatwoot_http import AdaptadorChatwootHttp
from adapters.asistente.gateways.faq_yaml import cargar_faq, cargar_textos
from application.asistente.gateways.chatwoot import CanalChatwoot
from application.asistente.use_cases.conversar import Conversar
from application.cotizaciones.gateways import (
    FuentePrecios,
    Reloj,
    RepositorioCotizaciones,
    VerificadorHumano,
)
from application.cotizaciones.use_cases.registrar_cotizacion import VENTANA_LIMITE
from domain.asistente.hmm import ClasificadorHMM
from domain.cotizaciones.services import clave_de_limite, sumar_meses
from domain.cotizaciones.value_objects import PLAZO_ASISTENTE_MESES
from infrastructure.fastapi.cotizador_asistente import CotizadorConFuentePrecios
from infrastructure.fastapi.ip_cliente import IpConfig, ip_del_cliente
from infrastructure.settings.config import Ajustes
from infrastructure.sqlite.asistente import RepositorioConversacionesSQLite

log = logging.getLogger("asistente")
CLAVE_ASISTENTE = "|asistente"


def _construir_chatwoot(ajustes: Ajustes) -> CanalChatwoot | None:
    if not ajustes.chatwoot_habilitado:
        return None
    if not ajustes.chatwoot_url or not ajustes.chatwoot_inbox_id:
        log.warning(
            "CHATWOOT_HABILITADO=true sin CHATWOOT_URL o CHATWOOT_INBOX_ID: "
            "usando asistente interno"
        )
        return None
    return AdaptadorChatwootHttp(ajustes.chatwoot_url, ajustes.chatwoot_inbox_id)


def _cargar_modelo_audio(ajustes: Ajustes) -> ClasificadorHMM | None:
    if not ajustes.asistente_audio_habilitado or not ajustes.asistente_audio_modelo_ruta:
        return None
    ruta = Path(ajustes.asistente_audio_modelo_ruta)
    if not ruta.is_file():
        log.warning("ASISTENTE_AUDIO_MODELO_RUTA inexistente: %s", ruta)
        return None
    datos = json.loads(ruta.read_text(encoding="utf-8"))
    return ClasificadorHMM.desde_dict(datos["modelo"])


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
    # Modo conservador (#314): solo reglas deterministas (sin n-grams ni IR probabilístico).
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

    return crear_router_asistente(
        conversar,
        admitir,
        cargar_textos(),
        chatwoot=_construir_chatwoot(ajustes),
        secreto_webhook=ajustes.chatwoot_webhook_secret.get_secret_value(),
        websocket_habilitado=ajustes.asistente_websocket_habilitado,
        audio_habilitado=ajustes.asistente_audio_habilitado,
        modelo_audio=_cargar_modelo_audio(ajustes),
        umbral_audio=ajustes.asistente_audio_umbral_confianza,
    )
