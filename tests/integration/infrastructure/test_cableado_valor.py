# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/infrastructure/test_cableado_valor.py
"""La raíz de composición de producción construye la cotización con la estimación del valor.

Si alguien quita el cableado, este test falla: el resto de los tests no lo detectan, porque
sin estimador el valor también queda null.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from src.application.cotizaciones.use_cases.estimar_valor import EstimarValorConversionUseCase
from src.application.cotizaciones.use_cases.registrar_cotizacion import RegistrarCotizacionUseCase
from src.infrastructure.fastapi import app as composicion
from src.infrastructure.fastapi.app import crear_app
from src.infrastructure.settings.config import Ajustes

from tests.unit.application.fakes import RelojFijo, RepositorioEnMemoria


def _ajustes(tmp_path: Path) -> Ajustes:
    base: dict[str, Any] = {
        "entorno": "dev",
        "ruta_base_datos": tmp_path / "datos" / "test.db",
        "ruta_frontend": tmp_path / "public",
        "secreto_ip": "secreto-de-prueba-de-sesenta-caracteres-aaaaaaaaaaaaaaaaaaaaaa",
        "mail_habilitado": False,
    }
    return Ajustes(_env_file=None, **base)  # type: ignore[call-arg]


def test_la_composicion_de_produccion_cablea_la_estimacion(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    capturados: dict[str, object] = {}

    def espia(*args: Any, **kwargs: Any) -> Any:
        capturados.update(kwargs)
        return RegistrarCotizacionUseCase(*args, **kwargs)

    monkeypatch.setattr(composicion, "RegistrarCotizacionUseCase", espia)

    crear_app(_ajustes(tmp_path), repositorio=RepositorioEnMemoria(), reloj=RelojFijo())

    assert isinstance(capturados.get("estimador"), EstimarValorConversionUseCase)
