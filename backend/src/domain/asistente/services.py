# SPDX-License-Identifier: AGPL-3.0-or-later
"""Servicios del asistente: morfología, números, léxico, gramática, intención, FAQ y diálogo."""

from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import fields, replace
from decimal import Decimal, InvalidOperation
from typing import Any, Final

from domain.asistente.entities import (
    Conversacion,
    Paso,
)
from domain.asistente.value_objects import (
    _NO,
    _PREGUNTAS_FRECUENTES,
    _SI,
    _SI_NO,
    _VACIAS,
    FALLOS_PARA_DERIVAR,
    FORMAS,
    NEGADOS,
    OPCIONES,
    REQUERIDOS,
    Coincidencia,
    MedidaEscrita,
    PreguntaFrecuente,
    Respuesta,
    Slots,
    Termino,
    TextoNormalizado,
)
from domain.catalogo.value_objects import CANTIDAD_MINIMA, MEDIDAS, TEXTOS_ANTERIORES


def responder(conv: Conversacion, texto: TextoNormalizado, nuevos: Slots, intencion: str) -> Paso:
    """Un mensaje del cliente, ya analizado (texto, slots e intención)."""
    if conv.estado in ("cierre", "derivada", "precio", "contacto"):
        return Paso(conv, Respuesta(f"estado_{conv.estado}"))
    if intencion == "persona":
        return _derivar(conv, "pedido_del_cliente")
    if intencion in _PREGUNTAS_FRECUENTES and nuevos.vacio():
        return Paso(conv, Respuesta("pregunta_frecuente", dato=intencion))
    if conv.estado == "confirmacion" and nuevos.vacio():
        return _confirmacion(conv, set(texto.palabras))
    return _pedido(conv, nuevos)


def con_precio(conv: Conversacion, precio: Decimal | None) -> Paso:
    """Resultado del motor de precios para el pedido confirmado. None: sin precio, deriva."""
    if conv.estado != "precio":
        raise ValueError(f"el precio llega en el estado «precio», no en «{conv.estado}»")
    # R11: el motor no entrega un precio utilizable (nulo, no finito, no positivo): se deriva.
    if precio is None or not precio.is_finite() or precio <= 0:
        return _derivar(conv, "sin_precio")
    siguiente = replace(conv, estado="contacto", precio=precio)
    return Paso(siguiente, Respuesta("precio", dato=str(precio)))


def contacto_recibido(conv: Conversacion) -> Paso:
    if conv.estado not in ("contacto", "derivada"):
        raise ValueError(f"no se piden datos de contacto en el estado «{conv.estado}»")
    return Paso(replace(conv, estado="cierre"), Respuesta("cierre"))


def _pedido(conv: Conversacion, nuevos: Slots) -> Paso:
    slots = _combinar(conv.slots, nuevos)
    if nuevos.vacio() and conv.estado == "saludo":
        return Paso(replace(conv, estado="pedido"), Respuesta("saludo"))
    if nuevos.vacio():
        return _sin_avance(conv)
    conv = replace(conv, estado="pedido", slots=slots, fallos=0)
    if slots.medida_fuera_de_catalogo is not None:
        return _derivar(conv, "fuera_de_catalogo")
    if nuevos.conflictos:
        campo = nuevos.conflictos[0]
        return Paso(conv, Respuesta(f"aclarar_{campo}", OPCIONES.get(campo, ())))
    if slots.cantidad is not None and slots.cantidad < CANTIDAD_MINIMA:
        return _derivar(conv, "bajo_el_minimo")
    return _siguiente_pregunta(conv)


def _siguiente_pregunta(conv: Conversacion) -> Paso:
    for campo in REQUERIDOS:
        if getattr(conv.slots, campo) is None:
            return Paso(conv, Respuesta(f"preguntar_{campo}", OPCIONES[campo]))
    confirmar = replace(conv, estado="confirmacion")
    return Paso(confirmar, Respuesta("confirmar", _SI_NO, dato=resumen(conv.slots)))


