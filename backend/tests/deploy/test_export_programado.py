"""El export diario de cotizaciones (deploy/madypack-export-cotizaciones.*) tiene que ser coherente.
No se prueba systemd, que no está en CI: se prueba que lo que dicen los archivos coincide con el
código y con la unidad de respaldo, que ya corre en el mismo servidor con la misma cuenta."""

from __future__ import annotations

from pathlib import Path

RAIZ_REPO = Path(__file__).resolve().parents[3]
DEPLOY = RAIZ_REPO / "deploy"
SERVICIO = DEPLOY / "madypack-export-cotizaciones.service"
TEMPORIZADOR = DEPLOY / "madypack-export-cotizaciones.timer"
RESPALDO = DEPLOY / "madypack-respaldo.service"
MODULO = (
    RAIZ_REPO / "backend" / "src" / "cotizaciones" / "infrastructure" / "exportar_cotizaciones.py"
)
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
        "-m cotizaciones.infrastructure.exportar_cotizaciones --ayer"
    ]
    # Mismo entorno que el respaldo: misma base, mismo intérprete y mismo directorio de trabajo.
    respaldo = _claves(RESPALDO)
    assert servicio["EnvironmentFile"] == respaldo["EnvironmentFile"]
    assert servicio["WorkingDirectory"] == respaldo["WorkingDirectory"]
    assert servicio["Environment"] == respaldo["Environment"] + [
        "EXPORT_COTIZACIONES_RUTA=/var/lib/madypack-exportes"
    ]


def test_la_carpeta_de_salida_la_crea_systemd_con_el_nombre_que_usa_el_programa() -> None:
    servicio = _claves(SERVICIO)
    (carpeta,) = servicio["StateDirectory"]
    assert servicio["Environment"][-1] == f"EXPORT_COTIZACIONES_RUTA=/var/lib/{carpeta}"
    # Fuera de los releases: el instalador borra releases viejos.
    assert not servicio["Environment"][-1].startswith("EXPORT_COTIZACIONES_RUTA=/opt/")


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
    texto = LEEME.read_text(encoding="utf-8")
    for fragmento in (
        "/var/lib/madypack-exportes",
        "EXPORT_COTIZACIONES_GRUPO",
        "madypack-export-cotizaciones.timer",
        "--ayer",
    ):
        assert fragmento in texto, f"el LEEME no menciona {fragmento}"
