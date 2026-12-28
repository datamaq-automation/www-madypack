# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/deploy/test_remoteip_ejemplo.py
"""deploy/remoteip-cloudflare.conf.ejemplo: los rangos de confianza son redes válidas y no se ponen
las IP propias (loopback ni redes privadas) como si fueran de Cloudflare."""

from __future__ import annotations

import ipaddress
from pathlib import Path

EJEMPLO = Path(__file__).resolve().parents[2] / "deploy" / "remoteip-cloudflare.conf.ejemplo"


def _directivas(nombre: str) -> list[str]:
    valores = []
    for linea in EJEMPLO.read_text(encoding="utf-8").splitlines():
        partes = linea.strip().split()
        if partes and partes[0] == nombre:
            valores.append(partes[1])
    return valores


def test_la_cabecera_es_la_de_cloudflare() -> None:
    assert _directivas("RemoteIPHeader") == ["CF-Connecting-IP"]


def test_los_rangos_de_confianza_son_redes_publicas_validas() -> None:
    rangos = _directivas("RemoteIPTrustedProxy")
    assert len(rangos) >= 20
    for texto in rangos:
        red = ipaddress.ip_network(texto, strict=True)
        assert red.is_global, f"{texto} no es una red pública"
    versiones = {ipaddress.ip_network(texto).version for texto in rangos}
    assert versiones == {4, 6}