def _sin_avance(conv: Conversacion) -> Paso:
    fallos = conv.fallos + 1
    if fallos >= FALLOS_PARA_DERIVAR:
        return _derivar(replace(conv, fallos=fallos), "no_entiende")
    conv = replace(conv, fallos=fallos)
    if conv.estado == "confirmacion":
        return Paso(conv, Respuesta("confirmar", _SI_NO, dato=resumen(conv.slots)))
    pendiente = next((c for c in REQUERIDOS if getattr(conv.slots, c) is None), "cantidad")
    return Paso(conv, Respuesta(f"preguntar_{pendiente}", OPCIONES[pendiente]))


def _confirmacion(conv: Conversacion, palabras: set[str]) -> Paso:
    if palabras & _SI and not palabras & _NO:
        return Paso(replace(conv, estado="precio", fallos=0), Respuesta("calculando_precio"))
    if palabras & _NO:
        cambiar = replace(conv, estado="pedido", fallos=0)
        return Paso(cambiar, Respuesta("que_cambiar", REQUERIDOS))
    return _sin_avance(conv)


def _derivar(conv: Conversacion, motivo: str) -> Paso:
    derivada = replace(conv, estado="derivada", motivo_derivacion=motivo)
    return Paso(derivada, Respuesta(f"derivar_{motivo}", dato=resumen(conv.slots)))


def _combinar(actuales: Slots, nuevos: Slots) -> Slots:
    """Lo nuevo corrige lo anterior; lo que el mensaje no dice se conserva."""
    cambios: dict[str, Any] = {
        f.name: getattr(nuevos, f.name)
        for f in fields(Slots)
        if f.name != "conflictos" and getattr(nuevos, f.name) is not None
    }
    return replace(actuales, conflictos=(), **cambios)


def resumen(slots: Slots) -> str:
    """Resumen del pedido para confirmar o derivar con todo cargado. Solo datos del catálogo."""
    partes = [
        f"{slots.cantidad} bolsas" if slots.cantidad else None,
        slots.papel,
        slots.medida or slots.medida_fuera_de_catalogo,
        slots.manija,
        slots.logo,
        f"{slots.colores} color(es)" if slots.colores else None,
    ]
    return " · ".join(p for p in partes if p)


UMBRAL_POR_DEFECTO: Final = 0.5


def terminos(texto: TextoNormalizado) -> list[str]:
    """Raíces del texto sin palabras vacías (comparadas por raíz: «cuantas» es «cuanto»)."""
    raices = (raiz(p) for p in texto.palabras if p.isalpha())
    return [r for r in raices if r not in _RAICES_VACIAS]


class IndiceFaq:
    def __init__(
        self, preguntas: Sequence[PreguntaFrecuente], umbral: float = UMBRAL_POR_DEFECTO
    ) -> None:
        _validar(preguntas, umbral)
        self._umbral = umbral
        documentos = _documentos(preguntas)
        frecuencia = Counter(t for _, ts in documentos for t in set(ts))
        total = len(documentos)
        self._idf = {t: math.log((1 + total) / (1 + df)) + 1 for t, df in frecuencia.items()}
        self._documentos = [(id_, self._vector(ts)) for id_, ts in documentos]

    def buscar(self, texto: TextoNormalizado) -> Coincidencia | None:
        consulta = self._vector(terminos(texto))
        if not consulta:
            return None
        mejor: Coincidencia | None = None
        for id_, vector in self._documentos:
            similitud = _coseno(consulta, vector)
            if mejor is None or similitud > mejor.similitud:
                mejor = Coincidencia(id_, similitud)
        return mejor if mejor is not None and mejor.similitud >= self._umbral else None

    def _vector(self, ts: Iterable[str]) -> dict[str, float]:
        cuenta = Counter(t for t in ts if t in self._idf)
        return {t: n * self._idf[t] for t, n in cuenta.items()}


def _validar(preguntas: Sequence[PreguntaFrecuente], umbral: float) -> None:
    if not 0 < umbral <= 1:
        raise ValueError(f"umbral fuera de (0, 1]: {umbral}")
    ids = [p.id for p in preguntas]
    if len(set(ids)) != len(ids):
        raise ValueError("hay ids de preguntas frecuentes repetidos")


def _documentos(preguntas: Sequence[PreguntaFrecuente]) -> list[tuple[str, list[str]]]:
    """Una entrada por forma de preguntar, sin las que quedan vacías tras filtrar."""
    documentos = [(p.id, terminos(normalizar(f))) for p in preguntas for f in p.formas]
    return [(id_, ts) for id_, ts in documentos if ts]


