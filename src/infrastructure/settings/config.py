# SPDX-License-Identifier: AGPL-3.0-or-later
# src/infrastructure/settings/config.py
"""Configuración por variables de entorno. Ver .env.example."""

from __future__ import annotations

import ipaddress
import os
import re
from collections.abc import Mapping
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, ValidationInfo, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from src.domain.cotizaciones.services import ModoCta, modo_cta_desde_es_whatsapp
from src.domain.cotizaciones.value_objects import es_email

# src/infrastructure/settings/config.py -> raíz del repo
RAIZ_REPO = Path(__file__).resolve().parents[3]
RUTA_ENV = RAIZ_REPO


def _https_o_loopback(valor: str, variable: str) -> str:
    """https, o http solo hacia loopback: el token de xubio viaja como Bearer."""
    if not valor:
        return valor
    mensaje = (
        f"{variable} debe ser https, o http hacia loopback (127.0.0.1 o ::1), "
        "sin usuario ni contraseña en la URL"
    )
    try:
        partes = urlsplit(valor)
        host = partes.hostname or ""
        partes.port  # noqa: B018  (valida el puerto: lanza ValueError si es inválido)
    except ValueError:
        raise ValueError(mensaje) from None
    if not host or partes.username is not None or partes.password is not None:
        raise ValueError(mensaje)
    if partes.scheme == "https":
        return valor
    if partes.scheme == "http":
        try:
            if ipaddress.ip_address(host).is_loopback:
                return valor
        except ValueError:
            pass
    raise ValueError(mensaje)


# Nombres separados por puntos: descarta los marcadores sin completar de los ejemplos.
_HOST_COMPLETO = re.compile(r"[\w-]+(\.[\w-]+)+")


def _https_completa(valor: str) -> str:
    """La dirección del sitio se le muestra al público: un enlace roto no puede pasar."""
    if not valor:
        return valor
    mensaje = (
        "ASISTENTE_URL_SITIO debe ser una dirección https completa, como https://www.ejemplo.com, "
        "sin usuario, consulta ni #. Vacía, no se ofrece el formulario"
    )
    try:
        partes = urlsplit(valor)
        partes.port  # noqa: B018  (valida el puerto: lanza ValueError si es inválido)
    except ValueError:
        raise ValueError(mensaje) from None
    sobra = partes.username or partes.password or partes.query or partes.fragment
    completa = _HOST_COMPLETO.fullmatch(partes.hostname or "") is not None
    if partes.scheme != "https" or not completa or sobra or any(c.isspace() for c in valor):
        raise ValueError(mensaje)
    return valor


class AjustesSeguimiento(BaseSettings):
    # Página «Ya respondí». Vacío: apagado.
    seguimiento_secreto: SecretStr = SecretStr("")
    # Recordatorio interno. Vacío: apagado. Las consultas anteriores a esta fecha no cuentan.
    recordatorio_desde: str = ""
    recordatorio_dias_habiles: int = Field(default=1, ge=1, le=30)
    # Fechas AAAA-MM-DD separadas por comas.
    recordatorio_feriados: str = ""
    recordatorio_tope: int = Field(default=20, ge=1, le=200)

    @field_validator("recordatorio_desde")
    @classmethod
    def _una_fecha(cls, valor: str) -> str:
        if valor.strip():
            date.fromisoformat(valor.strip())
        return valor.strip()

    @field_validator("recordatorio_feriados")
    @classmethod
    def _fechas_validas(cls, valor: str) -> str:
        for texto in valor.split(","):
            if texto.strip():
                date.fromisoformat(texto.strip())
        return valor.strip()

    @property
    def feriados(self) -> frozenset[date]:
        textos = (t.strip() for t in self.recordatorio_feriados.split(","))
        return frozenset(date.fromisoformat(t) for t in textos if t)


