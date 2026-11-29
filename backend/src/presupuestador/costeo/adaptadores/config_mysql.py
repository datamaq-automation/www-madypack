"""Credenciales de MySQL desde variables de entorno. Nunca en el repo ni en un archivo versionado.

Variables: MADY_MYSQL_HOST, MADY_MYSQL_PUERTO (3306 por defecto), MADY_MYSQL_USUARIO,
MADY_MYSQL_CLAVE, MADY_MYSQL_BASE. Si falta una, el error la nombra, sin mostrar valores.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass


class ConfiguracionMysqlInvalida(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class ConfiguracionMysql:
    host: str
    puerto: int
    usuario: str
    clave: str
    base: str

    def __repr__(self) -> str:  # la clave nunca aparece en logs ni en mensajes
        return (
            f"ConfiguracionMysql(host={self.host!r}, puerto={self.puerto}, "
            f"base={self.base!r}, clave=***)"
        )


def desde_entorno(entorno: Mapping[str, str]) -> ConfiguracionMysql:
    obligatorias = ("MADY_MYSQL_HOST", "MADY_MYSQL_USUARIO", "MADY_MYSQL_CLAVE", "MADY_MYSQL_BASE")
    faltan = [v for v in obligatorias if not entorno.get(v, "").strip()]
    if faltan:
        raise ConfiguracionMysqlInvalida(f"faltan variables: {', '.join(faltan)}")
    try:
        puerto = int(entorno.get("MADY_MYSQL_PUERTO", "3306") or "3306")
    except ValueError:
        raise ConfiguracionMysqlInvalida("MADY_MYSQL_PUERTO debe ser un número") from None
    return ConfiguracionMysql(
        host=entorno["MADY_MYSQL_HOST"].strip(),
        puerto=puerto,
        usuario=entorno["MADY_MYSQL_USUARIO"].strip(),
        clave=entorno["MADY_MYSQL_CLAVE"],
        base=entorno["MADY_MYSQL_BASE"].strip(),
    )
