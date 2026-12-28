# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/domain/test_avisos.py
"""Qué es una falla y cuándo se avisa. Los datos son ficticios."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from src.domain.avisos import services as s
from src.domain.avisos.value_objects import Chequeo, Marca, Tipo

AHORA = datetime(2026, 12, 28, 12, 0, tzinfo=UTC)
COPIAS = Chequeo("Respaldo de prueba", Tipo.COPIAS, "/x")
SITIO = Chequeo("sitio.test", Tipo.SITIO, "https://sitio.test")


def _hace(**tiempo: float) -> str:
    return (AHORA - timedelta(**tiempo)).isoformat()


def _ssh(**cambios: Any) -> dict[str, Any]:
    return {"generado": _hace(minutes=30), "estado": "ok", "alertas": [], **cambios}


def _cert(**dominio: Any) -> dict[str, Any]:
    return {"ultimo_chequeo": _hace(hours=5), "dominios": {"a.test": dominio}}


@pytest.mark.parametrize(
    "revisar", [s.revisar_respaldo, s.revisar_respaldo_r2, s.revisar_ssh, s.revisar_certificados]
)
def test_un_estado_que_falta_o_no_se_entiende_es_una_falla(revisar: Any) -> None:
    assert revisar(None, AHORA) == s.SIN_DATO
    assert revisar({}, AHORA) == s.FORMATO


def test_el_respaldo_falla_a_las_26_horas_y_con_fecha_futura() -> None:
    assert s.revisar_respaldo({"respaldo_utc": "2026-12-27T10:00:00Z"}, AHORA) is None
    assert "26 h" in str(s.revisar_respaldo({"respaldo_utc": "2026-12-27T09:59:00Z"}, AHORA))
    assert s.revisar_respaldo({"respaldo_utc": _hace(hours=-1)}, AHORA) == s.FORMATO
    assert s.revisar_respaldo({"respaldo_utc": "2026-12-28T10:00:00"}, AHORA) == s.FORMATO
    assert "ninguna copia" in str(s.revisar_copia(None, AHORA))


@pytest.mark.parametrize(
    ("estado", "horas", "esperado"),
    [
        ("ok", 7, None),
        ("ok", 27, "dejó de actualizarse"),
        ("falla", 7, "falló"),
        ("sin_archivos", 7, "no había copias"),
        ("otro", 7, "no se entiende"),
    ],
)
def test_la_copia_en_r2_solo_esta_bien_si_dice_ok_y_es_reciente(
    estado: str, horas: int, esperado: str | None
) -> None:
    detalle = s.revisar_respaldo_r2({"fin": _hace(hours=horas), "estado": estado}, AHORA)
    assert detalle is None if esperado is None else esperado in str(detalle)


def test_ssh_avisa_solo_si_el_chequeo_dice_alerta_y_no_copia_datos() -> None:
    ingreso = {"ip": "192.0.2.7", "usuario": "persona-ficticia"}
    assert s.revisar_ssh(_ssh(ingresos_ventana=[ingreso]), AHORA) is None
    assert s.revisar_ssh(_ssh(estado="aviso", avisos=[ingreso]), AHORA) is None
    detalle = s.revisar_ssh(_ssh(estado="alerta", alertas=[ingreso]), AHORA)
    assert detalle == "el chequeo marca alertas (1)"
    for contradictorio in ("ok", "aviso"):
        assert s.revisar_ssh(_ssh(estado=contradictorio, alertas=[ingreso]), AHORA) == detalle
    assert s.revisar_ssh(_ssh(generado=_hace(hours=3)), AHORA) == s.VIEJO
    assert s.revisar_ssh(_ssh(estado="raro"), AHORA) == s.FORMATO


@pytest.mark.parametrize(
    ("dominio", "esperado"),
    [
        ({"dias": 14}, None),
        ({"dias": 13}, "a.test: vence en menos de 14 días"),
        ({"dias": 6}, "a.test: vence en menos de 7 días"),
        ({"dias": -1}, "a.test: vencido"),
        ({"dias": 29, "renovacion": "manual"}, "a.test: vence en menos de 30 días"),
        ({"dias": None}, "a.test: sin dato"),
        ({"dias": True}, "a.test: sin dato"),
    ],
)
def test_certificados_por_vencer(dominio: dict[str, Any], esperado: str | None) -> None:
    assert s.revisar_certificados(_cert(**dominio), AHORA) == esperado


def test_un_dominio_esperado_que_no_figura_es_una_falla() -> None:
    assert s.revisar_certificados(_cert(dias=90), AHORA, ("a.test",)) is None
    assert s.revisar_certificados(_cert(dias=90), AHORA, ("a.test", "b.test")) == "b.test: sin dato"


def test_certificados_sin_dominios_o_con_chequeo_viejo() -> None:
    assert s.revisar_certificados({**_cert(), "dominios": {}}, AHORA) == s.FORMATO
    viejo = {**_cert(dias=90), "ultimo_chequeo": _hace(hours=37)}
    assert s.revisar_certificados(viejo, AHORA) == s.VIEJO


def test_avisa_una_vez_recuerda_a_las_24_horas_y_avisa_al_normalizarse() -> None:
    texto, marca = s.decidir(COPIAS, "falla", None, AHORA)
    assert texto is not None and "falla" in texto and "Qué hacer: " in texto
    assert s.decidir(COPIAS, "falla", marca, AHORA + timedelta(hours=23))[0] is None
    recuerdo, _ = s.decidir(COPIAS, "falla", marca, AHORA + timedelta(hours=24))
    assert recuerdo is not None and "sigue igual" in recuerdo
    otro, _ = s.decidir(COPIAS, "otra", marca, AHORA + timedelta(minutes=15))
    assert otro is not None and "otra" in otro
    assert s.decidir(COPIAS, None, marca, AHORA) == (
        "✅ Respaldo de prueba: ya no marca fallas.",
        None,
    )
    assert s.decidir(COPIAS, None, None, AHORA) == (None, None)


def test_una_alerta_distinta_se_avisa_aunque_la_cantidad_sea_la_misma() -> None:
    ssh = Chequeo("ssh", Tipo.SSH, "/x")
    una, otra = (
        s.clave_de_alertas(_ssh(alertas=[{"ip": ip}])) for ip in ("192.0.2.1", "192.0.2.2")
    )
    assert "192.0.2" not in una and una != otra
    _, marca = s.decidir(ssh, "alertas (1)", None, AHORA, una)
    assert s.decidir(ssh, "alertas (1)", marca, AHORA, una)[0] is None
    assert s.decidir(ssh, "alertas (1)", marca, AHORA, otra)[0] is not None
    assert s.clave_de_alertas(_ssh(alertas=["a", "b"])) == s.clave_de_alertas(
        _ssh(alertas=["b", "a"])
    )
    assert [s.clave_de_alertas(d) for d in (None, {}, _ssh())] == ["", "", ""]


def test_una_marca_con_fecha_futura_no_calla() -> None:
    futura = Marca(1, "falla", AHORA + timedelta(days=30))
    texto, marca = s.decidir(COPIAS, "falla", futura, AHORA)
    assert texto is not None and marca is not None and marca.enviado == AHORA


def test_un_sitio_se_avisa_a_la_segunda_falla_seguida() -> None:
    texto, marca = s.decidir(SITIO, "no responde", None, AHORA)
    assert (texto, marca) == (None, Marca(1))
    assert s.decidir(SITIO, None, marca, AHORA) == (None, None)
    assert s.decidir(SITIO, "no responde", marca, AHORA)[0] is not None


@pytest.mark.parametrize("tipo", list(Tipo))
def test_cada_tipo_dice_que_hacer(tipo: Tipo) -> None:
    assert "Qué hacer: " in s.linea_de_falla(Chequeo("x", tipo, ""), "detalle")