def _coseno(a: Mapping[str, float], b: Mapping[str, float]) -> float:
    producto = sum(v * b.get(t, 0.0) for t, v in a.items())
    normas = math.sqrt(sum(v * v for v in a.values())) * math.sqrt(sum(v * v for v in b.values()))
    return producto / normas if normas else 0.0


_UNIDADES_DE_CANTIDAD: Final = frozenset({"u", "un", "unidad", "unidades", "uds"})


def extraer(texto: TextoNormalizado, lexico: Lexico) -> Slots:
    return _Analizador(texto, lexico).pedido()


class _Analizador:
    def __init__(self, texto: TextoNormalizado, lexico: Lexico) -> None:
        self._palabras = texto.palabras
        self._medidas = list(texto.medidas)
        self._lexico = lexico
        self._i = 0
        self._slots = Slots()

    def pedido(self) -> Slots:
        while self._i < len(self._palabras):
            self._elemento()
        return self._slots

    def _elemento(self) -> None:
        palabra = self._palabras[self._i]
        valor, consumidas = numero_en(self._palabras, self._i)
        if valor is not None:
            self._i += consumidas
            self._cantidad_o_colores(valor)
        elif palabra == MARCADOR_MEDIDA:
            self._i += 1
            self._medida()
        else:
            self._i += 1
            self._termino(self._lexico.buscar(palabra))

    def _cantidad_o_colores(self, valor: int) -> None:
        siguiente = self._anticipar()
        if raiz(siguiente) == _COLOR:
            self._i += 1
            self._poner("colores", valor)
            return
        if siguiente in _UNIDADES_DE_CANTIDAD:
            self._i += 1
        if valor > 0:
            self._poner("cantidad", valor)

    def _medida(self) -> None:
        escrita = self._medidas.pop(0)
        del_catalogo = medida_del_catalogo(escrita)
        if del_catalogo is None:
            self._poner("medida_fuera_de_catalogo", escrita.texto())
        else:
            self._poner("medida", del_catalogo)

    def _termino(self, termino: Termino | None) -> None:
        if termino is None or termino.categoria in ("producto", "material"):
            return
        if termino.categoria == "negacion":
            negado = self._lexico.buscar(self._anticipar())
            if negado is not None and negado.categoria in NEGADOS:
                self._i += 1
                self._poner(negado.categoria, NEGADOS[negado.categoria])
            return
        self._poner(termino.categoria, termino.valor)

    def _anticipar(self) -> str:
        return self._palabras[self._i] if self._i < len(self._palabras) else ""

    def _poner(self, campo: str, valor: object) -> None:
        actual = getattr(self._slots, campo)
        if actual is not None and actual != valor and campo not in self._slots.conflictos:
            self._slots = replace(self._slots, conflictos=(*self._slots.conflictos, campo))
        elif actual is None:
            cambios: dict[str, Any] = {campo: valor}
            self._slots = replace(self._slots, **cambios)


INTENCIONES: Final = (
    "persona",
    "pedido_minimo",
    "plazos",
    "envios",
    "cotizar",
    "materiales",
    "otro",
)


def _clausulas(*grupos: str) -> tuple[frozenset[str], ...]:
    """Cada grupo es una cláusula: palabras separadas por espacios, todas obligatorias."""
    return tuple(frozenset(raiz(p) for p in grupo.split()) for grupo in grupos)


def clasificar(texto: TextoNormalizado, slots: Slots) -> str:
    raices = {raiz(p) for p in texto.palabras}
    activas = [i for i, reglas in _REGLAS.items() if any(c <= raices for c in reglas)]
    if "persona" in activas:
        return "persona"
    if not slots.vacio():
        return "cotizar"
    return activas[0] if activas else "otro"


