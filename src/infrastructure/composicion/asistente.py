# SPDX-License-Identifier: AGPL-3.0-or-later
# src/infrastructure/composicion/asistente.py
"""Composición del asistente (SPEC 20): cruce de piezas entre asistente y cotizaciones."""

from __future__ import annotations

import json
import logging
import urllib.request
from collections.abc import Callable, Mapping
from pathlib import Path
from urllib.parse import quote, urlencode

from fastapi import APIRouter, Request
from src.adapters.asistente.controllers.estados_bot import (
    EstadoCompartidoBotController,
    EstadosBotSobreAlmacenController,
)
from src.adapters.asistente.controllers.metricas import ContadoresController
from src.adapters.asistente.gateways.agent_bot_http import AgentBotHttpGateway
from src.adapters.asistente.gateways.chatwoot_http import ChatwootHttpGateway, _transporte_urllib
from src.adapters.asistente.gateways.faq_yaml import (
    cargar_faq,
    cargar_intenciones,
    cargar_textos,
)
from src.adapters.asistente.gateways.flexografia_yaml import cargar_flexografia
from src.adapters.asistente.gateways.imagen_flexo import ImagenFlexoEnMemoriaGateway
from src.application.asistente.use_cases.conversar import Conversar
from src.application.asistente.use_cases.previsualizar_logo import PrevisualizarLogoUseCase
from src.application.asistente.use_cases.registrar_lead import (
    RegistradorCotizacion,
    RegistrarLeadAsistenteUseCase,
    ResultadoCotizacionExterna,
)
from src.application.cotizaciones.mappers.mensajes import WHATSAPP_MENSAJE, WHATSAPP_NUMERO
from src.application.cotizaciones.use_cases.registrar_cotizacion import (
    VENTANA_LIMITE,
    Entrada,
    RegistrarCotizacionUseCase,
)
from src.domain.asistente.ports import (
    CanalChatwootGateway,
    ConversacionesRepository,
    CotizadorDePedidoGateway,
    EstadoChatwootRepository,
)
from src.domain.asistente.services.califica import ReglaCalifica
from src.domain.asistente.services.hmm import ClasificadorHMM
from src.domain.asistente.services.ngrams import ClasificadorNGrams
from src.domain.asistente.value_objects import ConfigFlexografia, PoliticaWhatsApp
from src.domain.compartido.ports import RelojGateway
from src.domain.compartido.value_objects import Catalogo
from src.domain.cotizaciones.entities import Registro
from src.domain.cotizaciones.ports import (
    CotizacionesRepository,
    FuentePreciosGateway,
    TurnstileGateway,
)
from src.domain.cotizaciones.services import clave_de_limite, sumar_meses
from src.domain.cotizaciones.value_objects import PLAZO_ASISTENTE_MESES
from src.infrastructure.fastapi.dependencies.cotizador_asistente import CotizadorConFuentePrecios
from src.infrastructure.fastapi.dependencies.ip_cliente import IpConfig, ip_del_cliente
from src.infrastructure.fastapi.dependencies.medicion_turno import medir
from src.infrastructure.fastapi.routers.asistente.api import crear_router_asistente
from src.infrastructure.settings.config import Ajustes
from src.infrastructure.sqlite.repositories.asistente import RepositorioConversacionesSQLite
from src.infrastructure.sqlite.repositories.chatwoot import (
    AlmacenEstadosBotSQLite,
    ContadoresSQLite,
    EstadoChatwootSQLite,
)
from src.infrastructure.sqlite.repositories.turnos_bot import TurnosBotSQLite

log = logging.getLogger("asistente")
CLAVE_ASISTENTE = "|asistente"


def _construir_chatwoot(
    ajustes: Ajustes, estado: EstadoChatwootRepository | None = None
) -> CanalChatwootGateway | None:
    if not ajustes.chatwoot_url and not ajustes.chatwoot_inbox_id:
        return None
    if not ajustes.chatwoot_url or not ajustes.chatwoot_inbox_id:
        log.warning("CHATWOOT_URL o CHATWOOT_INBOX_ID incompleto: usando asistente interno")
        return None
    return ChatwootHttpGateway(ajustes.chatwoot_url, ajustes.chatwoot_inbox_id, estado=estado)


def _transporte_medido(req: urllib.request.Request, timeout: float) -> tuple[int, bytes]:
    return medir("chatwoot", lambda: _transporte_urllib(req, timeout))


def _construir_agente_bot(ajustes: Ajustes) -> AgentBotHttpGateway | None:
    if not (ajustes.chatwoot_url and ajustes.chatwoot_account_id and ajustes.chatwoot_bot_token):
        return None
    return AgentBotHttpGateway(
        ajustes.chatwoot_url,
        ajustes.chatwoot_account_id,
        ajustes.chatwoot_bot_token.get_secret_value(),
        transporte=_transporte_medido,
    )


