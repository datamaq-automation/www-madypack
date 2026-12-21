# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/application/test_version_en_registro.py
"""La versión de precios viaja con el valor hasta el registro, y queda vacía sin precio."""

from decimal import Decimal

from tests.unit.application.fakes import PreciosFalsos, RepositorioEnMemoria
from tests.unit.application.test_valor_en_registro import COMBINACION, _caso, _entrada

VERSION = "costo-mas-margen;base=completo;yaml=0123456789abcdef;cargada=2026-11-29"


class PreciosConVersion(PreciosFalsos):
    version = VERSION


def test_el_registro_guarda_la_version_con_el_valor() -> None:
    repo = RepositorioEnMemoria()
    _caso(repo, PreciosConVersion({COMBINACION: Decimal("100")})).execute(_entrada())
    (guardado,) = repo.registros.values()
    assert guardado.version_precios == VERSION


def test_una_fuente_sin_version_deja_la_version_vacia() -> None:
    repo = RepositorioEnMemoria()
    _caso(repo, PreciosFalsos({COMBINACION: Decimal("100")})).execute(_entrada())
    (guardado,) = repo.registros.values()
    assert guardado.version_precios == ""


def test_sin_precio_no_hay_version() -> None:
    repo = RepositorioEnMemoria()
    _caso(repo, PreciosConVersion({})).execute(_entrada())
    (guardado,) = repo.registros.values()
    assert guardado.valor_estimado is None
    assert guardado.version_precios == ""
