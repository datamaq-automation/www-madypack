# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/adapters/test_chatwoot_sqlite_solo_nuevos.py
"""El repositorio devuelve solo los mensajes desde el cursor, sin cambiar su significado (#540)."""

from __future__ import annotations

from pathlib import Path

import pytest
from src.domain.asistente.value_objects import MensajeOperador
from src.infrastructure.sqlite.repositories.chatwoot import EstadoChatwootSQLite


@pytest.mark.parametrize(
    ("desde", "textos", "siguiente"),
    [
        (-1, ["uno", "dos", "tres"], 3),
        (0, ["uno", "dos", "tres"], 3),
        (2, ["tres"], 3),
        (3, [], 3),
        (9, [], 3),
        (2**70, [], 3),
    ],
)
def test_entrantes_desde_el_cursor(
    tmp_path: Path, desde: int, textos: list[str], siguiente: int
) -> None:
    estado = EstadoChatwootSQLite(tmp_path / "asistente.sqlite")
    for numero, texto in enumerate(("uno", "dos", "tres")):
        estado.encolar("s1", MensajeOperador(id=str(numero), conversacion_id="s1", contenido=texto))
    estado.encolar("s2", MensajeOperador(id="otro", conversacion_id="s2", contenido="ajeno"))

    nuevos, proximo = estado.entrantes("s1", desde)

    assert [m.contenido for m in nuevos] == textos
    assert proximo == siguiente