class Lexico:
    def __init__(self, formas: Mapping[str, Termino] = FORMAS) -> None:
        self._por_raiz: dict[str, Termino] = {}
        for forma, termino in formas.items():
            clave = raiz(forma)
            if self._por_raiz.get(clave, termino) != termino:
                raise ValueError(f"dos términos con la misma raíz: {clave!r}")
            self._por_raiz[clave] = termino

    def buscar(self, palabra: str) -> Termino | None:
        """Término de una palabra normalizada, con corrección de tipeo. None si no se conoce."""
        clave = raiz(palabra)
        if clave in self._por_raiz:
            return self._por_raiz[clave]
        if len(palabra) < 4 or not palabra.isalpha():
            return None
        return self._corregir(clave)

    def _corregir(self, clave: str) -> Termino | None:
        """Solo candidatos con la misma última letra: «cordoba» no es «cordon»."""
        tope = 2 if len(clave) > 7 else 1
        distancias = {c: distancia(clave, c) for c in self._por_raiz if c[-1] == clave[-1]}
        if not distancias:
            return None
        mejor = min(distancias.values())
        candidatos = {self._por_raiz[c] for c, d in distancias.items() if d == mejor}
        if mejor > tope or len(candidatos) != 1:
            return None
        return candidatos.pop()


def distancia(a: str, b: str) -> int:
    """Distancia de Damerau-Levenshtein restringida: inserción, borrado, cambio y trasposición
    de dos letras vecinas cuestan 1."""
    previa: list[int] = []
    fila = list(range(len(b) + 1))
    for i in range(1, len(a) + 1):
        anterior, fila = fila, [i] + [0] * len(b)
        for j in range(1, len(b) + 1):
            costo = 0 if a[i - 1] == b[j - 1] else 1
            fila[j] = min(anterior[j] + 1, fila[j - 1] + 1, anterior[j - 1] + costo)
            traspuestas = i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]
            if traspuestas:
                fila[j] = min(fila[j], previa[j - 2] + 1)
        previa = anterior
    return fila[-1]


def _dimensiones(texto: str) -> tuple[Decimal, ...]:
    coincidencia = PATRON_MEDIDA.search(texto)
    if coincidencia is None:  # pragma: no cover - el catálogo siempre trae medidas válidas
        raise ValueError(f"medida del catálogo ilegible: {texto!r}")
    return leer_medida(coincidencia).dimensiones


def medida_del_catalogo(medida: MedidaEscrita) -> str | None:
    """Medida del catálogo que corresponde a lo escrito, o None si no hay una sola.
    Con tres valores, tienen que coincidir en orden. Con dos, se leen como ancho x alto."""
    if len(medida.dimensiones) == 3:
        return _CATALOGO.get(medida.dimensiones)
    ancho, alto = medida.dimensiones
    encontradas = {m for d, m in _CATALOGO.items() if (d[0], d[2]) == (ancho, alto)}
    return encontradas.pop() if len(encontradas) == 1 else None


_NUMERO: Final = r"\d+(?:,\d+)?"


_UNIDAD: Final = r"(?:\s*(?P<u{n}>cm|mm|centimetros?|milimetros?)\b)?"


_SEPARADOR: Final = r"\s*(?:x|por|\*)\s*"


PATRON_MEDIDA: Final = re.compile(
    rf"(?<![\d,])(?P<a>{_NUMERO}){_UNIDAD.format(n=1)}{_SEPARADOR}"
    rf"(?P<b>{_NUMERO}){_UNIDAD.format(n=2)}"
    rf"(?:{_SEPARADOR}(?P<c>{_NUMERO}){_UNIDAD.format(n=3)})?"
    r"(?![\d,])"
)


def leer_medida(coincidencia: re.Match[str]) -> MedidaEscrita:
    """Convierte una coincidencia de PATRON_MEDIDA. Si alguna dimensión dice «mm», todas se
    toman en milímetros (nadie escribe «300 mm x 40 cm»)."""
    unidades = {coincidencia.group(f"u{n}") or "" for n in (1, 2, 3)}
    en_mm = any(u.startswith("m") for u in unidades)
    valores = [coincidencia.group(g) for g in ("a", "b", "c") if coincidencia.group(g)]
    dimensiones = tuple(_decimal(v) / (10 if en_mm else 1) for v in valores)
    return MedidaEscrita(tuple(d.normalize() for d in dimensiones))


def _decimal(texto: str) -> Decimal:
    return Decimal(texto.replace(",", "."))


LARGO_MAXIMO: Final = 500


MARCADOR_MEDIDA: Final = "<medida>"


