# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/deploy/test_escrituras_fuera_de_publico.py
"""Regresión: ninguna escritura por defecto del backend cae en la raíz pública que define deploy/.

La raíz pública es el DocumentRoot del vhost de ejemplo (…/current/public). El backend no debe
guardar nada ahí: la base, los exportes y los respaldos viven en datos/, fuera de la web.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from src.infrastructure.cli import exportar_cotizaciones, respaldar_base
from src.infrastructure.settings.config import RAIZ_REPO, Ajustes

VHOST = RAIZ_REPO / "deploy" / "vhost-staging.conf.ejemplo"
STAGING_ENV = RAIZ_REPO / "deploy" / "staging.env.ejemplo"
BACKEND_ENV = RAIZ_REPO / ".env.example"


def raiz_publica() -> Path:
    """Carpeta del repo que Apache sirve: el DocumentRoot del vhost (current/ = raíz del repo)."""
    texto = VHOST.read_text(encoding="utf-8")
    coincidencia = re.search(r"^\s*DocumentRoot\s+(\S+)", texto, re.MULTILINE)
    assert coincidencia, f"no hay DocumentRoot en {VHOST}"
    partes = Path(coincidencia.group(1)).parts
    assert "current" in partes, f"el DocumentRoot no pasa por current/: {coincidencia.group(1)}"
    return RAIZ_REPO.joinpath(*partes[partes.index("current") + 1 :])


def _ruta_env(archivo: Path, clave: str) -> Path:
    for linea in archivo.read_text(encoding="utf-8").splitlines():
        if linea.startswith(f"{clave}="):
            valor = linea.split("=", 1)[1].strip()
            ruta = Path(valor)
            return ruta if ruta.is_absolute() else RAIZ_REPO / ruta
    raise AssertionError(f"{clave} no aparece en {archivo}")


def test_la_raiz_publica_es_el_frontend_del_repo() -> None:
    assert raiz_publica() == RAIZ_REPO / "public"


def test_escritura_por_defecto_no_cae_en_la_raiz_publica(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("RUTA_BASE_DATOS", raising=False)
    monkeypatch.setenv("ENTORNO", "dev")
    escrituras = {
        "base SQLite por defecto": Ajustes(_env_file=None).ruta_base_datos,  # type: ignore[call-arg]
        "exportes por defecto": exportar_cotizaciones.DIRECTORIO_SALIDA_POR_DEFECTO,
        "respaldos por defecto": respaldar_base.DESTINO_POR_DEFECTO,
        "RUTA_BASE_DATOS de staging": _ruta_env(STAGING_ENV, "RUTA_BASE_DATOS"),
        "RUTA_BASE_DATOS de backend/.env.example": _ruta_env(BACKEND_ENV, "RUTA_BASE_DATOS"),
    }
    publica = raiz_publica().resolve()
    for nombre, ruta in escrituras.items():
        assert not ruta.resolve().is_relative_to(publica), (
            f"{nombre} ({ruta}) cae dentro de la raíz pública {publica}"
        )
