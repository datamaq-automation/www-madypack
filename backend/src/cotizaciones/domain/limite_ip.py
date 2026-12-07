# SPDX-License-Identifier: AGPL-3.0-or-later
"""Clave del límite de envíos por hora: la IP agrupada. Función pura, sin HTTP ni base de datos.

Una IPv6 se agrupa por /64: quien maneja una red IPv6 tiene el /64 entero, así que rotar
direcciones dentro de él no evade el límite. IPv4 y lo que no es una IP se devuelven tal cual.
"""

from __future__ import annotations

import ipaddress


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
