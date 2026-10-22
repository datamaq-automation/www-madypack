"""Entidad Cotizacion y reglas de validación. Sin dependencias de framework."""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass

from cotizaciones.domain.catalogo import (
    CANTIDAD_MAXIMA,
    CANTIDAD_MINIMA,
    LOGOS,
    MANIJAS,
    MEDIDAS,
    PAPELES,
)

_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_LARGO_EMAIL = 160


class ErroresDeValidacion(Exception):
    """Lista de campos inválidos. El nombre de cada campo coincide con el `name` del HTML."""

    def __init__(self, campos: list[str]) -> None:
        super().__init__(f"campos inválidos: {', '.join(campos)}")
        self.campos = sorted(set(campos))


@dataclass(frozen=True, slots=True)
class Cotizacion:
    nombre: str
    empresa: str
    email: str
    celular: str
    cantidad: int
    tamano: str
    manija: str
    papel: str
    logo: str
    comentarios: str
    acepta_promociones: bool

    def contenido(self) -> dict[str, str | int | bool]:
        """Campos normalizados, en orden estable. Sirve para huellas y para plantillas."""
        return {
            "nombre": self.nombre,
            "empresa": self.empresa,
            "email": self.email,
            "celular": self.celular,
            "cantidad": self.cantidad,
            "tamano": self.tamano,
            "manija": self.manija,
            "papel": self.papel,
            "logo": self.logo,
            "comentarios": self.comentarios,
            "acepta_promociones": self.acepta_promociones,
        }


def _linea(valor: str, maximo: int) -> str:
    """Una sola línea, sin espacios sobrantes, recortada. Evita inyección de cabeceras."""
    limpio = " ".join(valor.replace("\r", " ").replace("\n", " ").replace("\t", " ").split())
    return limpio[:maximo]


def _bloque(valor: str, maximo: int) -> str:
    """Respeta los saltos de línea y reduce líneas vacías repetidas."""
    texto = valor.replace("\r\n", "\n").replace("\r", "\n").strip()
    while "\n\n\n" in texto:
        texto = texto.replace("\n\n\n", "\n\n")
    return texto[:maximo]


def _cantidad(valor: str) -> int | None:
    solo_digitos = "".join(c for c in valor if c.isdigit())
    if not solo_digitos:
        return None
    return int(solo_digitos)


def validar_cotizacion(datos: Mapping[str, str]) -> Cotizacion:
    """Valida y normaliza los campos del formulario. Lanza ErroresDeValidacion."""
    errores: list[str] = []

    nombre = _linea(datos.get("nombre", ""), 120)
    if not nombre:
        errores.append("nombre")

    empresa = _linea(datos.get("empresa", ""), 120)

    email = _linea(datos.get("email", ""), _LARGO_EMAIL + 1)
    if len(email) > _LARGO_EMAIL or not _EMAIL.match(email):
        errores.append("email")

    celular = _linea(datos.get("celular", ""), 40)
    if celular and sum(c.isdigit() for c in celular) < 8:
        errores.append("celular")

    cantidad = _cantidad(datos.get("cantidad", ""))
    if cantidad is None or not CANTIDAD_MINIMA <= cantidad <= CANTIDAD_MAXIMA:
        errores.append("cantidad")

    tamano = _linea(datos.get("tamano", ""), 60)
    manija = _linea(datos.get("manija", ""), 20)
    papel = _linea(datos.get("papel", ""), 20)
    logo = _linea(datos.get("logo", ""), 20)
    for campo, valor, validos in (
        ("tamano", tamano, MEDIDAS),
        ("manija", manija, MANIJAS),
        ("papel", papel, PAPELES),
        ("logo", logo, LOGOS),
    ):
        if valor and valor not in validos:
            errores.append(campo)

    comentarios = _bloque(datos.get("mensaje", ""), 1000)
    acepta = datos.get("novedades", "") == "Sí"

    if errores or cantidad is None:
        raise ErroresDeValidacion(errores)

    return Cotizacion(
        nombre=nombre,
        empresa=empresa,
        email=email,
        celular=celular,
        cantidad=cantidad,
        tamano=tamano,
        manija=manija,
        papel=papel,
        logo=logo,
        comentarios=comentarios,
        acepta_promociones=acepta,
    )
