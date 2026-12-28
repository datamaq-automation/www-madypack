# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/arquitectura/test_main_al_final.py
"""Un script con bloque `__main__` lo lleva al final: lo que se define después no existe al correr.

Con `python -m modulo`, el bloque corre en su lugar del archivo. Si hay `def` o `class` después,
la función falla con `NameError` solo en producción, porque los tests importan el módulo entero
(caso del export de cotizaciones, 04/12/2026).
"""

from __future__ import annotations

import ast
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[3] / "src"
DEFINICIONES = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)


def _es_bloque_main(nodo: ast.stmt) -> bool:
    if not isinstance(nodo, ast.If):
        return False
    prueba = ast.unparse(nodo.test)
    return "__name__" in prueba and "__main__" in prueba


def _definiciones_despues_del_main(archivo: Path) -> list[str]:
    cuerpo = ast.parse(archivo.read_text(encoding="utf-8")).body
    posiciones = [i for i, nodo in enumerate(cuerpo) if _es_bloque_main(nodo)]
    if not posiciones:
        return []
    return [n.name for n in cuerpo[posiciones[0] + 1 :] if isinstance(n, DEFINICIONES)]


def test_ningun_script_define_funciones_despues_del_bloque_main() -> None:
    infractores = {
        str(archivo.relative_to(RAIZ)): nombres
        for archivo in sorted(RAIZ.rglob("*.py"))
        if (nombres := _definiciones_despues_del_main(archivo))
    }
    assert infractores == {}, f"definiciones después del bloque __main__: {infractores}"


def test_el_detector_encuentra_una_definicion_posterior(tmp_path: Path) -> None:
    malo = tmp_path / "malo.py"
    malo.write_text(
        'if __name__ == "__main__":\n    main()\n\n\ndef main() -> None:\n    pass\n',
        encoding="utf-8",
    )
    assert _definiciones_despues_del_main(malo) == ["main"]
