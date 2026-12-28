# SPDX-License-Identifier: AGPL-3.0-or-later
# src/application/precios/mappers/valores_de_lista.py
"""Valores vigentes de la lista v2 (#289): costos por bolsa y margen, leídos de un puerto.

El puerto `FuenteDeValoresGateway` entrega el contenido vigente de una clave en una fecha, o None
(pendiente). Adaptadores: en memoria (pruebas), YAML (respaldo) y, desde la raíz de composición, el
repositorio de valores con vigencia (SQL). `ConRespaldo` consulta la fuente principal y, si una
clave no tiene valor, la de respaldo.

Sin valor no hay precio: el costo queda en None y la bolsa, PENDIENTE. Nunca cero. Un contenido que
no es un número es error, y el mensaje nombra la clave, nunca el valor.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterator
from datetime import date
from decimal import Decimal, InvalidOperation
from itertools import product

from src.application.precios.dtos.valores import (
    CLAVE_IMPRESION as CLAVE_IMPRESION,
)
from src.application.precios.dtos.valores import (
    CLAVE_MANIJAS as CLAVE_MANIJAS,
)
from src.application.precios.dtos.valores import (
    CLAVE_MARGEN as CLAVE_MARGEN,
)
from src.application.precios.dtos.valores import (
    CLAVE_MARGEN_PISO as CLAVE_MARGEN_PISO,
)
from src.application.precios.dtos.valores import (
    CLAVE_MARGEN_TECHO as CLAVE_MARGEN_TECHO,
)
from src.application.precios.dtos.valores import (
    PREFIJO as PREFIJO,
)
from src.application.precios.dtos.valores import (
    MargenDeLista as MargenDeLista,
)
from src.application.precios.dtos.valores import (
    ValoresDeLista as ValoresDeLista,
)
from src.application.precios.dtos.valores import (
    clave_base as clave_base,
)
from src.domain.compartido.value_objects import Catalogo
from src.domain.precios.exceptions import ValorDeListaInvalido as ValorDeListaInvalido
from src.domain.precios.ports import FuenteDeValoresGateway as FuenteDeValoresGateway
from src.domain.precios.services import gramaje_de_combinacion


def bases_del_catalogo(catalogo: Catalogo) -> Iterator[tuple[str, str, int]]:
    """Las ternas (papel, medida, gramaje) que usan las combinaciones del catálogo, sin repetir."""
    vistas: set[tuple[str, str, int]] = set()
    for papel, medida, manija, logo in product(
        catalogo.papeles, catalogo.medidas, catalogo.manijas, catalogo.logos
    ):
        terna = (papel, medida, gramaje_de_combinacion(papel, medida, manija, logo))
        if terna not in vistas:
            vistas.add(terna)
            yield terna


CLAVES_DE_MARGEN = (CLAVE_MARGEN, CLAVE_MARGEN_PISO, CLAVE_MARGEN_TECHO)
MARGEN_TOPE = Decimal("0.30")  # decisión del dueño: margen de ganancia de 0 a 30 %


def claves_de_lista(catalogo: Catalogo) -> frozenset[str]:
    """Las únicas claves que lee la lista v2. Otra clave no se puede registrar."""
    bases = {clave_base(*t) for t in bases_del_catalogo(catalogo)}
    return frozenset({*bases, CLAVE_MANIJAS, CLAVE_IMPRESION, *CLAVES_DE_MARGEN})


def validar_contenido(clave: str, contenido: str) -> Decimal:
    """Número finito y no negativo; el margen, de 0 a 0,30. Los mensajes nunca traen el valor."""
    try:
        numero = Decimal(contenido.strip())
    except InvalidOperation:
        raise ValorDeListaInvalido(f"el valor de '{clave}' no es un número") from None
    if not numero.is_finite() or numero < 0:
        raise ValorDeListaInvalido(f"el valor de '{clave}' debe ser un número no negativo")
    if clave in CLAVES_DE_MARGEN and numero > MARGEN_TOPE:
        raise ValorDeListaInvalido(f"el valor de '{clave}' debe estar entre 0 y 0.30 (0 % a 30 %)")
    return numero


def _numero(fuente: FuenteDeValoresGateway, clave: str, fecha: date) -> Decimal | None:
    contenido = fuente.contenido(clave, fecha)
    return None if contenido is None else validar_contenido(clave, contenido)


def leer_valores_de_lista(
    fuente: FuenteDeValoresGateway, fecha: date, catalogo: Catalogo
) -> ValoresDeLista:
    """Lee de la fuente los valores vigentes en la fecha. Lo que falta queda en None."""
    base = {t: _numero(fuente, clave_base(*t), fecha) for t in bases_del_catalogo(catalogo)}
    margen, piso, techo = (_numero(fuente, clave, fecha) for clave in CLAVES_DE_MARGEN)
    return ValoresDeLista(
        base=base,
        manijas=_numero(fuente, CLAVE_MANIJAS, fecha),
        impresion=_numero(fuente, CLAVE_IMPRESION, fecha),
        margen=(
            None
            if margen is None or piso is None or techo is None
            else MargenDeLista(margen, piso, techo)
        ),
    )


def _usados(valores: ValoresDeLista) -> dict[str, Decimal]:
    usados = {clave_base(*t): costo for t, costo in valores.base.items() if costo is not None}
    if valores.manijas is not None:
        usados[CLAVE_MANIJAS] = valores.manijas
    if valores.impresion is not None:
        usados[CLAVE_IMPRESION] = valores.impresion
    if valores.margen is not None:
        m = valores.margen
        usados |= {CLAVE_MARGEN: m.margen, CLAVE_MARGEN_PISO: m.piso, CLAVE_MARGEN_TECHO: m.techo}
    return usados


def version_de_valores(valores: ValoresDeLista, fecha: date) -> str:
    """Versión de la política de la lista (ISO 9001: trazabilidad), sin ningún valor.

    Lleva la fecha de vigencia y una huella SHA-256 de la vigencia y de las claves y valores usados
    (claves ordenadas, decimales en formato fijo sin ceros sobrantes). Como la base de valores
    nunca borra, con la fecha se reconstruye el conjunto y se comprueba la huella.
    El mismo valor escrito distinto (12.5 o 12.50) da la misma huella. Sin valores, «pendiente»."""
    usados = _usados(valores)
    if not usados:
        return "pendiente"
    canonico = json.dumps(
        {
            "vigencia": fecha.isoformat(),
            "valores": {clave: format(numero.normalize(), "f") for clave, numero in usados.items()},
        },
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )
    huella = hashlib.sha256(canonico.encode("utf-8")).hexdigest()[:16]
    return f"valores;vigencia={fecha.isoformat()};huella={huella}"
