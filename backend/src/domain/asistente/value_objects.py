# SPDX-License-Identifier: AGPL-3.0-or-later
"""Objetos de valor del asistente: medidas, texto, léxico, slots y respuestas del diálogo."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Final

from domain.catalogo.value_objects import LOGOS, MANIJAS, MEDIDAS, PAPELES

ESTADOS: Final = ("saludo", "pedido", "confirmacion", "precio", "contacto", "cierre", "derivada")


REQUERIDOS: Final = ("cantidad", "medida", "papel", "manija", "logo")


OPCIONES: Final[dict[str, tuple[str, ...]]] = {
    "cantidad": (),
    "medida": MEDIDAS,
    "papel": PAPELES,
    "manija": MANIJAS,
    "logo": LOGOS,
}


FALLOS_PARA_DERIVAR: Final = 2


_SI: Final = frozenset({"si", "dale", "ok", "correcto", "perfecto", "exacto", "confirmo"})


_NO: Final = frozenset({"no", "incorrecto", "cambiar"})


_PREGUNTAS_FRECUENTES: Final = frozenset({"pedido_minimo", "plazos", "envios", "materiales"})


_SI_NO: Final = ("si", "no")


@dataclass(frozen=True, slots=True)
class Respuesta:
    clave: str
    opciones: tuple[str, ...] = ()
    dato: str | None = None


# Palabras que no distinguen una pregunta de otra. «bolsa» está en casi todas las del sitio.
_TEXTO_VACIAS: Final = (
    "a al como con cual cuales cuanto de del el en es hay la las lo los me mi para por que "
    "se si su sus tienen tiene un una uno y yo hola buenas buen dia tarde noche quiero "
    "quisiera saber necesito consulta pregunta bolsa son esta estan ser"
)


_VACIAS: Final = frozenset(_TEXTO_VACIAS.split())


@dataclass(frozen=True, slots=True)
class PreguntaFrecuente:
    id: str
    formas: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Coincidencia:
    id: str
    similitud: float


@dataclass(frozen=True, slots=True)
class Slots:
    cantidad: int | None = None
    medida: str | None = None
    # Medida escrita que no está en el catálogo (texto normalizado, por ejemplo «30 x 40 cm»).
    medida_fuera_de_catalogo: str | None = None
    papel: str | None = None
    manija: str | None = None
    logo: str | None = None
    colores: int | None = None
    conflictos: tuple[str, ...] = ()

    def vacio(self) -> bool:
        return self == Slots()


@dataclass(frozen=True, slots=True)
class Termino:
    """`valor` es un valor del catálogo para papel, manija y logo; para el resto, la palabra
    canónica («bolsa», «kraft», «sin»)."""

    categoria: str
    valor: str


@dataclass(frozen=True, slots=True)
class MedidaEscrita:
    """Dimensiones en centímetros, en el orden en que las escribió el cliente."""

    dimensiones: tuple[Decimal, ...]

    def texto(self) -> str:
        return " x ".join(_formato(d) for d in self.dimensiones) + " cm"


def _formato(valor: Decimal) -> str:
    entero = valor == valor.to_integral_value()
    return str(int(valor)) if entero else format(valor, "f").replace(".", ",")


@dataclass(frozen=True, slots=True)
class TextoNormalizado:
    """`palabras` lleva las medidas como MARCADOR_MEDIDA, en el mismo orden que `medidas`."""

    original: str
    palabras: tuple[str, ...]
    medidas: tuple[MedidaEscrita, ...]
    cantidades: tuple[int, ...]


CATEGORIAS: Final = ("producto", "material", "papel", "manija", "logo", "negacion")


_MARRON, _BLANCO = PAPELES


_CON_MANIJA, _SIN_MANIJA = MANIJAS


_SIN_LOGO, _CON_LOGO = LOGOS


FORMAS: Final[dict[str, Termino]] = {
    "bolsa": Termino("producto", "bolsa"),
    "kraft": Termino("material", "kraft"),
    "papel": Termino("material", "kraft"),
    "marron": Termino("papel", _MARRON),
    "madera": Termino("papel", _MARRON),
    "natural": Termino("papel", _MARRON),
    "blanco": Termino("papel", _BLANCO),
    "manija": Termino("manija", _CON_MANIJA),
    "asa": Termino("manija", _CON_MANIJA),
    "retorcida": Termino("manija", _CON_MANIJA),
    "cordon": Termino("manija", _CON_MANIJA),
    "logo": Termino("logo", _CON_LOGO),
    "impreso": Termino("logo", _CON_LOGO),
    "impresion": Termino("logo", _CON_LOGO),
    "estampado": Termino("logo", _CON_LOGO),
    "personalizado": Termino("logo", _CON_LOGO),
    "lisa": Termino("logo", _SIN_LOGO),
    "sin": Termino("negacion", "sin"),
}


# Lo que se obtiene negando una categoría («sin manija», «sin logo»).
NEGADOS: Final[dict[str, str]] = {"manija": _SIN_MANIJA, "logo": _SIN_LOGO}
