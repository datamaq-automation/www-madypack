# SPDX-License-Identifier: AGPL-3.0-or-later
"""htmlhint sobre el HTML que se publica en cada modo del CTA (#240, ítem 2).

Uso (desde backend/): python -m tools.lint_html_modos

`htmlhint` sobre el fuente de `frontend/*.html` ve los dos modos a la vez (los bloques `mp-cta`
original y filtro), y eso da falsos errores de etiquetas sin cerrar. Esta herramienta resuelve los
bloques de cada modo con el mismo programa awk de `deploy/instalar.sh` (como `lint_html_inline`) y
corre htmlhint sobre cada resultado: lo que se valida es lo que se publica.

Códigos de salida: 0 = sin hallazgos; 1 = hay hallazgos; 3 = falta Node o `npm ci` en la raíz
(ci.sh decide si omitir o fallar según CI_ESTRICTO). Solo lee archivos; no modifica nada.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from tools import lint_html_inline as base

HTMLHINT = base.RAIZ / "scripts" / "node" / "node_modules" / ".bin" / "htmlhint"
# Páginas públicas, como en ci.sh (el otro .html de frontend/ es verificación de Google).
PAGINAS = ("index.html", "404.html", "politica-de-privacidad.html")


def main() -> int:
    if shutil.which("node") is None or not HTMLHINT.exists():
        print("lint_html_modos: falta Node 20+ o 'npm ci --prefix scripts/node'", file=sys.stderr)
        return 3
    programa = base.programa_awk()
    paginas = [base.FRONTEND / nombre for nombre in PAGINAS]
    fallas = 0
    revisadas = 0
    with tempfile.TemporaryDirectory() as tmp:
        for modo in base.MODOS:
            carpeta = Path(tmp) / modo
            carpeta.mkdir()
            archivos = []
            for pagina in paginas:
                fuente = pagina.read_text(encoding="utf-8")
                resuelto = base.resolver(fuente, modo, programa, carpeta)
                destino = carpeta / pagina.name
                destino.write_text(resuelto, encoding="utf-8")
                archivos.append(str(destino))
            revisadas += len(archivos)
            corrida = subprocess.run(
                [str(HTMLHINT), *archivos],
                capture_output=True,
                text=True,
                cwd=base.RAIZ,
                check=False,
            )
            if corrida.returncode != 0:
                fallas += 1
                print(f"-- modo {modo}")
                print(corrida.stdout or corrida.stderr)
    print(f"HTML por modo: {revisadas} páginas revisadas, {fallas} modos con hallazgos")
    return 1 if fallas else 0


if __name__ == "__main__":
    sys.exit(main())
