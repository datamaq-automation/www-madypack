# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/deploy/test_estado_respaldo_programado.py
"""El estado del último respaldo (ExecStartPost de madypack-respaldo) tiene que ser coherente.
No se prueba systemd: se prueba que la unidad de respaldo llama al módulo con el mismo intérprete y
entorno, con la misma carpeta y grupo que el export, y que el LEEME lo documenta."""

from __future__ import annotations

from pathlib import Path

import src.infrastructure.cli.estado_respaldo as estado

RAIZ_REPO = Path(__file__).resolve().parents[2]
DEPLOY = RAIZ_REPO / "deploy"
RESPALDO = DEPLOY / "madypack-respaldo.service"
EXPORT = DEPLOY / "madypack-export-cotizaciones.service"
LEEME = DEPLOY / "LEEME.md"
CONTRATO = RAIZ_REPO / "docs" / "referencia" / "estado-respaldo.md"


def _claves(archivo: Path) -> dict[str, list[str]]:
    valores: dict[str, list[str]] = {}
    for linea in archivo.read_text(encoding="utf-8").splitlines():
        linea = linea.strip()
        if not linea or linea.startswith(("#", "[")):
            continue
        clave, _, valor = linea.partition("=")
        valores.setdefault(clave, []).append(valor)
    return valores


def test_el_estado_se_escribe_despues_del_respaldo_con_el_mismo_interprete() -> None:
    respaldo = _claves(RESPALDO)
    (inicio,) = respaldo["ExecStart"]
    (estado_post,) = respaldo["ExecStartPost"]
    # El mismo intérprete del venv de producción que el respaldo.
    assert inicio.split(" -m ")[0] == estado_post.split(" -m ")[0]
    assert estado_post == (
        "/opt/apache/madypack/venv/bin/python -m src.infrastructure.cli.estado_respaldo"
    )
    assert respaldo["EnvironmentFile"] == ["/etc/madypack/produccion.env"]


def test_el_modulo_que_llama_la_unidad_existe_y_tiene_main() -> None:
    assert callable(estado.main)
    assert estado.NOMBRE_ARCHIVO == "ultimo-respaldo.json"


def test_respaldo_y_export_escriben_en_la_misma_carpeta_y_con_el_mismo_grupo() -> None:
    respaldo = _claves(RESPALDO)
    export = _claves(EXPORT)
    assert respaldo["SupplementaryGroups"] == ["madypack-exportes"]
    assert export["SupplementaryGroups"] == ["madypack-exportes"]
    assert respaldo["Environment"] == export["Environment"]
    assert "EXPORT_COTIZACIONES_RUTA=/var/lib/madypack-exportes" in respaldo["Environment"]
    assert "EXPORT_COTIZACIONES_GRUPO=madypack-exportes" in respaldo["Environment"]


def test_el_respaldo_sigue_con_la_cuenta_madypack_y_sin_root() -> None:
    respaldo = _claves(RESPALDO)
    assert respaldo["User"] == ["madypack"]
    assert respaldo["Group"] == ["madypack"]


def test_el_contrato_y_el_leeme_nombran_el_archivo_y_el_orden_de_instalacion() -> None:
    contrato = CONTRATO.read_text(encoding="utf-8")
    assert "ultimo-respaldo.json" in contrato
    texto = "\n".join(p.read_text(encoding="utf-8") for p in sorted(DEPLOY.glob("*.md")))
    for fragmento in (
        "ultimo-respaldo.json",
        "ExecStartPost",
        "madypack-respaldo.service",
        "madypack-exportes",
    ):
        assert fragmento in texto, f"el LEEME no menciona {fragmento}"