class Ajustes(AjustesSeguimiento):
    # hide_input_in_errors: un error de validación no repite el valor recibido (URL con
    # credenciales, claves): un arranque fallido no deja secretos en el log.
    model_config = SettingsConfigDict(
        extra="ignore", case_sensitive=False, hide_input_in_errors=True
    )

    entorno: Literal["dev", "prod"] = "prod"
    servir_frontend: bool | None = None
    ruta_frontend: Path = RAIZ_REPO / "public"
    ruta_static: Path = RAIZ_REPO / "static"
    ruta_base_datos: Path = RAIZ_REPO / "datos" / "madypack.db"

    secreto_ip: SecretStr = SecretStr("")
    # Detrás de Apache (proxy de confianza): leer la IP real de X-Forwarded-For.
    confiar_proxy: bool = False
    # IPs o redes (CIDR) de los proxies de confianza, separadas por comas.
    proxies_confiables: str = "127.0.0.1,::1"
    limite_envios_hora: int = Field(default=5, ge=1)
    tiempo_minimo_ms: int = Field(default=3000, ge=0)
    idempotencia_ventana_seg: int = Field(default=600, ge=1)
    # Plazo de retención de los datos personales de las cotizaciones, en meses (SPEC 14; el dueño
    # confirmó 12 el 26/11/2026). Se fija en cada fila al guardarla.
    # Ver docs/referencia/retencion-plazos.md.
    retencion_cotizaciones_meses: int = Field(default=12, ge=1)
    # Asistente «Cotizá online» (SPEC 20). Se monta automáticamente con ES_WHATSAPP=false.
    limite_conversaciones_hora: int = Field(default=10, ge=1)

    # Modo del CTA del sitio (épica #474, #580; nombre del dueño, 12/12/2026). ES_WHATSAPP,
    # booleano: true (por defecto) = el CTA va a WhatsApp directo; false = el CTA va a Chatwoot
    # (chat widget, «asistido»). Solo «true» o «false» en minúsculas (vacío = ausente = true); otro
    # valor hace fallar el arranque. Debe coincidir con ES_WHATSAPP del instalador (instalar.env).
    es_whatsapp: bool | None = Field(default=None, validation_alias="ES_WHATSAPP")
    # Audio WAV en el asistente: vacío por defecto (solo texto); con ruta válida activa audio.
    asistente_audio_umbral_confianza: float = Field(default=0.65, ge=0.0, le=1.0)
    asistente_audio_modelo_ruta: str = ""
    # Clasificador de intenciones por n-gramas: desactivado por defecto (modo conservador #314).
    asistente_ngrams_habilitado: bool = False
    asistente_ngrams_umbral: float = Field(default=0.60, ge=0.0, le=1.0)
    asistente_segmentacion_habilitada: bool = False
    asistente_dcg_habilitado: bool = False
    asistente_vista_previa_logo_habilitada: bool = False
    # Integración con Chatwoot API: vacíos por defecto (fallback 100 % interno en www-madypack).
    chatwoot_url: str = ""
    chatwoot_inbox_id: str = ""
    # Copiar a la bandeja cada cotización del formulario (datos de contacto incluidos). Apagado por
    # defecto: se enciende a propósito. Solo «true» o «false»; vacío = false.
    chatwoot_copiar_formulario: bool = False
    # Obligatorio si CHATWOOT_URL e CHATWOOT_INBOX_ID están puestos: es el token que va en la URL
    # del webhook (/api/asistente/webhook/chatwoot/<token>). Vacío = la ruta no se monta.
    chatwoot_webhook_secret: SecretStr = SecretStr("")
    # Agent Bot «MadyBot» (T6b). CHATWOOT_AGENT_BOT_SECRET es el «Webhook Secret» del bot (firma
    # de sus webhooks, no va en la URL). CHATWOOT_BOT_TOKEN es su access token (Application API).
    # CHATWOOT_ACCOUNT_ID es el id de la cuenta de Chatwoot. Sin los tres, el endpoint no se monta.
    chatwoot_agent_bot_secret: SecretStr = SecretStr("")
    chatwoot_bot_token: SecretStr = SecretStr("")
    chatwoot_account_id: str = ""
    # Token de la ruta interna /api/asistente/metricas (vacío: no se monta).
    asistente_metricas_token: SecretStr = SecretStr("")
    # Motivos de derivación que dan el enlace de WhatsApp de ventas (lista separada por comas).
    # Los demás motivos derivan al proveedor tercerizado, sin enlace. El dueño decide la lista.
    asistente_motivos_whatsapp: str = (
        "precio_con_datos,fuera_de_catalogo,sin_precio,no_entiende,pedido_cliente"
    )

    # Horas sin actividad tras las que una conversación del chat deja de atenderse. No borra nada.
    asistente_vigencia_horas: int = Field(default=24, ge=1)

    # Recorrido que califica el pedido y da el WhatsApp de ventas, sin contacto ni precio. Apagado.
    # Requiere el Agent Bot; con él, los motivos de arriba no se usan.
    asistente_califica_habilitado: bool = False
    asistente_califica_minimo: int = Field(default=1000, ge=1)
    asistente_califica_solo_catalogo: bool = True
    # Dirección del sitio para el enlace al formulario de ese recorrido. Vacía: no se ofrece.
    asistente_url_sitio: str = "https://madypack.com.ar"

    # Ruta que recibe los informes de la CSP (#50). Apagada. Con ella encendida, la versión se
    # instala con MADY_CSP_INFORMES=true para que la política diga a dónde mandarlos.
    csp_informes_habilitado: bool = False
    csp_informes_db: str = ""  # vacío: csp-informes.db junto a la base

    mail_habilitado: bool = False
    mail_confirmacion: bool = False  # la confirmación al cliente se enciende a propósito
    mail_remitente: str = ""
    mail_destino: str = ""
    mail_respuestas: str = ""
    smtp_host: str = ""
    smtp_puerto: int = 587
    smtp_usuario: str = ""
    smtp_contrasena: SecretStr = SecretStr("")
    smtp_starttls: bool = True

    # Precios desde xubio-api (SPEC 09). Sin URL y token: SinPreciosGateway, y el valor queda null.
    xubio_api_url: str = ""
    xubio_api_token: SecretStr = SecretStr("")
    xubio_api_timeout_seg: float = Field(default=2.0, gt=0, le=10)
    # Reseñas de Google (Places API New). Sin clave y lugar, /api/resenas devuelve la lista vacía.
    google_places_api_key: SecretStr = SecretStr("")
    google_place_id: str = ""
    google_places_timeout_seg: float = Field(default=3.0, gt=0, le=10)
    # Verificación anti-robots con Cloudflare Turnstile. Sin secreto, no se exige el token.
    turnstile_secret: SecretStr = SecretStr("")
    turnstile_timeout_seg: float = Field(default=3.0, gt=0, le=10)
    # Tope por hora y por IP de quien envía sin token (sin JavaScript), con Turnstile activo.
    limite_envios_hora_sin_verificacion: int = Field(default=2, ge=1)

    consentimiento_version: str = "sin-definir"
    origen_cotizaciones: str = "sin-marcar"
    # Alícuota de IVA: parámetro, no literal del código. Por defecto, 21 % (decisión del dueño,
    # 29/11/2026); el contador lo confirma y se cambia con la variable de entorno si hace falta.
    alicuota_iva: Decimal | None = Field(default=Decimal("0.21"), ge=0)
    # Commit desplegado. Lo fija run/deploy; si falta se lee el archivo VERSION de la raíz.
    commit: str = ""
    nivel_log: str = "INFO"

    @field_validator("proxies_confiables")
    @classmethod
    def _proxies_validos(cls, valor: str) -> str:
        from src.infrastructure.fastapi.dependencies.ip_cliente import parsear_redes

        try:
            parsear_redes(valor)
        except ValueError as exc:
            raise ValueError(f"PROXIES_CONFIABLES tiene una IP o red inválida: {exc}") from None
        return valor

    @field_validator("chatwoot_url")
    @classmethod
    def _chatwoot_url_segura(cls, valor: str) -> str:
        """La URL del widget es https, o http solo hacia loopback, sin usuario ni contraseña."""
        if not valor:
            return valor
        mensaje = (
            "CHATWOOT_URL debe ser https, o http hacia loopback (127.0.0.1 o ::1), "
            "sin usuario ni contraseña en la URL"
        )
        try:
            partes = urlsplit(valor)
            host = partes.hostname or ""
            partes.port  # noqa: B018  (valida el puerto: lanza ValueError si es inválido)
        except ValueError:
            raise ValueError(mensaje) from None
        if not host or partes.username is not None or partes.password is not None:
            raise ValueError(mensaje)
        if partes.scheme == "https":
            return valor
        if partes.scheme == "http":
            try:
                if ipaddress.ip_address(host).is_loopback:
                    return valor
            except ValueError:
                pass
        raise ValueError(mensaje)

    @field_validator("xubio_api_url", "asistente_url_sitio")
    @classmethod
    def _url_segura(cls, valor: str, info: ValidationInfo) -> str:
        if info.field_name == "asistente_url_sitio":
            return _https_completa(valor)
        return _https_o_loopback(valor, str(info.field_name).upper())

    @property
    def ruta_csp_informes(self) -> Path:
        if self.csp_informes_db:
            return Path(self.csp_informes_db)
        return Path(self.ruta_base_datos).with_name("csp-informes.db")

    @field_validator("chatwoot_copiar_formulario", mode="before")
    @classmethod
    def _copiar_formulario_solo_true_o_false(cls, valor: object) -> object:
        """Solo «true» y «false» (o un booleano); vacío es false. Nada de 1 ni yes."""
        if isinstance(valor, bool):
            return valor
        if valor in ("", "false"):
            return False
        if valor == "true":
            return True
        raise ValueError("CHATWOOT_COPIAR_FORMULARIO debe ser true o false")

    @field_validator("es_whatsapp", mode="before")
    @classmethod
    def _es_whatsapp_solo_true_o_false(cls, valor: object) -> object:
        """Solo «true» y «false» (o un booleano); vacío es ausente (true). Nada de 1 ni yes."""
        if valor is None or isinstance(valor, bool):
            return valor
        if valor == "":
            return None
        if valor == "false":
            return False
        if valor == "true":
            return True
        raise ValueError("ES_WHATSAPP debe ser true o false")

    @property
    def modo_cta(self) -> ModoCta:
        """Modo de CTA de dominio traducido desde ES_WHATSAPP."""
        return modo_cta_desde_es_whatsapp(self.es_whatsapp)

    @property
    def cta_asistido(self) -> bool:
        """True si el CTA va a Chatwoot (ES_WHATSAPP=false). Ausente o true: WhatsApp directo."""
        return self.modo_cta.es_asistido

    @field_validator("servir_frontend", mode="before")
    @classmethod
    def _vacio_es_por_defecto(cls, valor: object) -> object:
        """SERVIR_FRONTEND= (vacío, como en .env.example) significa 'usar el default'."""
        return None if valor == "" else valor

    @property
    def sirve_frontend(self) -> bool:
        """Por defecto solo en dev. En prod lo sirve Apache."""
        if self.servir_frontend is None:
            return self.entorno == "dev"
        return self.servir_frontend

    @model_validator(mode="after")
    def _validar_coherencia(self) -> Ajustes:
        if self.entorno == "prod" and not self.secreto_ip.get_secret_value():
            raise ValueError("SECRETO_IP es obligatorio en ENTORNO=prod")
        if bool(self.xubio_api_url) != bool(self.xubio_api_token.get_secret_value()):
            raise ValueError(
                "XUBIO_API_URL y XUBIO_API_TOKEN van juntas: definir las dos o ninguna"
            )
        if bool(self.google_place_id) != bool(self.google_places_api_key.get_secret_value()):
            raise ValueError(
                "GOOGLE_PLACES_API_KEY y GOOGLE_PLACE_ID van juntas: definir las dos o ninguna"
            )
        if self.mail_habilitado:
            faltan = [
                nombre
                for nombre, valor in (
                    ("SMTP_HOST", self.smtp_host),
                    ("MAIL_REMITENTE", self.mail_remitente),
                    ("MAIL_DESTINO", self.mail_destino),
                )
                if not valor
            ]
            if faltan:
                raise ValueError(f"MAIL_HABILITADO=true requiere: {', '.join(faltan)}")
            if not es_email(self.mail_destino):
                raise ValueError(
                    "MAIL_DESTINO tiene que ser una sola dirección, sin nombre ni comas"
                )
        return self


def cargar_ajustes(archivo_env: Path | None = None) -> Ajustes:
    """Lee el entorno y, si existe, .env (o el archivo indicado)."""
    ruta = RUTA_ENV / ".env" if archivo_env is None else archivo_env
    return Ajustes(_env_file=ruta)  # type: ignore[call-arg]


def entorno_actual() -> Mapping[str, str]:
    """Acceso centralizado al mapa de variables de entorno del proceso."""
    return os.environ


def leer_variable_entorno(nombre: str, por_defecto: str | None = None) -> str | None:
    """Lee una variable de entorno puntual desde el módulo central de configuración."""
    return os.environ.get(nombre, por_defecto)
