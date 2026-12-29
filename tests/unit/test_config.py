# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/test_config.py
from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError
from src.infrastructure.settings.config import RAIZ_REPO, Ajustes, cargar_ajustes


def _ajustes(monkeypatch: pytest.MonkeyPatch, **entorno: str) -> Ajustes:
    for var in (
        "ENTORNO",
        "SECRETO_IP",
        "SERVIR_FRONTEND",
        "MAIL_HABILITADO",
        "MAIL_CONFIRMACION",
        "SMTP_HOST",
        "MAIL_REMITENTE",
        "MAIL_DESTINO",
        "RETENCION_COTIZACIONES_MESES",
    ):
        monkeypatch.delenv(var, raising=False)
    for clave, valor in entorno.items():
        monkeypatch.setenv(clave, valor)
    return Ajustes(_env_file=None)  # type: ignore[call-arg]


def test_raiz_del_repo_contiene_frontend(monkeypatch: pytest.MonkeyPatch) -> None:
    ajustes = _ajustes(monkeypatch, ENTORNO="dev")
    assert ajustes.ruta_frontend == RAIZ_REPO / "public"
    assert RAIZ_REPO.joinpath("src").is_dir()


def test_base_de_datos_queda_fuera_de_frontend(monkeypatch: pytest.MonkeyPatch) -> None:
    ajustes = _ajustes(monkeypatch, ENTORNO="dev")
    assert ajustes.ruta_base_datos.is_relative_to(RAIZ_REPO)
    assert not ajustes.ruta_base_datos.is_relative_to(RAIZ_REPO / "public")


def test_frontend_se_sirve_solo_en_dev_por_defecto(monkeypatch: pytest.MonkeyPatch) -> None:
    assert _ajustes(monkeypatch, ENTORNO="dev", SECRETO_IP="x").sirve_frontend is True
    assert _ajustes(monkeypatch, ENTORNO="prod", SECRETO_IP="x").sirve_frontend is False


def test_flag_explicito_gana_al_default(monkeypatch: pytest.MonkeyPatch) -> None:
    ajustes = _ajustes(monkeypatch, ENTORNO="prod", SECRETO_IP="x", SERVIR_FRONTEND="true")
    assert ajustes.sirve_frontend is True


