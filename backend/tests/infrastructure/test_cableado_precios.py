"""La composición elige la fuente de precios según la configuración (SPEC 09)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from cotizaciones.adapters.precios import correspondencia
from cotizaciones.adapters.precios.precios_xubio import PreciosXubio
from cotizaciones.adapters.precios.sin_precios import SinPrecios
from cotizaciones.infrastructure.app import construir_fuente_precios
from cotizaciones.infrastructure.config import Ajustes


def _ajustes(**extra: Any) -> Ajustes:
    base: dict[str, Any] = {"entorno": "dev"}
    return Ajustes(_env_file=None, **{**base, **extra})  # type: ignore[call-arg]


def test_sin_configuracion_la_fuente_es_sin_precios() -> None:
    assert isinstance(construir_fuente_precios(_ajustes()), SinPrecios)


def test_con_url_y_token_la_fuente_es_precios_xubio() -> None:
    fuente = construir_fuente_precios(
        _ajustes(xubio_api_url="http://127.0.0.1:8201", xubio_api_token="t" * 32)
    )
    assert isinstance(fuente, PreciosXubio)


@pytest.mark.parametrize(
    "extra", [{"xubio_api_url": "http://127.0.0.1:8201"}, {"xubio_api_token": "t" * 32}]
)
def test_url_y_token_van_juntas(extra: dict[str, str]) -> None:
    with pytest.raises(ValueError, match="XUBIO_API_URL y XUBIO_API_TOKEN"):
        _ajustes(**extra)


def test_correspondencia_rota_cae_a_sin_precios_sin_impedir_el_arranque(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rota = tmp_path / "c.json"
    rota.write_text(json.dumps({"productos": []}), encoding="utf-8")
    monkeypatch.setattr(correspondencia, "RUTA_POR_DEFECTO", rota)
    monkeypatch.setattr(
        "cotizaciones.infrastructure.app.cargar_correspondencia",
        lambda: correspondencia.cargar_correspondencia(rota),
    )
    fuente = construir_fuente_precios(
        _ajustes(xubio_api_url="http://127.0.0.1:8201", xubio_api_token="t" * 32)
    )
    assert isinstance(fuente, SinPrecios)


def test_el_token_no_aparece_en_la_representacion_de_los_ajustes() -> None:
    ajustes = _ajustes(
        xubio_api_url="https://xubio.example", xubio_api_token="token-secreto-" + "a" * 20
    )
    assert "token-secreto" not in repr(ajustes)


@pytest.mark.parametrize(
    "url",
    [
        "https://xubio.example",
        "https://xubio.example:8443/api",
        "http://127.0.0.1:8201",
        "http://[::1]:8201",
        "",
    ],
)
def test_url_de_xubio_valida_se_acepta(url: str) -> None:
    token = "t" * 32 if url else ""
    assert _ajustes(xubio_api_url=url, xubio_api_token=token).xubio_api_url == url


@pytest.mark.parametrize(
    "url",
    [
        "http://xubio.example",
        "http://localhost:8201",
        "ftp://127.0.0.1",
        "xubio.example",
        "https://",
        "https://usuario:clave-secreta@xubio.example",
        "http://127.0.0.1:puerto",
    ],
)
def test_url_de_xubio_insegura_falla_al_arrancar_sin_mostrar_valores(url: str) -> None:
    token = "token-secreto-" + "a" * 20
    with pytest.raises(ValueError, match="XUBIO_API_URL debe ser https") as error:
        _ajustes(xubio_api_url=url, xubio_api_token=token)
    # El enlace de ayuda de pydantic contiene "https://": no cuenta como valor repetido.
    texto = str(error.value).replace("https://errors.pydantic.dev", "")
    assert token not in texto
    assert "clave-secreta" not in texto
    assert url not in texto
