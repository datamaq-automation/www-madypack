# SPDX-License-Identifier: AGPL-3.0-or-later
"""Servicios de cotizaciones: reglas, cálculos y funciones del dominio."""

from __future__ import annotations

import calendar
import ipaddress
from collections.abc import Mapping
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal

from domain.cotizaciones.value_objects import (
    _BUSCADORES_REFERRER,
    _CONTROL,
    _GCLID_VALIDO,
    _GOOGLE,
    _REDES_REFERRER,
    BUSCADORES,
    FUENTE_DIRECTA,
    FUENTES_DIRECTAS,
    GOOGLE_FUENTES,
    IA_DOMINIOS,
    LARGO_CAMPANA,
    LARGO_FUENTE,
    LARGO_GCLID,
    LARGO_MEDIO,
    LARGO_PAGINA,
    MEDIOS_PAGO,
    MEDIOS_PAGO_GOOGLE,
    META_FUENTES,
    PATRON_TOKEN,
    PLAZO_DATOS_MESES,
    PLAZO_IP,
    Atribucion,
    Widget,
)


def _es_o_subdominio(host: str, dominio: str) -> bool:
    return host == dominio or host.endswith("." + dominio)


def normalizar_referrer(host: str) -> tuple[str, str]:
    """(fuente, medio) de un sitio de referencia crudo. Sin `www.`; buscadores conocidos como
    medio `organic`, redes (incluye `l.`, `lm.`, `m.`) como `social` y chats de IA como `ia`.
    Lo desconocido queda como el host y sin medio. Las fuentes salen en las listas de `canales`,
    así el canal no cambia."""
    limpio = _CONTROL.sub("", (host or "").strip().lower()).rstrip(".")
    limpio = limpio.removeprefix("www.")
    if any(_es_o_subdominio(limpio, d) for d in IA_DOMINIOS):
        return limpio, "ia"
    if _GOOGLE.fullmatch(limpio):
        return "google", "organic"
    for dominio, nombre in _BUSCADORES_REFERRER.items():
        if _es_o_subdominio(limpio, dominio):
            return nombre, "organic"
    for dominio, nombre in _REDES_REFERRER.items():
        if _es_o_subdominio(limpio, dominio):
            return nombre, "social"
    return limpio, ""


def _texto(valor: str | None, largo: int) -> str:
    limpio = _CONTROL.sub("", (valor or "").strip())
    return limpio[:largo]


def atribucion_desde(datos: Mapping[str, str]) -> Atribucion:
    """Arma el origen desde los campos que manda el formulario:
    `utm_source`, `utm_medium`, `utm_campaign`, `gclid`, `pagina_entrada` y `referrer` (solo el
    nombre del sitio de referencia, sin ruta ni parámetros).

    Fuente: `utm_source`; si no llegó, el sitio de referencia normalizado (con su medio, si no
    llegó `utm_medium`); si tampoco, `directo`."""
    utm_source = _texto(datos.get("utm_source"), LARGO_FUENTE)
    referrer = _texto(datos.get("referrer"), LARGO_FUENTE)
    medio_referrer = ""
    if utm_source:
        fuente = utm_source
    elif referrer:
        fuente, medio_referrer = normalizar_referrer(referrer)
    else:
        fuente = FUENTE_DIRECTA
    gclid = _GCLID_VALIDO.sub("", (datos.get("gclid") or "").strip())[:LARGO_GCLID]
    return Atribucion(
        fuente=fuente,
        medio=_texto(datos.get("utm_medium"), LARGO_MEDIO) or medio_referrer,
        campana=_texto(datos.get("utm_campaign"), LARGO_CAMPANA),
        pagina_entrada=_texto(datos.get("pagina_entrada"), LARGO_PAGINA),
        gclid=gclid,
    )


def _normalizar(valor: str) -> str:
    limpio = (valor or "").strip().lower().rstrip(".")
    return "" if limpio == "(none)" else limpio