def test_prod_exige_secreto_de_ip(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(ValueError, match="SECRETO_IP"):
        _ajustes(monkeypatch, ENTORNO="prod")


def test_dev_no_exige_secreto_de_ip(monkeypatch: pytest.MonkeyPatch) -> None:
    assert _ajustes(monkeypatch, ENTORNO="dev").secreto_ip.get_secret_value() == ""


def test_mail_habilitado_exige_smtp_completo(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(ValueError, match="SMTP_HOST"):
        _ajustes(monkeypatch, ENTORNO="dev", MAIL_HABILITADO="true")


@pytest.mark.parametrize(
    "destino", ["a@ejemplo.test,b@ejemplo.test", "Ventas <a@ejemplo.test>", "sin-arroba"]
)
def test_mail_habilitado_exige_un_solo_destino(
    monkeypatch: pytest.MonkeyPatch, destino: str
) -> None:
    correo = {
        "ENTORNO": "dev",
        "SMTP_HOST": "smtp.ejemplo.test",
        "MAIL_REMITENTE": "web@ejemplo.test",
    }
    with pytest.raises(ValueError, match="MAIL_DESTINO") as info:
        _ajustes(monkeypatch, MAIL_HABILITADO="true", MAIL_DESTINO=destino, **correo)
    assert destino not in str(info.value)
    _ajustes(monkeypatch, MAIL_HABILITADO="false", MAIL_DESTINO=destino, **correo)
    _ajustes(monkeypatch, MAIL_HABILITADO="true", MAIL_DESTINO="a@ejemplo.test", **correo)


def test_mail_deshabilitado_por_defecto(monkeypatch: pytest.MonkeyPatch) -> None:
    assert _ajustes(monkeypatch, ENTORNO="dev").mail_habilitado is False


def test_la_confirmacion_al_cliente_se_enciende_solo_a_proposito(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    publicado = {"ENTORNO": "prod", "SECRETO_IP": "x"}
    assert _ajustes(monkeypatch, **publicado).mail_confirmacion is False
    encendida = _ajustes(monkeypatch, MAIL_CONFIRMACION="true", **publicado)
    assert encendida.mail_confirmacion is True


def test_el_ejemplo_de_entorno_trae_la_confirmacion_apagada() -> None:
    lineas = RAIZ_REPO.joinpath(".env.example").read_text(encoding="utf-8").splitlines()
    assert [x for x in lineas if x.startswith("MAIL_CONFIRMACION=")] == ["MAIL_CONFIRMACION=false"]


def test_contrasena_smtp_no_aparece_en_repr(monkeypatch: pytest.MonkeyPatch) -> None:
    ajustes = _ajustes(monkeypatch, ENTORNO="dev", SMTP_CONTRASENA="secreto-de-prueba")
    assert "secreto-de-prueba" not in repr(ajustes)


def test_cargar_ajustes_lee_archivo_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ENTORNO", raising=False)
    archivo = tmp_path / ".env"
    archivo.write_text("ENTORNO=dev\nLIMITE_ENVIOS_HORA=7\n", encoding="utf-8")
    ajustes = cargar_ajustes(archivo)
    assert ajustes.entorno == "dev"
    assert ajustes.limite_envios_hora == 7


def test_servir_frontend_vacio_usa_el_default(monkeypatch: pytest.MonkeyPatch) -> None:
    ajustes = _ajustes(monkeypatch, ENTORNO="dev", SERVIR_FRONTEND="")
    assert ajustes.servir_frontend is None
    assert ajustes.sirve_frontend is True


def test_retencion_por_defecto_es_12_meses(monkeypatch: pytest.MonkeyPatch) -> None:
    assert _ajustes(monkeypatch, ENTORNO="dev").retencion_cotizaciones_meses == 12


@pytest.mark.parametrize("valor", ["0", "-3", "abc", "1.5"])
def test_retencion_debe_ser_entero_positivo(monkeypatch: pytest.MonkeyPatch, valor: str) -> None:
    with pytest.raises(ValidationError):
        _ajustes(monkeypatch, ENTORNO="dev", RETENCION_COTIZACIONES_MESES=valor)


def test_retencion_se_lee_del_entorno(monkeypatch: pytest.MonkeyPatch) -> None:
    ajustes = _ajustes(monkeypatch, ENTORNO="dev", RETENCION_COTIZACIONES_MESES="18")
    assert ajustes.retencion_cotizaciones_meses == 18


def test_archivo_de_entorno_inexistente_usa_solo_las_variables(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ENTORNO", "dev")
    ajustes = cargar_ajustes(tmp_path / "no-existe.env")
    assert ajustes.entorno == "dev"
    assert ajustes.limite_envios_hora == 5


def test_origen_cotizaciones_por_defecto_es_sin_marcar(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ajustes = _ajustes(monkeypatch, ENTORNO="dev")
    assert ajustes.origen_cotizaciones == "sin-marcar"


def test_origen_cotizaciones_desde_variable_de_entorno(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ajustes = _ajustes(monkeypatch, ENTORNO="dev", ORIGEN_COTIZACIONES="prueba")
    assert ajustes.origen_cotizaciones == "prueba"


def test_asistente_ngrams_opt_in_y_umbral(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ASISTENTE_NGRAMS_HABILITADO", raising=False)
    monkeypatch.delenv("ASISTENTE_NGRAMS_UMBRAL", raising=False)
    base = _ajustes(monkeypatch, ENTORNO="dev")
    assert base.asistente_ngrams_habilitado is False
    assert base.asistente_ngrams_umbral == pytest.approx(0.60)
    assert base.asistente_segmentacion_habilitada is False
    assert base.asistente_dcg_habilitado is False
    assert base.asistente_vista_previa_logo_habilitada is False
    activo = _ajustes(
        monkeypatch,
        ENTORNO="dev",
        ASISTENTE_NGRAMS_HABILITADO="true",
        ASISTENTE_NGRAMS_UMBRAL="0.75",
        ASISTENTE_SEGMENTACION_HABILITADA="true",
        ASISTENTE_DCG_HABILITADO="true",
        ASISTENTE_VISTA_PREVIA_LOGO_HABILITADA="true",
    )
    assert activo.asistente_ngrams_habilitado is True
    assert activo.asistente_ngrams_umbral == pytest.approx(0.75)
    assert activo.asistente_segmentacion_habilitada is True
    assert activo.asistente_dcg_habilitado is True
    assert activo.asistente_vista_previa_logo_habilitada is True
    with pytest.raises(ValidationError):
        _ajustes(monkeypatch, ENTORNO="dev", ASISTENTE_NGRAMS_UMBRAL="1.5")