def _enlace_whatsapp_ventas(ref: str, motivo: str, resumen: str = "") -> str:
    """Enlace al WhatsApp de ventas con el mensaje precargado, la referencia de la conversación
    (sin datos personales) y el motivo de la derivación (utm_content). Con `resumen`, el mensaje
    lleva el pedido.
    Mismo número que url_whatsapp()."""
    mensaje = f"¡Hola! Hablé con MadyBot: {resumen}" if resumen else WHATSAPP_MENSAJE
    consulta = urlencode(
        {
            "phone": WHATSAPP_NUMERO,
            "text": f"{mensaje} (ref. MadyBot {ref})",
            "type": "phone_number",
            "app_absent": "0",
            "utm_source": "madybot",
            "utm_content": motivo,
        },
        quote_via=quote,
    )
    return f"https://api.whatsapp.com/send/?{consulta}"


def _regla_califica(ajustes: Ajustes) -> ReglaCalifica | None:
    """Sin Agent Bot y sin bandeja no hay quién mande el enlace: el recorrido queda apagado."""
    if not ajustes.asistente_califica_habilitado:
        return None
    bot = ajustes.chatwoot_agent_bot_secret.get_secret_value()
    if not (bot and ajustes.chatwoot_url and ajustes.chatwoot_inbox_id):
        log.warning("ASISTENTE_CALIFICA_HABILITADO sin Agent Bot o sin bandeja: no se activa")
        return None
    return ReglaCalifica(
        ajustes.asistente_califica_minimo, ajustes.asistente_califica_solo_catalogo
    )


def _politica_whatsapp(ajustes: Ajustes) -> PoliticaWhatsApp:
    motivos = frozenset(
        m.strip() for m in ajustes.asistente_motivos_whatsapp.split(",") if m.strip()
    )
    if _regla_califica(ajustes) is not None:  # solo quien califica recibe el enlace
        motivos = frozenset({"calificado"})
    return PoliticaWhatsApp(motivos=motivos, enlace=_enlace_whatsapp_ventas)


def _cargar_modelo_audio(ajustes: Ajustes) -> ClasificadorHMM | None:
    if not ajustes.asistente_audio_modelo_ruta:
        return None
    ruta = Path(ajustes.asistente_audio_modelo_ruta)
    if not ruta.is_file():
        log.warning("ASISTENTE_AUDIO_MODELO_RUTA inexistente: %s", ruta)
        return None
    datos = json.loads(ruta.read_text(encoding="utf-8"))
    return ClasificadorHMM.desde_dict(datos["modelo"])


def _adaptar_registrador(caso: RegistrarCotizacionUseCase) -> RegistradorCotizacion:
    def registrar(datos: Mapping[str, str], ip: str) -> ResultadoCotizacionExterna:
        res = caso.execute(
            Entrada(datos=datos, ip=ip, tiempo_relleno_ms=5000, canal_entrada="asistente")
        )
        return ResultadoCotizacionExterna(
            ok=res.ok, codigo=res.codigo, id=res.id, errores=res.errores
        )

    return registrar


def espejo_formulario_chatwoot(ajustes: Ajustes) -> Callable[[Registro], None] | None:
    chatwoot = _construir_chatwoot(ajustes)
    if chatwoot is None:
        return None

    def espejar(registro: Registro) -> None:
        if registro.canal_entrada != "formulario":
            return
        sesion_id = f"form-{registro.id}"
        chatwoot.actualizar_contacto(
            sesion_id,
            nombre=registro.cotizacion.nombre,
            email=registro.cotizacion.email,
            celular=registro.cotizacion.celular,
            atributos={
                "canal_entrada": "formulario",
                "cotizacion_id": registro.id,
                "empresa": registro.cotizacion.empresa,
            },
        )
        chatwoot.enviar_mensaje(
            sesion_id,
            f"Nueva cotización web #{registro.id} ({len(registro.cotizacion.bolsas)} ítem/s)",
            tipo="incoming",
        )

    return espejar


def _registrar_lead(
    conversaciones: RepositorioConversacionesSQLite,
    cotizador: CotizadorConFuentePrecios,
    reloj: RelojGateway,
    registrar_cotizacion: RegistrarCotizacionUseCase | None,
) -> RegistrarLeadAsistenteUseCase | None:
    if registrar_cotizacion is None:
        return None
    return RegistrarLeadAsistenteUseCase(
        conversaciones, cotizador, reloj, _adaptar_registrador(registrar_cotizacion)
    )


class TurnosBotMedidosSQLite(TurnosBotSQLite):
    """Suma a la duración del turno lo que se esperó al mensaje anterior de la conversación."""

    def tomar_conversacion(self, remota_id: str, dueno: str, espera_seg: float = 0) -> bool:
        tomar = super().tomar_conversacion
        return medir("espera", lambda: tomar(remota_id, dueno, espera_seg))


def _estado_compartido_bot(ruta: Path) -> EstadoCompartidoBotController:
    """Estado, contadores y turnos del Agent Bot en SQLite, compartidos entre procesos (T9a)."""
    return EstadoCompartidoBotController(
        EstadosBotSobreAlmacenController(AlmacenEstadosBotSQLite(ruta)),
        ContadoresController(ContadoresSQLite(ruta)),
        TurnosBotMedidosSQLite(ruta),
    )


