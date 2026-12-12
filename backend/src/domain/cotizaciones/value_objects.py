# SPDX-License-Identifier: AGPL-3.0-or-later
"""Objetos de valor de cotizaciones: datos inmutables, enumeraciones y constantes."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal
from enum import Enum
from typing import Any, Final

from domain.catalogo.value_objects import (
    Cantidad,
    Combinacion,
    Medida,
)

LARGO_FUENTE: Final = 100

LARGO_MEDIO: Final = 100

LARGO_CAMPANA: Final = 200

LARGO_PAGINA: Final = 300

LARGO_GCLID: Final = 200

# Caracteres de control fuera; el resto se guarda tal cual.
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")

# Google Ads usa solo letras, números, guion y guion bajo en el gclid.
_GCLID_VALIDO = re.compile(r"[^A-Za-z0-9_-]")

FUENTE_DIRECTA: Final = "directo"

_GOOGLE = re.compile(r"google\.[a-z]{2,3}(\.[a-z]{2})?")

_BUSCADORES_REFERRER: Final = {
    "bing.com": "bing",
    "duckduckgo.com": "duckduckgo",
    "yahoo.com": "yahoo",
    "ecosia.org": "ecosia",
}

_REDES_REFERRER: Final = {"facebook.com": "facebook", "instagram.com": "instagram"}


@dataclass(frozen=True, slots=True)
class Atribucion:
    fuente: str = ""
    medio: str = ""
    campana: str = ""
    pagina_entrada: str = ""
    gclid: str = ""


BASE_SEGUNDOS = 60

TOPE_SEGUNDOS = 6 * 3600

INTENTOS_MAXIMOS = 8


class Estado(Enum):
    PENDIENTE = "pendiente"
    CONFIRMADO = "confirmado"
    FALLIDO = "fallido"  # agotados los intentos: requiere atención


@dataclass(frozen=True, slots=True)
class Entrada:
    clave_externa: str
    tipo: str  # p. ej. "presupuesto" o "cliente"
    huella: str
    cuerpo: dict[str, Any] | None  # None una vez confirmada (se purga)
    estado: Estado
    intentos: int
    proximo: datetime
    creada_en: datetime
    ultimo_error: str = ""  # tipo de error, sin datos
    referencia_externa: str | None = None
    alerta: bool = False


CANALES: Final[tuple[str, ...]] = ("google_ads", "meta", "ia", "organico", "directo", "otro")

META_FUENTES: Final = frozenset(
    {
        "facebook",
        "instagram",
        "fb",
        "ig",
        "meta",
        "l.facebook.com",
        "l.instagram.com",
        "m.facebook.com",
    }
)

IA_DOMINIOS: Final[tuple[str, ...]] = (
    "chatgpt.com",
    "chat.openai.com",
    "openai.com",
    "perplexity.ai",
    "gemini.google.com",
    "copilot.microsoft.com",
    "claude.ai",
    "you.com",
    "phind.com",
)

GOOGLE_FUENTES: Final = frozenset({"google", "google.com", "www.google.com"})

BUSCADORES: Final = frozenset(
    {
        "google",
        "google.com",
        "bing",
        "bing.com",
        "duckduckgo",
        "duckduckgo.com",
        "yahoo",
        "search.yahoo.com",
        "ecosia",
        "ecosia.org",
        "brave",
        "brave.com",
    }
)

MEDIOS_PAGO_GOOGLE: Final = frozenset({"cpc", "ppc", "paid", "paidsearch", "paid_search"})

MEDIOS_PAGO: Final = MEDIOS_PAGO_GOOGLE | frozenset({"paid_social", "display"})

FUENTES_DIRECTAS: Final = frozenset({"", "directo", "(direct)"})

_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

_LARGO_EMAIL = 160

# Mensaje libre de «Escribinos» (SPEC 20). Más largo que los comentarios del formulario: es todo
# lo que la persona cuenta.
LARGO_MENSAJE_CONSULTA = 2000

LARGO_TIPO_BOLSA = 120

LARGO_CANTIDAD_APROX = 40


@dataclass(frozen=True, slots=True)
class LineaBolsa:
    """Un tipo de bolsa del pedido. Las opciones son optativas; la cantidad, no."""

    papel: str
    manija: str
    medida: str
    logo: str
    cantidad: int


VERSION_ESQUEMA: Final = 9

# Canal de entrada (v8, SPEC 20). Mismos valores que `application.modelos.CANALES_ENTRADA`; se
# repiten acá porque `domain/` no importa de `application/`. Siempre aparecen, aunque valgan 0.
CANALES_ENTRADA: Final[tuple[str, ...]] = ("formulario", "correo", "asistente")

# Seguimiento comercial (v7, ISO 9001). Mismos estados que `application.modelos`; se repiten acá
# porque `domain/` no importa de `application/`. Siempre aparecen en el archivo, aunque valgan 0.
ESTADOS_COMERCIALES: Final[tuple[str, ...]] = (
    "nueva",
    "contactada",
    "cotizada",
    "ganada",
    "perdida",
)

HORAS_SIN_RESPONDER_POR_DEFECTO: Final = 24

# Motivos de rechazo de un envío (v4; `minimo` desde v5, `verificacion*` desde v6). Siempre
# aparecen en el archivo, aunque valgan 0.
# Sin datos personales: solo cuántos, por día y motivo.
MOTIVOS_RECHAZO: Final[tuple[str, ...]] = (
    "honeypot",
    "rapido",
    "limite",
    "minimo",
    "verificacion",
    "verificacion_no_disponible",
)

# Estados del mail (estado_mail). Siempre aparecen en el archivo, aunque su conteo sea 0.
ESTADOS_MAIL: Final[tuple[str, ...]] = ("pendiente", "enviado")

# Día de negocio: Argentina, sin horario de verano desde 2009.
ZONA_NEGOCIO: Final = timezone(timedelta(hours=-3))

Fila = tuple[str, str] | tuple[str, str, Decimal | None]

# (canal de atribución, papel, manija, medida, unidades) de una línea de bolsa del día (v9).
LineaDeBolsa = tuple[str, str, str, str, int]

DIMENSIONES_BOLSA: Final[tuple[str, ...]] = ("papel", "manija", "medida")


@dataclass(frozen=True, slots=True)
class Seguimiento:
    """Lo que el export necesita del seguimiento de una cotización. Sin datos personales."""

    estado: str
    creada_en: datetime
    primera_respuesta_en: datetime | None = None


CENTAVO = Decimal("0.01")


@dataclass(frozen=True, slots=True)
class DesgloseIva:
    """Neto, alícuota, IVA y total como campos separados. None = dato pendiente."""

    neto: Decimal | None
    alicuota: Decimal | None
    iva: Decimal | None
    total: Decimal | None

    @classmethod
    def desde_neto(cls, neto: Decimal | None, alicuota: Decimal | None) -> DesgloseIva:
        if neto is None:
            return cls(neto=None, alicuota=alicuota, iva=None, total=None)
        if neto < 0:
            raise ValueError("el neto no puede ser negativo")
        if alicuota is None:
            return cls(neto=neto, alicuota=None, iva=None, total=None)
        if alicuota < 0:
            raise ValueError("la alícuota no puede ser negativa")
        iva = (neto * alicuota).quantize(CENTAVO, rounding=ROUND_HALF_UP)
        return cls(neto=neto, alicuota=alicuota, iva=iva, total=neto + iva)


BASE_PUBLICA: Final = "https://madypack.com.ar"

# Rutas públicas que existen hoy en el frontend. Cada página nueva se agrega acá.
RUTAS_PUBLICAS: Final[tuple[str, ...]] = (
    "/",
    "/politica-de-privacidad.html",
)

# Política A (decidida por el dueño el 07/11/2026): con INDEXABLE=true se permiten los bots de
# búsqueda y de respuesta de IA, y se bloquean los de entrenamiento. Google y Bing también entran
# por "User-agent: *". Fuentes oficiales: developers.openai.com/api/docs/bots,
# support.claude.com/en/articles/8896518, docs.perplexity.ai/docs/resources/perplexity-crawlers,
# developers.google.com/crawling/docs/crawlers-fetchers/google-common-crawlers,
# support.apple.com/en-us/119829, developer.amazon.com/amazonbot, commoncrawl.org/ccbot.
BOTS_PERMITIDOS: Final[tuple[str, ...]] = (
    "OAI-SearchBot",
    "ChatGPT-User",
    "PerplexityBot",
    "Perplexity-User",
    "Claude-SearchBot",
    "Claude-User",
    "Amzn-SearchBot",
    "meta-externalagent",
    "Amazonbot",
    "Applebot",
    "Googlebot",
    "Bingbot",
)

# Bots que se bloquean con INDEXABLE=true: entrenamiento de modelos, y el rastreador de Common Crawl
# (sus datos alimentan entrenamiento). Los buscadores comerciales (Baiduspider, SemrushBot-SWA,
# AwarioSmartBot, AwarioRssBot, GoogleOther) quedan fuera: entran por "User-agent: *".
BOTS_BLOQUEADOS: Final[tuple[str, ...]] = (
    "GPTBot",
    "ClaudeBot",
    "MistralAI-Training",
    "Google-Extended",
    "Applebot-Extended",
    "CCBot",
    "Bytespider",
    "Diffbot",
    "magpie-crawler",
    "KimiBot",
    "Google-CloudVertexBot",
    "ICC-Crawler",
)

# El frontend se publica como lo entrega El Maizal, sin marcas: el generador ajusta estas líneas.
META_NOINDEX: Final = '<meta name="robots" content="noindex, nofollow">'

META_INDEX: Final = '<meta name="robots" content="index, follow">'

HEADER_NOINDEX: Final = 'Header always set X-Robots-Tag "noindex, nofollow"'

_FECHA: Final = re.compile(r"\d{4}-\d{2}-\d{2}")


@dataclass(frozen=True, slots=True)
class Redireccion:
    origen: str
    destino: str
    codigo: int = 301


_PRODUCTOS_CATALOGO: Final[tuple[str, ...]] = (
    "/productos/bolsa-de-papel-16x10x24/",
    "/productos/bolsa-de-papel-12x08x19-marron-100gr/",
    "/productos/bolsa-de-papel-26x12x36-marron-100gr/",
    "/productos/bolsa-de-papel-30x12x41-marron-100gr/",
    "/productos/bolsa-de-papel-12x08x19-blancas-100gr/",
    "/productos/bolsa-de-papel-22x10x30-blancas-80-gr/",
    "/productos/bolsa-de-papel-28-x-12-x-41-marron-80gr/",
    "/productos/bolsa-de-papel-22x10x30-marron100gr/",
    "/productos/1833/",
    "/product-category/bolsas-papel/",
)

REDIRECCIONES_301: Final[tuple[Redireccion, ...]] = (
    Redireccion("/site/quienes-somos/", "/"),
    Redireccion("/quienes-somos/", "/"),
    Redireccion("/contacto/", "/#contacto"),
    Redireccion("/cotizacion/", "/#cotizar"),
    Redireccion("/politica-de-privacidad/", "/politica-de-privacidad.html"),
    Redireccion("/productos/", "/#catalogo"),
    Redireccion("/productos/servicio-de-confeccion-de-bolsas-de-papel/", "/#cotizar"),
    *(Redireccion(origen, "/#catalogo") for origen in _PRODUCTOS_CATALOGO),
)

RUTAS_410: Final[tuple[str, ...]] = (
    "/checkout/",
    "/mi-cuenta/",
    "/agradecimiento/",
    "/gracias/",
    # El sitio ya no vende en línea: estos términos no aplican.
    "/terminos-y-condiciones/",
)

# Prefijos de WordPress sin equivalente: plugins, temas y la API REST. No incluyen
# `/wp-content/uploads/`: es una decisión aparte qué pasa con las imágenes subidas. (Las reglas de
# Apache hoy dan 410 a todo `/wp-content`; este mapa es la parte que ya se decidió.)
PREFIJOS_410: Final[tuple[str, ...]] = (
    "/wp-content/plugins/",
    "/wp-content/themes/",
    "/wp-json/",
)

# El sitio nuevo no tiene PHP (decisión del dueño, 05/11/2026): `/xmlrpc.php`, `/wp-login.php`, el
# viejo `/enviar.php` y cualquier otro `.php` son 410. Sin esta regla, el Apache del panel de
# hosting manda los `.php` a un FastCGI inactivo y responde 503, que los bots convierten en ruido
# de errores 5xx.
EXTENSIONES_410: Final[tuple[str, ...]] = (".php",)

# Páginas propias del sitio nuevo, en las mismas URL que WordPress (no se redirigen).
PAGINAS_PROPIAS: Final[tuple[str, ...]] = ()

# Sin destino todavía: falta contenido. Hoy no queda ninguna.
PENDIENTES: Final[tuple[str, ...]] = ()

MAX_RESENAS = 3


@dataclass(frozen=True, slots=True)
class Resena:
    autor: str
    estrellas: int
    texto: str
    fecha: str


@dataclass(frozen=True, slots=True)
class Resenas:
    promedio: float | None
    total: int
    url: str
    resenas: tuple[Resena, ...]

    @staticmethod
    def vacia() -> Resenas:
        """Sin reseñas: el front sigue sin la sección y deja solo el enlace a Google."""
        return Resenas(promedio=None, total=0, url="", resenas=())


PLAZO_DATOS_MESES = 12

PLAZO_IP = timedelta(days=90)

# Asistente «Cotizá online» (SPEC 20): conversaciones y mensajes no entendidos. Decisión del dueño
# (06/12/2026). No depende de RETENCION_COTIZACIONES_MESES: cambiar uno no cambia el otro.
PLAZO_ASISTENTE_MESES = 12


@dataclass(frozen=True, slots=True)
class LineaPedido:
    """Una línea del pedido: qué bolsa y cuántas unidades."""

    combinacion: Combinacion
    cantidad: Cantidad


@dataclass(frozen=True, slots=True)
class Cotizacion:
    nombre: str
    empresa: str
    email: str
    celular: str
    bolsas: tuple[LineaBolsa, ...]
    comentarios: str
    acepta_promociones: bool

    @property
    def total(self) -> int:
        return sum(linea.cantidad for linea in self.bolsas)

    def lineas_pedido(self) -> tuple[LineaPedido, ...]:
        """Las bolsas como líneas del catálogo. Lanza ValueError si una bolsa no tiene todas sus
        opciones: el formulario las deja optativas, y una combinación incompleta no tiene precio."""
        return tuple(
            LineaPedido(
                Combinacion(linea.papel, linea.manija, Medida(linea.medida), linea.logo),
                Cantidad(linea.cantidad),
            )
            for linea in self.bolsas
        )

    def contenido(self) -> dict[str, object]:
        """Campos normalizados, en orden estable. Sirve para huellas y para plantillas."""
        return {
            "nombre": self.nombre,
            "empresa": self.empresa,
            "email": self.email,
            "celular": self.celular,
            "bolsas": [
                {
                    "papel": linea.papel,
                    "manija": linea.manija,
                    "medida": linea.medida,
                    "logo": linea.logo,
                    "cantidad": linea.cantidad,
                }
                for linea in self.bolsas
            ],
            "comentarios": self.comentarios,
            "acepta_promociones": self.acepta_promociones,
        }


@dataclass(frozen=True, slots=True)
class ValorEstimado:
    """Valor estimado de una conversión: monto en ARS sin IVA, canal y origen del precio."""

    monto: Decimal
    canal: str
    origen: str
    # Versión de la lista de precios con la que se calculó
    # (ver infrastructure.composicion.fuente_costo_mas_margen.version_de).
    # Interna: no sale en ninguna respuesta pública. Vacía si la fuente no la informa.
    version: str = ""

    def __post_init__(self) -> None:
        if self.monto < 0:
            raise ValueError(f"el monto no puede ser negativo: {self.monto}")


PATRON_TOKEN = re.compile(r"^[A-Za-z0-9_-]{8,128}$")


@dataclass(frozen=True, slots=True)
class Widget:
    url: str
    token: str
