# SPDX-License-Identifier: AGPL-3.0-or-later
# src/domain/asistente/services/traza.py
"""Modo de trazabilidad pedagógica paso a paso para aula-taller (#276)."""

from __future__ import annotations

from dataclasses import asdict, dataclass

from src.domain.asistente.services.cfg import NodoSintactico, gramatica_pedidos, parsear_cfg
from src.domain.asistente.services.dcg import parsear_dcg
from src.domain.asistente.services.dialogo import Lexico
from src.domain.asistente.services.ir_booleano import IndiceBooleano
from src.domain.asistente.services.ir_vectorial import MotorVectorial
from src.domain.asistente.services.morfologia import analizar_semantica
from src.domain.asistente.services.ngrams import ClasificadorNGrams
from src.domain.asistente.services.segmentacion import segmentar_oraciones
from src.domain.asistente.value_objects import sin_tildes


@dataclass(frozen=True, slots=True)
class TrazaPedagogica:
    """Instantánea serializable de todas las etapas NLP e IR sobre un mensaje."""

    oraciones: tuple[str, ...]
    morfologia: tuple[dict[str, object], ...]
    intencion: str
    roles: tuple[dict[str, str], ...]
    arbol_cfg: dict[str, object] | None
    slots_dcg: dict[str, object] | None
    puntajes_ngrams: dict[str, float]
    hits_booleanos: tuple[str, ...]
    ranking_vectorial: tuple[dict[str, object], ...]

    def a_dict(self) -> dict[str, object]:
        """Devuelve la traza completa como diccionario JSON-serializable."""
        return asdict(self)


def _serializar_arbol(nodo: NodoSintactico) -> dict[str, object]:
    return {
        "simbolo": nodo.simbolo,
        "valor": nodo.valor,
        "hijos": [_serializar_arbol(h) for h in nodo.hijos],
    }


def _hits_booleano(indice: IndiceBooleano | None, consulta: str) -> tuple[str, ...]:
    if indice is None or not consulta.strip():
        return ()
    try:
        return indice.buscar(consulta)
    except ValueError:
        return ()


def inspeccionar_mensaje(
    texto: str,
    lexico: Lexico,
    *,
    clasificador_ngrams: ClasificadorNGrams | None = None,
    indice_booleano: IndiceBooleano | None = None,
    motor_vectorial: MotorVectorial | None = None,
    consulta_booleana: str = "",
) -> TrazaPedagogica:
    """Ejecuta el pipeline NLP/IR completo devolviendo una traza inspeccionable."""
    oraciones = segmentar_oraciones(texto)
    sem = analizar_semantica(texto, lexico)
    morfologia = tuple(asdict(t) for t in sem.tokens)
    roles = tuple({"rol": r.rol, "valor": r.valor} for r in sem.roles)

    palabras = tuple(sin_tildes(texto.lower()).split())
    arboles = parsear_cfg(palabras, gramatica_pedidos())
    arbol_cfg = _serializar_arbol(arboles[0]) if arboles else None

    dcg = parsear_dcg(texto, lexico)
    slots_dcg = asdict(dcg) if dcg is not None else None
    puntajes = clasificador_ngrams.puntuar(texto) if clasificador_ngrams is not None else {}
    hits_bool = _hits_booleano(indice_booleano, consulta_booleana)
    ranking_vec = (
        tuple({"id": r.id, "similitud": r.similitud} for r in motor_vectorial.buscar(texto))
        if motor_vectorial is not None
        else ()
    )
    return TrazaPedagogica(
        oraciones=oraciones,
        morfologia=morfologia,
        intencion=sem.intencion,
        roles=roles,
        arbol_cfg=arbol_cfg,
        slots_dcg=slots_dcg,
        puntajes_ngrams=puntajes,
        hits_booleanos=hits_bool,
        ranking_vectorial=ranking_vec,
    )
