# SPDX-License-Identifier: AGPL-3.0-or-later
"""Configuración por variables de entorno. Ver .env.example."""

from __future__ import annotations

import ipaddress
from decimal import Decimal
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from domain.cotizaciones.modo_cta import ModoCta, modo_cta_desde_es_whatsapp

# src/infrastructure/settings/config.py -> raíz del repo
RAIZ_REPO = Path(__file__).resolve().parents[3]
RUTA_ENV = RAIZ_REPO


class Ajustes(BaseSettings):
    # hide_input_in_errors: un error de validación no repite el valor recibido (URL con
    # credenciales, claves): un arranque fallido no deja secretos en el log.
    model_config = SettingsConfigDict(
        extra="ignore", case_sensitive=False, hide_input_in_errors=True
    )

    entorno: Literal["dev", "prod"] = "prod"
    servir_frontend: bool | None = None
    ruta_frontend: Path = RAIZ_REPO / "public"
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
    # confirmó 12 el 26/11/2026). Se fija en cada fila al guardarla. Ver docs/retencion-plazos.md.
    retencion_cotizaciones_meses: int = Field(default=12, ge=1)
    # Asistente «Cotizá online» (SPEC 20). Apagado: no se montan sus rutas. Encenderlo en
    # producción lo decide el dueño (texto público y privacidad pendientes).
    asistente_habilitado: bool = False
    limite_conversaciones_hora: int = Field(default=10, ge=1)

    # Modo del CTA del sitio (épica #474, #580; nombre del dueño, 12/12/2026). ES_WHATSAPP,
    # booleano: true (por defecto) = el CTA va a WhatsApp directo; false = el CTA va a Chatwoot
    # (chat widget, «asistido»). Solo «true» o «false» en minúsculas (vacío = ausente = true); otro
    # valor hace fallar el arranque. Debe coincidir con ES_WHATSAPP del instalador (instalar.env).
    es_whatsapp: bool | None = Field(default=None, validation_alias="ES_WHATSAPP")
    # Los nombres viejos NO se traducen: traducirlos invertiría el valor sin que nadie lo note.
    # Si aparecen en el entorno, el arranque falla y dice cuál es el nombre nuevo.
    cta_nombre_viejo_is: str | None = Field(default=None, validation_alias="IS_CTA_ASISTIDO")
    cta_nombre_viejo_cta: str | None = Field(default=None, validation_alias="CTA_ASISTIDO")
    # CTA_FILTRO se retiró: se declara solo para fallar con un mensaje claro si sigue en el .env
    # (sin esto, la variable se ignoraría y el modo quedaría sin avisar).
    cta_filtro_retirado: str | None = Field(default=None, validation_alias="CTA_FILTRO")
    # Widget de chat (Chatwoot), solo en modo asistido. Sin URL o sin token, no se monta.
    chatwoot_url: str = ""
    chatwoot_token: SecretStr = SecretStr("")
    # Correo con el WhatsApp tras el filtro. Apagado hasta el OK del dueño (es texto público).
    mail_whatsapp_consultas: bool = False

    mail_habilitado: bool = False
    mail_confirmacion: bool = True
    mail_remitente: str = ""
    mail_destino: str = ""
    mail_respuestas: str = ""
    smtp_host: str = ""
    smtp_puerto: int = 587
    smtp_usuario: str = ""
    smtp_contrasena: SecretStr = SecretStr("")
    smtp_starttls: bool = True

    # Precios desde xubio-api (SPEC 09). Sin URL y token: SinPrecios, y el valor queda null.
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
        from infrastructure.fastapi.ip_cliente import parsear_redes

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

    @field_validator("xubio_api_url")
    @classmethod
    def _xubio_url_segura(cls, valor: str) -> str:
        """El token viaja como Bearer: la URL tiene que ser https, o http solo hacia loopback."""
        if not valor:
            return valor
        mensaje = (
            "XUBIO_API_URL debe ser https, o http hacia loopback (127.0.0.1 o ::1), "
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

    @model_validator(mode="after")
    def _cta_nombres_viejos(self) -> Ajustes:
        # Un nombre viejo, aunque esté vacío, hace fallar el arranque: no se traduce, porque
        # traducirlo invertiría el valor sin que nadie lo note (decisión del dueño, 12/12/2026).
        if self.cta_filtro_retirado is not None:
            raise ValueError("CTA_FILTRO se retiró: renombrala a ES_WHATSAPP en el .env")
        for nombre, valor in (
            ("IS_CTA_ASISTIDO", self.cta_nombre_viejo_is),
            ("CTA_ASISTIDO", self.cta_nombre_viejo_cta),
        ):
            if valor is not None:
                raise ValueError(
                    f"{nombre} es el nombre viejo del modo del CTA: renombrala a ES_WHATSAPP "
                    "(true = WhatsApp directo, false = Chatwoot) y revisá su valor"
                )
        return self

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
        return self


def cargar_ajustes(archivo_env: Path | None = None) -> Ajustes:
    """Lee el entorno y, si existe, .env (o el archivo indicado)."""
    ruta = RUTA_ENV / ".env" if archivo_env is None else archivo_env
    return Ajustes(_env_file=ruta)  # type: ignore[call-arg]
