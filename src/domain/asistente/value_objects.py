# SPDX-License-Identifier: AGPL-3.0-or-later
# src/domain/asistente/value_objects.py
"""Objetos de valor del asistente: medidas, texto, léxico, slots y respuestas del diálogo."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from decimal import Decimal
from enum import Enum
from typing import Final

from src.domain.compartido.value_objects import Catalogo

ESTADOS: Final = ("saludo", "pedido", "confirmacion", "precio", "contacto", "cierre", "derivada")


REQUERIDOS: Final = ("cantidad", "medida", "papel", "manija", "logo")


def opciones(catalogo: Catalogo) -> dict[str, tuple[str, ...]]:
    """Opciones que se le muestran al cliente para cada dato del pedido."""
    return {
        "cantidad": (),
        "medida": catalogo.medidas,
        "papel": catalogo.papeles,
        "manija": catalogo.manijas,
        "logo": catalogo.logos,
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
    pendiente: Respuesta | None = None  # pregunta que se repite después de contestar otra cosa
    formulario: bool = False  # suma el enlace al formulario, antes de la pregunta pendiente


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


def formas(catalogo: Catalogo) -> dict[str, Termino]:
    """Palabras del cliente y el término al que equivalen, con los valores del catálogo."""
    marron, blanco = catalogo.papeles
    con_manija, _ = catalogo.manijas
    sin_logo, con_logo = catalogo.logos
    return {
        "bolsa": Termino("producto", "bolsa"),
        "kraft": Termino("material", "kraft"),
        "papel": Termino("material", "kraft"),
        "marron": Termino("papel", marron),
        "madera": Termino("papel", marron),
        "natural": Termino("papel", marron),
        "blanco": Termino("papel", blanco),
        "manija": Termino("manija", con_manija),
        "asa": Termino("manija", con_manija),
        "retorcida": Termino("manija", con_manija),
        "cordon": Termino("manija", con_manija),
        "logo": Termino("logo", con_logo),
        "impreso": Termino("logo", con_logo),
        "impresion": Termino("logo", con_logo),
        "estampado": Termino("logo", con_logo),
        "personalizado": Termino("logo", con_logo),
        "lisa": Termino("logo", sin_logo),
        "sin": Termino("negacion", "sin"),
    }


def negados(catalogo: Catalogo) -> dict[str, str]:
    """Lo que se obtiene negando una categoría («sin manija», «sin logo»)."""
    return {"manija": catalogo.manijas[1], "logo": catalogo.logos[0]}


_UNIDADES: Final[dict[str, int]] = {
    "cero": 0,
    "dos": 2,
    "tres": 3,
    "cuatro": 4,
    "cinco": 5,
    "seis": 6,
    "siete": 7,
    "ocho": 8,
    "nueve": 9,
    "diez": 10,
    "once": 11,
    "doce": 12,
    "trece": 13,
    "catorce": 14,
    "quince": 15,
    "dieciseis": 16,
    "diecisiete": 17,
    "dieciocho": 18,
    "diecinueve": 19,
    "veinte": 20,
    "veintiun": 21,
    "veintiuno": 21,
    "veintiuna": 21,
    "veintidos": 22,
    "veintitres": 23,
    "veinticuatro": 24,
    "veinticinco": 25,
    "veintiseis": 26,
    "veintisiete": 27,
    "veintiocho": 28,
    "veintinueve": 29,
}

_ARTICULOS: Final = frozenset({"un", "uno", "una"})

_DECENAS: Final[dict[str, int]] = {
    "treinta": 30,
    "cuarenta": 40,
    "cincuenta": 50,
    "sesenta": 60,
    "setenta": 70,
    "ochenta": 80,
    "noventa": 90,
}

_CENTENAS: Final[dict[str, int]] = {
    "cien": 100,
    "ciento": 100,
    **{
        f"{raiz_}{fin}": valor
        for raiz_, valor in (
            ("doscient", 200),
            ("trescient", 300),
            ("cuatrocient", 400),
            ("quinient", 500),
            ("seiscient", 600),
            ("setecient", 700),
            ("ochocient", 800),
            ("novecient", 900),
        )
        for fin in ("os", "as")
    },
}

_SIMPLES: Final[dict[str, int]] = {**_UNIDADES, **_DECENAS, **_CENTENAS}

_MULTIPLICADORES: Final[dict[str, int]] = {"mil": 1000, "millon": 1_000_000, "millones": 1_000_000}


def es_palabra_numerica(palabra: str) -> bool:
    return palabra in _SIMPLES or palabra in _MULTIPLICADORES or palabra in _ARTICULOS


def leer_numero(palabras: Sequence[str], inicio: int = 0) -> tuple[int, int] | None:
    """(valor, palabras consumidas) del número que empieza en `inicio`, o None si no hay uno."""
    total, actual, i, visto = 0, 0, inicio, False
    while i < len(palabras):
        palabra = palabras[i]
        siguiente = palabras[i + 1] if i + 1 < len(palabras) else ""
        if palabra in _SIMPLES:
            actual, visto = actual + _SIMPLES[palabra], True
        elif palabra in _ARTICULOS and siguiente in _MULTIPLICADORES:
            actual, visto = actual + 1, True
        elif palabra == "y" and visto and actual % 10 == 0 and siguiente in _UNIDADES:
            pass
        elif palabra in _MULTIPLICADORES:
            total, actual = _multiplicar(total, actual, _MULTIPLICADORES[palabra])
            visto = True
        else:
            break
        i += 1
    if not visto:
        return None
    return total + actual, i - inicio


def _multiplicar(total: int, actual: int, factor: int) -> tuple[int, int]:
    """«dos mil» suma al total; «un millon» multiplica todo lo anterior."""
    if factor == 1000:
        return total + max(actual, 1) * factor, 0
    return (total + max(actual, 1)) * factor, 0


MARCA_CORREO: Final = "<correo>"

MARCA_TELEFONO: Final = "<telefono>"

_CORREO: Final = re.compile(r"[^\s@]+@[^\s@]+\.[^\s@]+")

# Ocho o más dígitos, con espacios, guiones o paréntesis en el medio y un «+» opcional. El punto
# no separa: «10.000.000» es una cantidad, no un teléfono.
_TELEFONO: Final = re.compile(r"\+?\(?\d(?:[\s()-]*\d){7,}")


def enmascarar(texto: str) -> str:
    return _TELEFONO.sub(MARCA_TELEFONO, _CORREO.sub(MARCA_CORREO, texto))


_LARGO_MINIMO: Final = 4

_VOCALES: Final = "aeiou"


def raiz(palabra: str) -> str:
    """Raíz de una palabra ya normalizada (minúsculas, sin tildes). Las cortas quedan igual."""
    if len(palabra) < _LARGO_MINIMO or not palabra.isalpha():
        return palabra
    return _sin_genero(_sin_diminutivo(_sin_plural(palabra)))


def _sin_plural(palabra: str) -> str:
    if palabra.endswith("es") and len(palabra) > 4 and palabra[-3] not in _VOCALES:
        return palabra[:-2]  # papeles -> papel, colores -> color
    if palabra.endswith("s") and palabra[-2] in _VOCALES:
        return palabra[:-1]  # bolsas -> bolsa
    return palabra


def _sin_diminutivo(palabra: str) -> str:
    for sufijo in ("ita", "ito"):
        if palabra.endswith(sufijo) and len(palabra) > len(sufijo) + 2:
            base = palabra[: -len(sufijo)]
            # blanquita -> blanc(a), chiquita -> chic(a)
            return (base[:-2] + "c" if base.endswith("qu") else base) + sufijo[-1]
    return palabra


def _sin_genero(palabra: str) -> str:
    if len(palabra) > _LARGO_MINIMO and palabra[-1] in "aoe":
        return palabra[:-1]
    return palabra


def sin_tildes(texto: str) -> str:
    descompuesto = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in descompuesto if not unicodedata.combining(c))


_NUMERO: Final = r"\d+(?:,\d+)?"
_UNIDAD: Final = r"(?:\s*(?P<u{n}>cm|mm|centimetros?|milimetros?)\b)?"
_SEPARADOR: Final = r"\s*(?:x|por|\*)\s*"

PATRON_MEDIDA: Final = re.compile(
    rf"(?<![\d,])(?P<a>{_NUMERO}){_UNIDAD.format(n=1)}{_SEPARADOR}"
    rf"(?P<b>{_NUMERO}){_UNIDAD.format(n=2)}"
    rf"(?:{_SEPARADOR}(?P<c>{_NUMERO}){_UNIDAD.format(n=3)})?"
    r"(?!\d|,\d)"  # una coma sin número detrás es puntuación, no un decimal
)

LARGO_MAXIMO: Final = 500
MARCADOR_MEDIDA: Final = "<medida>"


def leer_medida(coincidencia: re.Match[str]) -> MedidaEscrita:
    """Convierte una coincidencia de PATRON_MEDIDA. Si alguna dimensión dice «mm», todas se
    toman en milímetros (nadie escribe «300 mm x 40 cm»)."""
    unidades = {coincidencia.group(f"u{n}") or "" for n in (1, 2, 3)}
    en_mm = any(u.startswith("m") for u in unidades)
    valores = [coincidencia.group(g) for g in ("a", "b", "c") if coincidencia.group(g)]
    dimensiones = tuple(Decimal(v.replace(",", ".")) / (10 if en_mm else 1) for v in valores)
    return MedidaEscrita(tuple(d.normalize() for d in dimensiones))


@dataclass(frozen=True, slots=True)
class SenalAudio:
    """Señal discreta mono normalizada en [-1.0, 1.0]."""

    muestras: tuple[float, ...]
    frecuencia_muestreo: int = 16000


@dataclass(frozen=True, slots=True)
class TintaFlexo:
    """Tinta flexográfica seleccionable para vista previa."""

    id: str
    nombre: str
    rgb: tuple[int, int, int]


@dataclass(frozen=True, slots=True)
class ConfigFlexografia:
    """Parámetros de tramado LPI, tintas y sustratos cargados desde YAML."""

    lpi_presets: tuple[int, ...]
    lpi_defecto: int
    angulos_por_colores: dict[int, tuple[float, ...]]
    tintas: tuple[TintaFlexo, ...]
    sustratos: dict[str, tuple[int, int, int]]


@dataclass(frozen=True, slots=True)
class MensajeOperador:
    """Mensaje enviado por un operador humano desde Chatwoot hacia el widget."""

    id: str
    conversacion_id: str
    contenido: str
    pasos: str = ""  # del recorrido que califica, separados por comas; el widget los mide


@dataclass(frozen=True)
class PoliticaWhatsApp:
    """Qué motivos dan el enlace de ventas, y cómo se arma (ref, motivo y resumen → URL)."""

    motivos: frozenset[str]
    enlace: Callable[..., str]


class TomaDeTurno(Enum):
    TOMADO = "tomado"
    OCUPADO = "ocupado"
    ATENDIDO = "atendido"