def _construir_clasificador_ngrams(ajustes: Ajustes) -> ClasificadorNGrams | None:
    if not ajustes.asistente_ngrams_habilitado:
        return None
    return ClasificadorNGrams.entrenar(cargar_intenciones(), n=1, k_suavizado=0.2)


def _construir_conversar(
    ajustes: Ajustes,
    conversaciones: ConversacionesRepository,
    cotizador: CotizadorDePedidoGateway,
    reloj: RelojGateway,
    catalogo: Catalogo,
) -> Conversar:
    return Conversar(
        conversaciones,
        cotizador,
        reloj,
        catalogo=catalogo,
        faq=cargar_faq(),
        usar_segmentacion=ajustes.asistente_segmentacion_habilitada,
        usar_dcg=ajustes.asistente_dcg_habilitado,
        clasificador_ngrams=_construir_clasificador_ngrams(ajustes),
        umbral_ngrams=ajustes.asistente_ngrams_umbral,
        regla=_regla_califica(ajustes),
    )


def _textos_vigentes(ajustes: Ajustes) -> dict[str, str]:
    textos = cargar_textos()
    if _regla_califica(ajustes) is not None:  # nadie contesta después: sin esa promesa
        textos |= {clave: textos[f"califica_{clave}"] for clave in ("faq_logo", "faq_plazos")}
    url = ajustes.asistente_url_sitio.rstrip("/")
    textos["formulario"] = textos["formulario"].replace("{url}", f"{url}/#cotizar") if url else ""
    return textos


def aviso_del_chat(ajustes: Ajustes) -> dict[str, str]:
    """El aviso de privacidad del panel. Solo con el recorrido que califica encendido."""
    if _regla_califica(ajustes) is None:
        return {}
    return {"aviso_chat": cargar_textos()["aviso_chat"]}


def _construir_caso_logo(
    ajustes: Ajustes,
) -> tuple[PrevisualizarLogoUseCase | None, ConfigFlexografia | None]:
    if not ajustes.asistente_vista_previa_logo_habilitada:
        return None, None
    config_flexo = cargar_flexografia()
    return PrevisualizarLogoUseCase(ImagenFlexoEnMemoriaGateway(), config_flexo), config_flexo


def router_asistente(
    ajustes: Ajustes,
    repo: CotizacionesRepository,
    reloj: RelojGateway,
    precios: FuentePreciosGateway,
    catalogo: Catalogo,
    hash_ip: Callable[[str], str],
    verificador: TurnstileGateway | None,
    ip_config: IpConfig,
    registrar_cotizacion: RegistrarCotizacionUseCase | None = None,
) -> APIRouter:
    conversaciones = RepositorioConversacionesSQLite(
        ajustes.ruta_base_datos, lambda momento: sumar_meses(momento, PLAZO_ASISTENTE_MESES)
    )
    cotizador = CotizadorConFuentePrecios(precios, catalogo)
    # Modo conservador (#314) por defecto; opt-in vía ASISTENTE_NGRAMS_HABILITADO=true.
    conversar = _construir_conversar(ajustes, conversaciones, cotizador, reloj, catalogo)

    def extraer_ip(request: Request) -> str:
        return ip_del_cliente(
            request.client.host if request.client else "",
            request.headers.get("x-forwarded-for"),
            ip_config.confiar_proxy,
            ip_config.proxies,
        )

    def admitir(request: Request, token: str) -> int | None:
        ip = extraer_ip(request)
        ahora = reloj.ahora()
        clave = hash_ip(clave_de_limite(ip)) + CLAVE_ASISTENTE
        intentos = repo.registrar_intento_y_contar(clave, ahora, ahora - VENTANA_LIMITE)
        if intentos > ajustes.limite_conversaciones_hora:
            log.warning("asistente: límite de conversaciones por hora superado")
            return 429
        if verificador is not None and verificador.verificar(token, ip) == "invalido":
            return 422
        return None

    modelo_audio = _cargar_modelo_audio(ajustes)
    caso_logo, config_flexo = _construir_caso_logo(ajustes)
    ruta = ajustes.ruta_base_datos
    return crear_router_asistente(
        conversar,
        admitir,
        _textos_vigentes(ajustes),
        chatwoot=_construir_chatwoot(ajustes, EstadoChatwootSQLite(ruta)),
        secreto_webhook=ajustes.chatwoot_webhook_secret.get_secret_value(),
        audio_habilitado=modelo_audio is not None,
        modelo_audio=modelo_audio,
        umbral_audio=ajustes.asistente_audio_umbral_confianza,
        registrar_lead=_registrar_lead(conversaciones, cotizador, reloj, registrar_cotizacion),
        extraer_ip=extraer_ip,
        agente_bot=_construir_agente_bot(ajustes),
        secreto_agent_bot=ajustes.chatwoot_agent_bot_secret.get_secret_value(),
        metricas_token=ajustes.asistente_metricas_token.get_secret_value(),
        politica=_politica_whatsapp(ajustes),
        compartido=_estado_compartido_bot(ruta),
        caso_logo=caso_logo,
        config_flexo=config_flexo,
    )