def _es_ia(fuente: str) -> bool:
    return any(fuente == d or fuente.endswith("." + d) for d in IA_DOMINIOS)


def _canal_pago(f: str, m: str, gclid: str) -> str | None:
    if (gclid or "").strip():
        return "google_ads"
    if f in META_FUENTES:
        return "meta"
    if _es_ia(f):
        return "ia"
    if f in GOOGLE_FUENTES and m in MEDIOS_PAGO_GOOGLE:
        return "google_ads"
    return None


def _canal_no_pago(f: str, m: str) -> str:
    if m == "organic" or (f in BUSCADORES and m not in MEDIOS_PAGO):
        return "organico"
    if f in FUENTES_DIRECTAS:
        return "directo"
    return "otro"


def canal_de(fuente: str, medio: str, gclid: str) -> str:
    """Canal de una cotización según su fuente, medio y clic de Google Ads."""
    f = _normalizar(fuente)
    m = _normalizar(medio)
    return _canal_pago(f, m, gclid) or _canal_no_pago(f, m)


def clave_de_limite(ip: str) -> str:
    texto = (ip or "").strip()
    try:
        direccion = ipaddress.ip_address(texto)
    except ValueError:
        return ip
    if direccion.version == 6:
        if direccion.ipv4_mapped is not None:
            return str(direccion.ipv4_mapped)
        return str(ipaddress.ip_network(f"{direccion}/64", strict=False))
    return str(direccion)


def sumar_meses(momento: datetime, meses: int) -> datetime:
    """`momento` más `meses` calendario (negativos, restar). Si el día no existe en el mes destino,
    cae al último día del mes. Siempre devuelve un datetime con zona UTC."""
    total = momento.year * 12 + (momento.month - 1) + meses
    anio, mes_base = divmod(total, 12)
    mes = mes_base + 1
    dia = min(momento.day, calendar.monthrange(anio, mes)[1])
    base = momento if momento.tzinfo is not None else momento.replace(tzinfo=UTC)
    return base.astimezone(UTC).replace(year=anio, month=mes, day=dia)


def vencimientos(creada_en: datetime, meses: int = PLAZO_DATOS_MESES) -> tuple[datetime, datetime]:
    """(vence_datos, vence_ip) para una cotización creada en `creada_en`. Sin zona, se toma UTC.
    `meses` es el plazo de los datos personales (RETENCION_COTIZACIONES_MESES)."""
    utc = creada_en.replace(tzinfo=UTC) if creada_en.tzinfo is None else creada_en.astimezone(UTC)
    return sumar_meses(utc, meses), utc + PLAZO_IP


def redondear_a_centena(monto: Decimal) -> Decimal:
    """Redondea al múltiplo de 100 más cercano; en el medio, hacia arriba."""
    return (monto / 100).quantize(Decimal(1), rounding=ROUND_HALF_UP) * 100


def es_precio_utilizable(precio: Decimal) -> bool:
    """R11: un precio unitario se muestra solo si es finito, positivo y con como mucho centavos."""
    return precio.is_finite() and precio > 0 and precio == precio.quantize(Decimal("0.01"))


def widget_del_sitio(asistido: bool, url: str, token: str) -> tuple[Widget | None, str | None]:
    """El widget a montar, o (None, motivo) si no se monta. En modo directo: (None, None)."""
    if not asistido:
        return None, None
    if not url:
        return None, "CHATWOOT_URL está vacío: el widget no se monta"
    if not token:
        return None, "CHATWOOT_TOKEN está vacío: el widget no se monta"
    if not PATRON_TOKEN.match(token):
        return None, "CHATWOOT_TOKEN tiene caracteres no válidos: el widget no se monta"
    return Widget(url=url.rstrip("/"), token=token), None


def configuracion_publica(widget: Widget | None) -> dict[str, object]:
    """Lo que devuelve /api/configuracion: solo la URL del widget, nunca el token."""
    return {"widget": None if widget is None else {"url": widget.url}}