# «1.000» y «2.500.000» son miles (convención argentina); «1,5» es decimal.
_MILES: Final = re.compile(r"^\d{1,3}(?:\.\d{3})+$")


_DECIMAL: Final = re.compile(r"^\d+(?:,\d+)?$")


_SIGNOS: Final = re.compile(r"[^\w<>,.\s]|(?<!\d)[,.]|[,.](?!\d)")


_K_PEGADA: Final = re.compile(r"(?<=\d)k\b")


_FACTORES: Final[dict[str, int]] = {
    "mil": 1000,
    "k": 1000,
    "millon": 1_000_000,
    "millones": 1_000_000,
}


_SIGNO_POR: Final = "\u00d7"


def sin_tildes(texto: str) -> str:
    descompuesto = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in descompuesto if not unicodedata.combining(c))


def normalizar(texto: str) -> TextoNormalizado:
    recortado = texto[:LARGO_MAXIMO]
    base = _K_PEGADA.sub(" k", sin_tildes(recortado.lower()).replace(_SIGNO_POR, " x "))
    medidas = tuple(leer_medida(m) for m in PATRON_MEDIDA.finditer(base))
    con_marcador = PATRON_MEDIDA.sub(f" {MARCADOR_MEDIDA} ", base)
    palabras = tuple(_SIGNOS.sub(" ", con_marcador).split())
    return TextoNormalizado(recortado, palabras, medidas, tuple(_cantidades(palabras)))


def _cantidades(palabras: tuple[str, ...]) -> list[int]:
    """Enteros positivos del texto, fuera de las medidas: «500», «1.000», «2 mil», «1,5 mil»,
    «quinientas», «dos mil quinientas». Un decimal sin multiplicador no es una cantidad."""
    encontradas: list[int] = []
    i = 0
    while i < len(palabras):
        valor, consumidas = numero_en(palabras, i)
        if valor is not None and valor > 0:
            encontradas.append(valor)
        i += max(consumidas, 1)
    return encontradas


def numero_en(palabras: tuple[str, ...], i: int) -> tuple[int | None, int]:
    """(entero o None, palabras consumidas) del número que empieza en `i`."""
    leido = leer_numero(palabras, i)
    if leido is not None:
        return leido
    base = _digitos(palabras[i])
    if base is None:
        return None, 1
    siguiente = palabras[i + 1] if i + 1 < len(palabras) else ""
    if siguiente in _FACTORES:
        return _entero(base * _FACTORES[siguiente]), 2
    return _entero(base), 1


def _digitos(palabra: str) -> Decimal | None:
    if _MILES.match(palabra):
        return Decimal(palabra.replace(".", ""))
    if _DECIMAL.match(palabra):
        try:
            return Decimal(palabra.replace(",", "."))
        except InvalidOperation:  # pragma: no cover - el patrón ya lo garantiza
            return None
    return None


def _entero(valor: Decimal) -> int | None:
    return int(valor) if valor == valor.to_integral_value() else None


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
        f"{raiz}{fin}": valor
        for raiz, valor in (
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


# Dimensiones de cada medida del catálogo (ancho x fuelle x alto), incluidas las «12» anteriores.
_CATALOGO: Final[dict[tuple[Decimal, ...], str]] = {
    **{_dimensiones(t): v for t, v in TEXTOS_ANTERIORES.items()},
    **{_dimensiones(m): m for m in MEDIDAS},
}


_COLOR: Final = raiz("color")


_REGLAS: Final[dict[str, tuple[frozenset[str], ...]]] = {
    "persona": _clausulas(
        "persona", "humano", "asesor", "vendedor", "llamar", "llamame", "hablar alguien"
    ),
    "pedido_minimo": _clausulas("minimo", "cuantas menos", "pocas", "cantidad chica"),
    "plazos": _clausulas("plazo", "demora", "tardan", "cuando entregan", "urgente", "dias"),
    "envios": _clausulas("envio", "envian", "enviar", "mandan", "domicilio", "flete", "retirar"),
    "cotizar": _clausulas("precio", "cotizar", "cotizacion", "presupuesto", "cuesta", "sale"),
    "materiales": _clausulas("material", "gramaje", "gramos", "reciclado", "resistente", "papel"),
}


_RAICES_VACIAS: Final = frozenset(raiz(p) for p in _VACIAS)
