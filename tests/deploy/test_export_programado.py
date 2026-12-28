# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/deploy/test_export_programado.py
"""El export diario de cotizaciones (deploy/madypack-export-cotizaciones.*) tiene que ser coherente.
No se prueba systemd, que no está en CI: se prueba que lo que dicen los archivos coincide con el
código y con la unidad de respaldo, que ya corre en el mismo servidor con la misma cuenta."""

from __future__ import annotations

from pathlib import Path

RAIZ_REPO = Path(__file__).resolve().parents[2]
DEPLOY = RAIZ_REPO / "deploy"
SERVICIO = DEPLOY / "madypack-export-cotizaciones.service"
TEMPORIZADOR = DEPLOY / "madypack-export-cotizaciones.timer"
RESPALDO = DEPLOY / "madypack-respaldo.service"
MODULO = RAIZ_REPO / "src" / "infrastructure" / "cli" / "exportar_cotizaciones.py"
LEEME = DEPLOY / "LEEME.md"


def _claves(archivo: Path) -> dict[str, list[str]]:
    valores: dict[str, list[str]] = {}
    for linea in archivo.read_text(encoding="utf-8").splitlines():
        linea = linea.strip()
        if not linea or linea.startswith(("#", "[")):
            continue
        clave, _, valor = linea.partition("=")
        valores.setdefault(clave, []).append(valor)
    return valores


def test_la_unidad_corre_el_export_con_la_cuenta_madypack_y_el_dia_anterior() -> None:
    servicio = _claves(SERVICIO)
    assert servicio["Type"] == ["oneshot"]
    assert servicio["User"] == ["madypack"]
    assert servicio["Group"] == ["madypack"]
    assert servicio["ExecStart"] == [
        "/opt/apache/madypack/venv/bin/python "
        "-m src.infrastructure.cli.exportar_cotizaciones --ayer"
    ]
    # Mismo entorno que el respaldo: misma base, mismo intérprete y mismo directorio de trabajo.
    respaldo = _claves(RESPALDO)
    assert servicio["EnvironmentFile"] == respaldo["EnvironmentFile"]
    assert servicio["WorkingDirectory"] == respaldo["WorkingDirectory"]
    # Mismo entorno de carpeta y grupo que el respaldo: ambos escriben en la misma carpeta.
    assert servicio["Environment"] == respaldo["Environment"]


def test_el_grupo_del_archivo_entra_como_suplementario_y_no_como_primario() -> None:
    servicio = _claves(SERVICIO)
    # El proceso sigue siendo madypack. El grupo que lee el hub entra como suplementario:
    # así el programa puede asignarlo al archivo con chown, sin root ni membresía permanente.
    assert servicio["Group"] == ["madypack"]
    assert servicio["SupplementaryGroups"] == ["madypack-exportes"]
    assert (
        f"EXPORT_COTIZACIONES_GRUPO={servicio['SupplementaryGroups'][0]}" in servicio["Environment"]
    )


def test_la_carpeta_de_salida_la_crea_devops_y_no_systemd() -> None:
    servicio = _claves(SERVICIO)
    # Sin StateDirectory: systemd pondría el grupo madypack y el lector no podría entrar.
    assert "StateDirectory" not in servicio
    ruta = [v for v in servicio["Environment"] if v.startswith("EXPORT_COTIZACIONES_RUTA=")]
    assert ruta == ["EXPORT_COTIZACIONES_RUTA=/var/lib/madypack-exportes"]
    # Fuera de los releases: el instalador borra releases viejos.
    assert not ruta[0].startswith("EXPORT_COTIZACIONES_RUTA=/opt/")


def test_el_modulo_acepta_la_opcion_ayer_que_usa_la_unidad() -> None:
    assert "--ayer" in MODULO.read_text(encoding="utf-8")


def test_el_temporizador_corre_a_las_0600_con_zona_y_persistente() -> None:
    timer = _claves(TEMPORIZADOR)
    assert timer["OnCalendar"] == ["*-*-* 06:00:00 America/Argentina/Buenos_Aires"]
    # Persistent: si el servidor estuvo apagado a las 06:00, corre al arrancar. Seguro porque --ayer
    # calcula el día al momento de correr.
    assert timer["Persistent"] == ["true"]
    assert timer["Unit"] == ["madypack-export-cotizaciones.service"]


def test_el_leeme_documenta_la_carpeta_de_salida_y_el_grupo_opcional() -> None:
    texto = "\n".join(p.read_text(encoding="utf-8") for p in sorted(DEPLOY.glob("*.md")))
    for fragmento in (
        "/var/lib/madypack-exportes",
        "EXPORT_COTIZACIONES_GRUPO",
        "SupplementaryGroups",
        "madypack-exportes",
        "mady-hub",
        "groupadd madypack-exportes",
        "madypack-export-cotizaciones.timer",
        "--ayer",
    ):
        assert fragmento in texto, f"el LEEME no menciona {fragmento}"
