# SPDX-License-Identifier: AGPL-3.0-or-later
"""Informe de evidencia de controles técnicos (ISO 27001 cláusulas 9.1 y 9.2, A.8.8; SGSI opción A).

Uso: PYTHONPATH=src python -m tools.informe_evidencia [--db RUTA] [--estado-respaldo ARCHIVO]
     [--plazo-meses N] [--auditar] [--salida ARCHIVO] [--ahora ISO]

Junta en un informe Markdown fechado lo que el repo y, si se indican, la base y el estado del
respaldo permiten comprobar sin tocar nada:
1. Versión: commit, rama y si el árbol está limpio.
2. Dependencias: huella SHA-256 de los archivos de requisitos y, con --auditar, el resultado de
   `pip-audit` (si no está instalado, queda "no ejecutado": no se inventa un resultado).
3. Cabeceras de seguridad que la plantilla del vhost de producción declara (presencia, no valor).
4. Con --db: permisos de la base y su carpeta, y la simulación de retención (solo conteos).
5. Con --estado-respaldo: antigüedad del último respaldo (`ultimo-respaldo.json`).

El resultado de `./scripts/ci.sh` NO se repite acá: se reporta en cada PR. Nunca imprime datos
personales, rutas de respaldos, secretos ni valores de configuración. Solo lectura.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import stat
import subprocess
import sys
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

from src.domain.cotizaciones.value_objects import PLAZO_DATOS_MESES
from src.infrastructure.cli import purga
from src.infrastructure.cli.reloj import RelojSistema
from src.infrastructure.settings.config import RAIZ_REPO

REQUISITOS = ("requirements/requirements.txt", "requirements/requirements-dev.txt")
VHOST = "deploy/vhost-produccion.conf.ejemplo"
CABECERAS = (
    "X-Content-Type-Options",
    "Referrer-Policy",
    "X-Frame-Options",
    "Permissions-Policy",
    "Content-Security-Policy-Report-Only",
)
_PLAZO_COMANDO_SEGUNDOS = 120


def _git(raiz: Path, *args: str) -> str:
    try:
        salida = subprocess.run(
            ["git", "-C", str(raiz), *args],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return ""
    return salida.stdout.strip() if salida.returncode == 0 else ""


def seccion_version(raiz: Path) -> list[str]:
    commit = _git(raiz, "rev-parse", "--short=12", "HEAD") or "desconocido"
    rama = _git(raiz, "rev-parse", "--abbrev-ref", "HEAD") or "desconocida"
    cambios = len(_git(raiz, "status", "--porcelain").splitlines())
    return [
        "## 1. Versión",
        f"- commit: `{commit}` · rama: `{rama}`",
        f"- árbol: {'limpio' if cambios == 0 else f'{cambios} archivos con cambios sin commitear'}",
    ]


def huella(ruta: Path) -> str:
    return hashlib.sha256(ruta.read_bytes()).hexdigest()[:16]


def auditar() -> str:
    """Resultado de pip-audit sobre los requisitos, o 'no ejecutado' si no está instalado."""
    programa = shutil.which("pip-audit")
    if programa is None:
        return "no ejecutado (pip-audit no está instalado)"
    resultado = []
    for nombre in REQUISITOS:
        ruta = RAIZ_REPO / nombre
        try:
            corrida = subprocess.run(
                [programa, "-r", str(ruta), "--no-deps", "--disable-pip", "-f", "json"],
                capture_output=True,
                text=True,
                timeout=_PLAZO_COMANDO_SEGUNDOS,
                check=False,
            )
            datos = json.loads(corrida.stdout)
            hallazgos = sum(len(d.get("vulns", [])) for d in datos.get("dependencies", []))
            resultado.append(f"{Path(nombre).name}: {hallazgos} vulnerabilidades conocidas")
        except (subprocess.TimeoutExpired, json.JSONDecodeError, OSError):
            resultado.append(f"{Path(nombre).name}: sin resultado (falló la consulta)")
    return "; ".join(resultado)


def seccion_dependencias(raiz: Path, con_auditoria: bool) -> list[str]:
    lineas = ["## 2. Dependencias"]
    for nombre in REQUISITOS:
        ruta = raiz / nombre
        valor = f"sha256 `{huella(ruta)}…`" if ruta.is_file() else "no existe"
        lineas.append(f"- {Path(nombre).name}: {valor}")
    if con_auditoria:
        lineas.append(f"- pip-audit: {auditar()}")
    else:
        lineas.append("- pip-audit: no solicitado (usar --auditar; consulta la red)")
    return lineas


def seccion_cabeceras(raiz: Path) -> list[str]:
    ruta = raiz / VHOST
    texto = ruta.read_text(encoding="utf-8") if ruta.is_file() else ""
    declaradas = {
        linea.split()[3]
        for linea in texto.splitlines()
        if linea.strip().startswith("Header always set") and len(linea.split()) > 3
    }
    lineas = ["## 3. Cabeceras de la plantilla del vhost de producción"]
    for cabecera in CABECERAS:
        lineas.append(f"- {cabecera}: {'declarada' if cabecera in declaradas else 'AUSENTE'}")
    lineas.append(
        "- Es la plantilla del repo, no lo que sirve hoy el servidor (eso lo mide DevOps)."
    )
    return lineas


def _modo(ruta: Path) -> str:
    return oct(stat.S_IMODE(ruta.stat().st_mode))[2:]


def seccion_base(ruta_db: Path, plazo_meses: int, ahora: datetime) -> list[str]:
    lineas = ["## 4. Base de cotizaciones"]
    if not ruta_db.is_file():
        return [*lineas, "- la base indicada no existe"]
    lineas.append(f"- permisos de la base: {_modo(ruta_db)} (esperado 600)")
    lineas.append(f"- permisos de su carpeta: {_modo(ruta_db.parent)} (esperado 700)")
    c = purga.purgar_base(ruta_db, ahora, plazo_meses, simular=True)
    lineas.append(f"- retención simulada ({plazo_meses} meses): {c.borradas} cotizaciones vencidas")
    lineas.append(f"- hashes de IP vencidos sin vaciar: {c.ips_vaciadas}")
    lineas.append(f"- filas con fecha ilegible: {c.sin_fecha}")
    return lineas


def seccion_respaldo(archivo: Path, ahora: datetime) -> list[str]:
    lineas = ["## 5. Último respaldo"]
    try:
        datos = json.loads(archivo.read_text(encoding="utf-8"))
        momento = datetime.strptime(datos["respaldo_utc"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
    except (OSError, ValueError, KeyError, TypeError):
        return [*lineas, "- sin dato: el archivo falta o no se puede leer"]
    horas = (ahora - momento).total_seconds() / 3600
    estado = "al día" if horas <= 26 else "VENCIDO (más de 26 horas)"
    return [*lineas, f"- {momento.strftime('%Y-%m-%d %H:%M')} UTC, hace {horas:.1f} h: {estado}"]


def generar(
    raiz: Path,
    ahora: datetime,
    ruta_db: Path | None,
    plazo_meses: int,
    estado_respaldo: Path | None,
    con_auditoria: bool,
) -> str:
    partes = [
        ["# Informe de evidencia técnica", f"Generado: {ahora.strftime('%Y-%m-%d %H:%M')} UTC"],
        seccion_version(raiz),
        seccion_dependencias(raiz, con_auditoria),
        seccion_cabeceras(raiz),
    ]
    if ruta_db is not None:
        partes.append(seccion_base(ruta_db, plazo_meses, ahora))
    if estado_respaldo is not None:
        partes.append(seccion_respaldo(estado_respaldo, ahora))
    return "\n\n".join("\n".join(parte) for parte in partes) + "\n"


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Informe de evidencia técnica (solo lectura).")
    parser.add_argument("--db", type=Path, default=None, help="base SQLite a medir")
    parser.add_argument("--estado-respaldo", type=Path, default=None, help="ultimo-respaldo.json")
    parser.add_argument(
        "--plazo-meses",
        type=int,
        default=PLAZO_DATOS_MESES,
        help="plazo de retención a simular (default: el de la política, 12). No lee el .env",
    )
    parser.add_argument("--auditar", action="store_true", help="correr pip-audit (usa la red)")
    parser.add_argument("--salida", type=Path, default=None, help="archivo; sin él, a la pantalla")
    parser.add_argument("--ahora", type=datetime.fromisoformat, default=None, help="solo pruebas")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    ahora = args.ahora if args.ahora is not None else RelojSistema().ahora()
    if ahora.tzinfo is None:
        ahora = ahora.replace(tzinfo=UTC)
    if args.salida is not None and _dentro_del_repo(args.salida):
        print(
            "el informe no se guarda dentro del repo: usá una ruta fuera de git (p. ej. /tmp)",
            file=sys.stderr,
        )
        return 2
    texto = generar(RAIZ_REPO, ahora, args.db, args.plazo_meses, args.estado_respaldo, args.auditar)
    if args.salida is None:
        print(texto, end="")
    else:
        args.salida.write_text(texto, encoding="utf-8")
        print(f"informe escrito en {args.salida}")
    return 0


def _dentro_del_repo(ruta: Path) -> bool:
    """True si la ruta cae dentro del árbol del repo: no se guardan informes sin versionar."""
    raiz = RAIZ_REPO.resolve()
    destino = ruta.resolve()
    return destino == raiz or raiz in destino.parents


if __name__ == "__main__":
    raise SystemExit(main())
