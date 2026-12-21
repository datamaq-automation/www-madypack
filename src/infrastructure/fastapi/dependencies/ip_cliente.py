# SPDX-License-Identifier: AGPL-3.0-or-later
# src/infrastructure/fastapi/dependencies/ip_cliente.py
"""IP real del visitante detrás de proxies de confianza.

Decisión técnica: recorrer X-Forwarded-For de DERECHA a IZQUIERDA y saltar las IPs que son
proxies de confianza. La primera que no lo es, es el visitante. Motivos:

- El primer valor de la izquierda lo escribe el cliente: es falsificable. No se usa.
- El último valor lo agrega el proxy que habló con la app. Con remoteip de Apache, ese valor
  es la IP real del visitante. Por eso la lectura empieza por la derecha.
- Si hay más de un salto de proxy de confianza, se saltan todos: no hace falta cambiar código.
- Solo se lee el encabezado si la conexión directa viene de un proxy de confianza. Si no, el
  encabezado es falsificable y se ignora.
- Si el encabezado tiene algo que no es una IP, se ignora entero (se usa la conexión directa).
  Es lo más conservador: no se confía en un encabezado a medio entender.

Alternativas descartadas: confiar en la primera IP (falsificable); en la última sin mirar la
lista de proxies (falla con dos saltos); rechazar con 400 (castiga a clientes legítimos que pasan
por un proxy raro).
"""

from __future__ import annotations

import ipaddress
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

Ip = ipaddress.IPv4Address | ipaddress.IPv6Address
Red = ipaddress.IPv4Network | ipaddress.IPv6Network

DESCONOCIDA = "desconocida"
PROXIES_POR_DEFECTO = "127.0.0.1,::1"


def parsear_redes(texto: str) -> tuple[Red, ...]:
    """Lista separada por comas de IPs o redes CIDR. Lanza ValueError si algo no es válido."""
    redes: list[Red] = []
    for pieza in texto.split(","):
        limpia = pieza.strip()
        if limpia:
            redes.append(ipaddress.ip_network(limpia, strict=False))
    return tuple(redes)


@dataclass(frozen=True, slots=True)
class IpConfig:
    confiar_proxy: bool
    proxies: tuple[Red, ...]


def _ip(texto: str) -> Ip | None:
    try:
        ip = ipaddress.ip_address(texto.strip())
    except ValueError:
        return None
    if ip.version == 6 and ip.ipv4_mapped is not None:
        return ip.ipv4_mapped  # ::ffff:192.0.2.1 es 192.0.2.1
    return ip


def _de_confianza(ip: Ip, proxies: Iterable[Red]) -> bool:
    return any(ip in red for red in proxies)


def ip_del_cliente(
    conexion: str,
    cabecera_xff: str | None,
    confiar_proxy: bool,
    proxies: Sequence[Red],
) -> str:
    """IP a usar para el límite por hora y el hash. `conexion` es la IP de la conexión directa."""
    directa = _ip(conexion)
    if directa is None:
        return conexion or DESCONOCIDA
    if not confiar_proxy or not _de_confianza(directa, proxies) or not cabecera_xff:
        return str(directa)

    partes = [_ip(pieza) for pieza in cabecera_xff.split(",")]
    if any(ip is None for ip in partes):
        return str(directa)  # encabezado malformado: se ignora entero
    for ip in reversed(partes):
        assert ip is not None
        if not _de_confianza(ip, proxies):
            return str(ip)
    return str(directa)  # toda la cadena eran proxies de confianza
