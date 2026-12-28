# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/test_licencias.py
"""Gates de licencia: cabeceras SPDX, metadatos y compatibilidad con AGPL-3.0-or-later (#683)."""

from __future__ import annotations

import importlib.metadata as md
import json
import tomllib
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
SPDX_ESPERADO = "SPDX-License-Identifier: AGPL-3.0-or-later"

# Licencias compatibles con GNU AGPL-3.0-or-later (permisivas, copyleft débil o AGPL/GPLv3+).
# Cualquier licencia nueva fuera de esta lista (o GPL-2.0-only / propietaria) falla el gate.
LICENCIAS_COMPATIBLES: frozenset[str] = frozenset(
    {
        "AGPL-3.0-or-later",
        "Apache-2.0",
        "Apache-2.0 OR BSD-2-Clause",
        "BlueOak-1.0.0",
        "BSD-2-Clause",
        "BSD-3-Clause",
        "CC0-1.0",
        "GPL-3.0-or-later",
        "ISC",
        "LGPL-2.1-or-later",
        "LGPL-3.0-or-later",
        "MIT",
        "MIT-CMU",
        "MIT License",
        "MPL-2.0",
        "PSF-2.0",
        "Unlicense",
        "BSD-3-Clause, Apache-2.0, dependency licenses",
    }
)

# Paquetes cuyo wheel omite License/Classifier pero su archivo LICENSE fue verificado.
LICENCIAS_VERIFICADAS: dict[str, str] = {
    "resvg_py": "MIT",
}

MAPA_CLASSIFIERS: dict[str, str] = {
    "License :: OSI Approved :: Apache Software License": "Apache-2.0",
    "License :: OSI Approved :: BSD License": "BSD-3-Clause",
    "License :: OSI Approved :: ISC License (ISCL)": "ISC",
    "License :: OSI Approved :: MIT License": "MIT",
    "License :: OSI Approved :: Mozilla Public License 2.0 (MPL 2.0)": "MPL-2.0",
    "License :: OSI Approved :: Python Software Foundation License": "PSF-2.0",
}


def _licencia_distribucion(dist: md.Distribution) -> str:
    """Extrae la licencia normalizada desde los metadatos de un paquete Python."""
    expr = dist.metadata.get("License-Expression")
    if expr:
        return expr.strip()

    lic = dist.metadata.get("License")
    if lic and lic.strip() and lic.strip().upper() != "UNKNOWN":
        primera = lic.strip().splitlines()[0].strip()
        if primera in LICENCIAS_COMPATIBLES:
            return primera

    for classifier in dist.metadata.get_all("Classifier") or []:
        if classifier in MAPA_CLASSIFIERS:
            return MAPA_CLASSIFIERS[classifier]

    nombre_normalizado = (dist.metadata.get("Name") or "").strip().lower().replace("-", "_")
    if nombre_normalizado in LICENCIAS_VERIFICADAS:
        return LICENCIAS_VERIFICADAS[nombre_normalizado]

    return (lic or "UNKNOWN").strip().splitlines()[0].strip()


def test_archivo_license_y_metadatos_pyproject() -> None:
    """Verifica que exista LICENSE (AGPL) y pyproject.toml declare AGPL-3.0-or-later."""
    license_path = RAIZ / "LICENSE"
    assert license_path.is_file(), "Falta el archivo LICENSE en la raíz del repositorio"
    texto_license = license_path.read_text(encoding="utf-8")
    assert "GNU AFFERO GENERAL PUBLIC LICENSE" in texto_license

    pyproject = RAIZ / "pyproject.toml"
    datos = tomllib.loads(pyproject.read_text(encoding="utf-8"))
    assert datos["project"]["license"] == "AGPL-3.0-or-later"

    ofl = RAIZ / "static" / "fonts" / "inter-OFL-1.1.txt"
    assert ofl.is_file(), "Falta licencias/inter-OFL-1.1.txt junto a la fuente Inter (#684)"


def test_archivos_de_codigo_tienen_cabecera_spdx() -> None:
    """Verifica que todo el código propio (src, tests, scripts, deploy y public) tenga SPDX."""
    directorios = [
        RAIZ / "src",
        RAIZ / "tests",
        RAIZ / "scripts",
        RAIZ / "deploy",
        RAIZ / "static" / "js",
        RAIZ / "static" / "css",
    ]
    extensiones = {".py", ".sh", ".ps1", ".js", ".css"}

    candidatos: list[Path] = [
        RAIZ / "run.sh",
        RAIZ / "run.ps1",
        RAIZ / "pyproject.toml",
    ]
    for directorio in directorios:
        for ruta in directorio.rglob("*"):
            if "node_modules" in ruta.parts:
                continue
            if ruta.is_file() and ruta.suffix in extensiones:
                candidatos.append(ruta)

    faltantes = [
        str(ruta.relative_to(RAIZ))
        for ruta in sorted(set(candidatos))
        if not (ruta.name == "__init__.py" and ruta.stat().st_size == 0)
        and SPDX_ESPERADO not in ruta.read_text(encoding="utf-8")
    ]
    assert not faltantes, f"Archivos sin cabecera '{SPDX_ESPERADO}':\n" + "\n".join(faltantes)


def test_dependencias_python_compatibles_con_agpl() -> None:
    """Falla si algún paquete Python instalado tiene licencia incompatible o desconocida."""
    incompatibles: list[str] = []
    for dist in sorted(md.distributions(), key=lambda d: d.metadata["Name"].lower()):
        nombre = dist.metadata["Name"]
        licencia = _licencia_distribucion(dist)
        if licencia not in LICENCIAS_COMPATIBLES:
            incompatibles.append(f"{nombre}=={dist.version}: {licencia}")

    assert not incompatibles, (
        "Dependencias Python con licencia no verificada/incompatible con AGPL-3.0-or-later:\n"
        + "\n".join(incompatibles)
    )


def test_dependencias_npm_compatibles_con_agpl() -> None:
    """Falla si alguna dependencia npm en package-lock.json tiene licencia incompatible."""
    lock_path = RAIZ / "scripts" / "node" / "package-lock.json"
    datos = json.loads(lock_path.read_text(encoding="utf-8"))
    incompatibles: list[str] = []
    for ruta_pkg, info in datos.get("packages", {}).items():
        if not ruta_pkg:
            continue
        lic = info.get("license")
        if not isinstance(lic, str) or lic not in LICENCIAS_COMPATIBLES:
            incompatibles.append(f"{ruta_pkg}: {lic!r}")

    assert not incompatibles, (
        "Dependencias npm con licencia no verificada/incompatible con AGPL-3.0-or-later:\n"
        + "\n".join(incompatibles)
    )
