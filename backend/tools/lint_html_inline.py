# SPDX-License-Identifier: AGPL-3.0-or-later
"""ESLint sobre el JavaScript embebido en el HTML del sitio (#240, ítem 2; #493).

Uso (desde backend/): python -m tools.lint_html_inline

`eslint frontend/assets/js` no ve el JS que vive dentro de `<script>` en `frontend/*.html` (la
mayor parte de `index.html`, ver #76). Esta herramienta resuelve los bloques `mp-cta` de cada modo
(`original` y `filtro`, con el mismo programa awk de `deploy/instalar.sh`), extrae los `<script>`
en línea (sin `src`, sin JSON ni import map) y corre ESLint sobre cada uno por la entrada
estándar, con el nombre `frontend/assets/js/_inline/<página>-<modo>-<n>.js` para que valga la
misma configuración (`eslint.config.mjs`, con su bloque para `_inline`).

Códigos de salida: 0 = sin hallazgos; 1 = hay hallazgos; 3 = falta Node o `npm ci` (ci.sh decide
si omitir o fallar según CI_ESTRICTO). Solo lee archivos; no modifica nada.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
FRONTEND = RAIZ / "frontend"
INSTALAR = RAIZ / "deploy" / "instalar.sh"
MODOS = ("original", "filtro")
_SCRIPT = re.compile(r"<script(?P<atributos>[^>]*)>(?P<cuerpo>.*?)</script>", re.S)


def programa_awk() -> str:
    """El programa que usa instalar.sh para resolver los bloques mp-cta (una sola fuente)."""
    texto = INSTALAR.read_text(encoding="utf-8")
    encontrado = re.search(r"awk -v modo=\"\$cta_modo\" '(.*?)' \"\$archivo\"", texto, re.S)
    if encontrado is None:
        raise RuntimeError("no se encontró el programa awk de mp-cta en deploy/instalar.sh")
    return encontrado.group(1)


def resolver(html: str, modo: str, programa: str, carpeta: Path) -> str:
    entrada = carpeta / "entrada.html"
    entrada.write_text(html, encoding="utf-8")
    script = carpeta / "bloques.awk"
    script.write_text(programa, encoding="utf-8")
    salida = subprocess.run(
        ["awk", "-v", f"modo={modo}", "-f", str(script), str(entrada)],
        capture_output=True,
        text=True,
        check=True,
    )
    return salida.stdout


def bloques_en_linea(html: str) -> Iterator[str]:
    """Cuerpos de los <script> con código: sin `src`, sin JSON (ld+json, import map)."""
    for encontrado in _SCRIPT.finditer(html):
        atributos = encontrado.group("atributos")
        if re.search(r"\bsrc\s*=", atributos) or "json" in atributos or "importmap" in atributos:
            continue
        if encontrado.group("cuerpo").strip():
            yield encontrado.group("cuerpo")


def main() -> int:
    eslint = RAIZ / "scripts" / "node" / "node_modules" / ".bin" / "eslint"
    config = RAIZ / "scripts" / "node" / "eslint.config.mjs"
    if shutil.which("node") is None or not eslint.exists():
        print("lint_html_inline: falta Node 20+ o 'npm ci --prefix scripts/node'", file=sys.stderr)
        return 3
    programa = programa_awk()
    hallazgos = 0
    revisados = 0
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        for pagina in sorted(FRONTEND.glob("*.html")):
            html = pagina.read_text(encoding="utf-8")
            for modo in MODOS:
                resuelto = resolver(html, modo, programa, Path(tmp))
                for n, cuerpo in enumerate(bloques_en_linea(resuelto), start=1):
                    revisados += 1
                    nombre = f"frontend/assets/js/_inline/{pagina.stem}-{modo}-{n}.js"
                    corrida = subprocess.run(
                        [str(eslint), "-c", str(config), "--stdin", "--stdin-filename", nombre],
                        input=cuerpo,
                        capture_output=True,
                        text=True,
                        cwd=RAIZ,
                        check=False,
                    )
                    if corrida.returncode != 0:
                        hallazgos += 1
                        print(f"-- {pagina.name} (modo {modo}, script {n})")
                        print(corrida.stdout or corrida.stderr)
    print(f"JS embebido: {revisados} scripts revisados, {hallazgos} con hallazgos")
    return 1 if hallazgos else 0


if __name__ == "__main__":
    sys.exit(main())
