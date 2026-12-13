# SPDX-License-Identifier: AGPL-3.0-or-later
"""Huella del frontend servido en modo `MADY_CTA_FILTRO=false` (lo que ve el público).

Garantía: de release a release, mientras se trabaja solo en backend, el frontend no cambia. Se
calcula un SHA-256 por archivo de `frontend/`; los HTML se resuelven con el mismo programa awk que
usa `deploy/instalar.sh` (modo «original»), así que se mide lo que se instala. Los archivos que
solo sirven al modo filtro no entran: el modo `true` queda fuera de la guarda.

Uso:
  python backend/tools/huella_frontend.py                    # JSON de la huella de este checkout
  python backend/tools/huella_frontend.py --actualizar       # reescribe la línea base versionada
  python backend/tools/huella_frontend.py --comparar DIR     # compara este checkout con otro
  (DIR: raíz de otro checkout o export con `frontend/`; ver scripts/verificar-frontend-igual.sh)
Códigos: 0 igual, 1 hay diferencias, 2 uso o error.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
BASE = RAIZ / "backend" / "tests" / "frontend_baseline.json"

# Solo se cargan desde bloques `mp-cta:filtro` de index.html: el modo `true` no entra en la guarda.
SOLO_MODO_FILTRO = (
    "assets/css/escribinos.css",
    "assets/css/asistente.css",
    "assets/js/asistente/",
)


def _programa_awk(raiz: Path) -> str:
    instalar = raiz / "deploy" / "instalar.sh"
    texto = instalar.read_text(encoding="utf-8") if instalar.is_file() else ""
    m = re.search(r"awk -v modo=\"\$cta_modo\" '(.*?)' \"\$archivo\"", texto, re.S)
    return m.group(1) if m else ""


def _resolver_original(ruta: Path, programa: str) -> bytes:
    """El HTML como queda instalado con MADY_CTA_FILTRO=false; sin bloques queda igual."""
    contenido = ruta.read_bytes()
    if not programa or b"mp-cta:" not in contenido:
        return contenido
    if shutil.which("awk") is None:
        raise SystemExit("falta awk para resolver los bloques mp-cta")
    with tempfile.TemporaryDirectory() as tmp:
        awk = Path(tmp) / "bloques.awk"
        awk.write_text(programa, encoding="utf-8")
        return subprocess.run(
            ["awk", "-v", "modo=original", "-f", str(awk), str(ruta)],
            capture_output=True,
            check=True,
            timeout=30,
        ).stdout


def huella(raiz: Path = RAIZ) -> dict[str, str]:
    frontend = raiz / "frontend"
    programa = _programa_awk(raiz) or _programa_awk(RAIZ)
    resultado: dict[str, str] = {}
    for ruta in sorted(p for p in frontend.rglob("*") if p.is_file()):
        rel = ruta.relative_to(frontend).as_posix()
        if rel.startswith(SOLO_MODO_FILTRO):
            continue
        datos = _resolver_original(ruta, programa) if ruta.suffix == ".html" else ruta.read_bytes()
        resultado[rel] = hashlib.sha256(datos).hexdigest()
    return resultado


def diferencias(esperada: dict[str, str], actual: dict[str, str]) -> list[str]:
    lineas = [
        f"  cambió:    {k}"
        for k in sorted(esperada.keys() & actual.keys())
        if esperada[k] != actual[k]
    ]
    lineas += [f"  agregado:  {k}" for k in sorted(actual.keys() - esperada.keys())]
    lineas += [f"  quitado:   {k}" for k in sorted(esperada.keys() - actual.keys())]
    return lineas


def main(argv: list[str]) -> int:
    if not argv:
        print(json.dumps(huella(), indent=2, sort_keys=True))
        return 0
    if argv == ["--actualizar"]:
        BASE.write_text(json.dumps(huella(), indent=2, sort_keys=True) + "\n", encoding="utf-8")
        print(f"línea base actualizada: {BASE.relative_to(RAIZ)} (revisá el diff en el PR)")
        return 0
    if len(argv) == 2 and argv[0] == "--comparar":
        otra = Path(argv[1])
        if not (otra / "frontend").is_dir():
            print(f"{otra} no tiene frontend/", file=sys.stderr)
            return 2
        dif = diferencias(huella(otra), huella())
        print("\n".join(dif) if dif else "frontend servido idéntico (modo original)")
        return 1 if dif else 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
