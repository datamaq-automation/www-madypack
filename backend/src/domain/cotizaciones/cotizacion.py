# SPDX-License-Identifier: AGPL-3.0-or-later
"""Entidad Cotizacion y reglas de validación. Sin dependencias de framework."""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass

from domain.catalogo.valores import Cantidad, Combinacion, Medida
from domain.catalogo.value_objects import (
    CANTIDAD_MAXIMA,
    CANTIDAD_MINIMA,
    LOGOS,
    MANIJAS,
    MAX_BOLSAS,
    MEDIDAS,
    PAPELES,
)
from domain.cotizaciones.valor import LineaPedido

_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_LARGO_EMAIL = 160
# Mensaje libre de «Escribinos» (SPEC 20). Más largo que los comentarios del formulario: es todo
# lo que la persona cuenta.
LARGO_MENSAJE_CONSULTA = 2000
LARGO_TIPO_BOLSA = 120
LARGO_CANTIDAD_APROX = 40


class ErroresDeValidacion(Exception):
    """Lista de campos inválidos. El nombre de cada campo coincide con el `name` del HTML."""

    def __init__(self, campos: list[str]) -> None:
        super().__init__(f"campos inválidos: {', '.join(campos)}")
        self.campos = sorted(set(campos))


@dataclass(frozen=True, slots=True)
class LineaBolsa:
    """Un tipo de bolsa del pedido. Las opciones son optativas; la cantidad, no."""

    papel: str
    manija: str
    medida: str
    logo: str
    cantidad: int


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
    """Entero con los dígitos del texto. Sin dígitos devuelve None.

    Un número enorme no se convierte: int() falla por encima de los 4300 dígitos y alcanza con
    devolver algo mayor al tope para que la validación lo rechace.
    """
    solo_digitos = "".join(c for c in valor if c.isdecimal())
    if not solo_digitos:
        return None
    if len(solo_digitos) > len(str(CANTIDAD_MAXIMA)):
        return CANTIDAD_MAXIMA + 1
    return int(solo_digitos)


def _bolsas(datos: Mapping[str, str], errores: list[str]) -> tuple[LineaBolsa, ...]:
    """Lee `bolsas[i][campo]`, con i de 0 a 9. Una línea totalmente vacía se ignora."""
    lineas: list[LineaBolsa] = []
    for i in range(MAX_BOLSAS):
        campo = f"bolsas[{i}][{{}}]".format
        papel = _linea(datos.get(campo("papel"), ""), 20)
        manija = _linea(datos.get(campo("manija"), ""), 20)
        medida = _linea(datos.get(campo("medida"), ""), 60)
        logo = _linea(datos.get(campo("logo"), ""), 20)
        cantidad = _cantidad(datos.get(campo("cantidad"), ""))
        if cantidad is None and not (papel or manija or medida or logo):
            continue

        for nombre, valor, validos in (
            ("papel", papel, PAPELES),
            ("manija", manija, MANIJAS),
            ("medida", medida, MEDIDAS),
            ("logo", logo, LOGOS),
        ):
            if valor and valor not in validos:
                errores.append(campo(nombre))

        if cantidad is None or not 1 <= cantidad <= CANTIDAD_MAXIMA:
            errores.append(campo("cantidad"))
            continue
        lineas.append(LineaBolsa(papel, manija, medida, logo, cantidad))
    return tuple(lineas)


def validar_cotizacion(datos: Mapping[str, str]) -> Cotizacion:
    """Valida y normaliza los campos del formulario. Lanza ErroresDeValidacion."""
    errores: list[str] = []
    nombre, empresa, email, celular = _validar_contacto(datos, errores)
    bolsas = _bolsas(datos, errores)
    _validar_pedido(bolsas, errores)
    comentarios = _bloque(datos.get("mensaje", ""), 1000)
    acepta = datos.get("novedades", "") == "Sí"

    if errores:
        raise ErroresDeValidacion(errores)

    return Cotizacion(
        nombre=nombre,
        empresa=empresa,
        email=email,
        celular=celular,
        bolsas=bolsas,
        comentarios=comentarios,
        acepta_promociones=acepta,
    )


def validar_consulta(datos: Mapping[str, str], *, exigir_necesidad: bool = False) -> Cotizacion:
    """«Escribinos» (SPEC 20): los mismos datos de contacto y un mensaje obligatorio, sin bolsas.
    Con el filtro del CTA activo (#474, criterio #480 opción A) se exige además qué necesita: tipo
    de bolsa y cantidad aproximada, que se anteponen al mensaje. Lanza ErroresDeValidacion."""
    errores: list[str] = []
    nombre, empresa, email, celular = _validar_contacto(datos, errores)
    mensaje = _bloque(datos.get("mensaje", ""), LARGO_MENSAJE_CONSULTA)
    if not mensaje:
        errores.append("mensaje")
    necesidad = _validar_necesidad(datos, errores, exigir_necesidad)
    if errores:
        raise ErroresDeValidacion(errores)
    if necesidad:
        mensaje = f"{necesidad}\n\n{mensaje}"
    return Cotizacion(
        nombre=nombre,
        empresa=empresa,
        email=email,
        celular=celular,
        bolsas=(),
        comentarios=mensaje,
        acepta_promociones=datos.get("novedades", "") == "Sí",
    )


def _validar_necesidad(datos: Mapping[str, str], errores: list[str], exigir: bool) -> str:
    """Tipo de bolsa (texto) y cantidad aproximada (con al menos un número). Vacío si no se exige y
    no vinieron."""
    tipo = _linea(datos.get("tipo_bolsa", ""), LARGO_TIPO_BOLSA)
    cantidad = _linea(datos.get("cantidad_aprox", ""), LARGO_CANTIDAD_APROX)
    if exigir and not tipo:
        errores.append("tipo_bolsa")
    if (exigir or cantidad) and not any(c.isdigit() for c in cantidad):
        errores.append("cantidad_aprox")
    lineas = []
    if tipo:
        lineas.append(f"Tipo de bolsa: {tipo}")
    if cantidad:
        lineas.append(f"Cantidad aproximada: {cantidad}")
    return "\n".join(lineas)


def _validar_contacto(datos: Mapping[str, str], errores: list[str]) -> tuple[str, str, str, str]:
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
    return nombre, empresa, email, celular


def _validar_pedido(bolsas: list[LineaBolsa] | tuple[LineaBolsa, ...], errores: list[str]) -> None:
    hay_error_de_linea = any(e.startswith("bolsas[") for e in errores)
    if not bolsas and not hay_error_de_linea:
        errores.append("pedido")
    elif not hay_error_de_linea and sum(linea.cantidad for linea in bolsas) < CANTIDAD_MINIMA:
        # Regla de MadyPack, sin excepciones: el mínimo es sobre el total de las líneas.
        errores.append("minimo")
