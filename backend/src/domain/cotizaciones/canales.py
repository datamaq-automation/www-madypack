# SPDX-License-Identifier: AGPL-3.0-or-later
"""Canal de cada cotización: orgánico, pauta de Google Ads, Meta, IA, directo u otro.

Una sola regla, en este orden de prioridad (la misma tabla usa mady-hub; ver
docs/canales-ejemplos.json):
1. gclid presente: google_ads.
2. Meta por fuente, aunque el medio sea pago: meta.
3. IA por fuente (utm_source o host de referencia): ia.
4. Google con medio de pago: google_ads.
5. Orgánico: medio organic, o buscador sin medio de pago (incluye google sin medio).
6. Directo: fuente vacía, "directo" o "(direct)".
7. Otro: lo demás (incluye un anuncio de pago de otro buscador).

Funciones puras: sin base de datos ni HTTP. Las listas son constantes para ampliarlas aquí.
"""

from __future__ import annotations

from typing import Final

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


def _normalizar(valor: str) -> str:
    limpio = (valor or "").strip().lower().rstrip(".")
    return "" if limpio == "(none)" else limpio


def _es_ia(fuente: str) -> bool:
    return any(fuente == d or fuente.endswith("." + d) for d in IA_DOMINIOS)


def canal_de(fuente: str, medio: str, gclid: str) -> str:
    """Canal de una cotización según su fuente, medio y clic de Google Ads."""
    f = _normalizar(fuente)
    m = _normalizar(medio)
    return _canal_pago(f, m, gclid) or _canal_no_pago(f, m)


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
