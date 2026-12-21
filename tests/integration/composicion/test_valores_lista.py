# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/composicion/test_valores_lista.py
"""Lista v2 con valores vigentes (#289): repositorio, YAML y línea de comandos. Ficticios."""

import json
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import pytest
import yaml
from src.application.precios.use_cases.valores_de_lista import (
    CLAVE_IMPRESION,
    CLAVE_MANIJAS,
    CLAVE_MARGEN,
    CLAVE_MARGEN_PISO,
    CLAVE_MARGEN_TECHO,
    bases_del_catalogo,
    clave_base,
    leer_valores_de_lista,
)
from src.infrastructure.cli.lista_intercambio import main
from src.infrastructure.composicion.valores_lista import a_costos_y_margen, armar_fuente
from src.infrastructure.mysql.repositories.repositorio_valores_memoria import (
    RepositorioDeValoresEnMemoria,
)

from tests.unit.catalogo.vigente import CATALOGO

DESDE = date(2026, 12, 1)
MARCA = datetime(2026, 12, 1, 9, 0, 0)
MARGEN = {CLAVE_MARGEN: "0.2", CLAVE_MARGEN_PISO: "0.1", CLAVE_MARGEN_TECHO: "0.3"}


def _yaml(tmp_path: Path, valores: dict[str, str]) -> Path:
    ruta = tmp_path / "parametros.yaml"
    ruta.write_text(yaml.safe_dump({"valores_lista": valores}), encoding="utf-8")
    ruta.chmod(0o600)
    return ruta


def test_el_repositorio_manda_y_el_yaml_completa(tmp_path: Path) -> None:
    repositorio = RepositorioDeValoresEnMemoria()
    repositorio.registrar(CLAVE_MANIJAS, "3", DESDE, "prueba", MARCA)
    ruta = _yaml(tmp_path, {CLAVE_MANIJAS: "99", CLAVE_IMPRESION: "5"})
    valores = leer_valores_de_lista(armar_fuente(repositorio, ruta), DESDE, CATALOGO)
    assert valores.manijas == Decimal("3")
    assert valores.impresion == Decimal("5")


def test_un_valor_que_todavia_no_rige_queda_pendiente() -> None:
    repositorio = RepositorioDeValoresEnMemoria()
    repositorio.registrar(CLAVE_MANIJAS, "3", date(2027, 1, 1), "prueba", MARCA)
    assert leer_valores_de_lista(armar_fuente(repositorio, None), DESDE, CATALOGO).manijas is None


def test_el_margen_fuera_de_rango_es_error() -> None:
    repositorio = RepositorioDeValoresEnMemoria()
    for clave, contenido in {**MARGEN, CLAVE_MARGEN: "0.5"}.items():
        repositorio.registrar(clave, contenido, DESDE, "prueba", MARCA)
    with pytest.raises(ValueError, match="margen"):
        a_costos_y_margen(leer_valores_de_lista(armar_fuente(repositorio, None), DESDE, CATALOGO))


def _main(tmp_path: Path, *extra: str) -> tuple[int, dict]:  # type: ignore[type-arg]
    salida = tmp_path / "lista.json"
    codigo = main(
        [
            "--version-capacidad", "capacidad-ejemplo", "--iva", "21",
            "--nombre", "Lista de prueba",
            "--vigencia-desde", DESDE.isoformat(), "--fecha", DESDE.isoformat(),
            "--lista-id", "9101", "--salida", str(salida), *extra,
        ]
    )  # fmt: skip
    return codigo, json.loads(salida.read_text(encoding="utf-8")) if codigo == 0 else {}


def test_sin_valores_la_lista_sale_toda_pendiente(tmp_path: Path) -> None:
    codigo, documento = _main(tmp_path)
    assert codigo == 0
    assert not any(item.get("precio") for item in documento.get("items", []))


def test_con_el_yaml_completo_la_lista_tiene_precios(tmp_path: Path) -> None:
    valores = {clave_base(*t): "10" for t in bases_del_catalogo(CATALOGO)}
    valores |= {CLAVE_MANIJAS: "3", CLAVE_IMPRESION: "5", **MARGEN}
    codigo, _ = _main(tmp_path, "--valores-yaml", str(_yaml(tmp_path, valores)))
    assert codigo == 0
    texto = (tmp_path / "lista.json").read_text(encoding="utf-8")
    assert "12.00" in texto  # costo base 10 con 20 % de margen, sin manija ni logo
    politica = json.loads(texto)["politica"]["version_politica"]
    assert politica.startswith(f"valores;vigencia={DESDE.isoformat()};huella=")


def test_sin_valores_la_politica_queda_pendiente(tmp_path: Path) -> None:
    _, documento = _main(tmp_path)
    assert documento["politica"]["version_politica"] == "pendiente"


def test_un_valor_invalido_corta_sin_mostrar_el_valor(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    codigo, _ = _main(tmp_path, "--valores-yaml", str(_yaml(tmp_path, {CLAVE_MANIJAS: "secreto"})))
    assert codigo == 1
    error = capsys.readouterr().err
    assert CLAVE_MANIJAS in error and "secreto" not in error


def test_valores_mysql_sin_configuracion_corta_con_codigo_2(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for variable in ("MADY_MYSQL_OPCIONES", "MADY_MYSQL_HOST", "MADY_MYSQL_CLAVE"):
        monkeypatch.delenv(variable, raising=False)
    codigo, _ = _main(tmp_path, "--valores-mysql")
    assert codigo == 2
