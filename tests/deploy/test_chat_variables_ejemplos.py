# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/deploy/test_chat_variables_ejemplos.py
"""Variables de chat (Chatwoot, asistente, ES_WHATSAPP) de los ejemplos frente a config.py.

Falla si un ejemplo nombra una variable que `Ajustes` no lee (por ejemplo CHATWOOT_TOKEN), o si
`Ajustes` lee una variable de chat que el ejemplo no menciona. Cuenta las líneas comentadas.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from src.infrastructure.settings.config import Ajustes

RAIZ = Path(__file__).resolve().parents[2]
EJEMPLOS = [
    RAIZ / ".env.example",
    RAIZ / "deploy" / "staging.env.ejemplo",
    RAIZ / "deploy" / "produccion.env.ejemplo",
]
PREFIJOS = ("CHATWOOT_", "ASISTENTE_")
ESPECIFICAS = {"ES_WHATSAPP"}
RE_VARIABLE = re.compile(r"^#?\s*([A-Z][A-Z0-9_]*)=", re.MULTILINE)


def _es_de_chat(nombre: str) -> bool:
    return nombre.startswith(PREFIJOS) or nombre in ESPECIFICAS


def _variables_que_lee_ajustes() -> set[str]:
    nombres: set[str] = set()
    for nombre_campo, info in Ajustes.model_fields.items():
        alias = info.validation_alias if isinstance(info.validation_alias, str) else None
        nombres.add((alias or nombre_campo).upper())
    return {n for n in nombres if _es_de_chat(n)}


def _variables_del_ejemplo(ruta: Path) -> set[str]:
    texto = ruta.read_text(encoding="utf-8")
    return {m.group(1) for m in RE_VARIABLE.finditer(texto) if _es_de_chat(m.group(1))}


def test_ajustes_lee_las_variables_de_chat_esperadas() -> None:
    assert _variables_que_lee_ajustes() >= {
        "CHATWOOT_URL",
        "CHATWOOT_INBOX_ID",
        "CHATWOOT_WEBHOOK_SECRET",
        "ES_WHATSAPP",
    }


@pytest.mark.parametrize("ejemplo", EJEMPLOS, ids=lambda p: p.name)
def test_ejemplo_no_nombra_variables_de_chat_que_ajustes_no_lee(ejemplo: Path) -> None:
    sobrantes = _variables_del_ejemplo(ejemplo) - _variables_que_lee_ajustes()
    assert not sobrantes, (
        f"{ejemplo.name} nombra variables que config.py no lee: {sorted(sobrantes)}"
    )


@pytest.mark.parametrize("ejemplo", EJEMPLOS, ids=lambda p: p.name)
def test_ejemplo_nombra_todas_las_variables_de_chat_que_ajustes_lee(ejemplo: Path) -> None:
    faltantes = _variables_que_lee_ajustes() - _variables_del_ejemplo(ejemplo)
    assert not faltantes, f"{ejemplo.name} no menciona: {sorted(faltantes)}"


def test_chatwoot_token_ya_no_esta_en_el_ejemplo_del_repo() -> None:
    assert "CHATWOOT_TOKEN" not in (RAIZ / ".env.example").read_text(encoding="utf-8")
