# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/integration/api/test_asistente_audio.py
"""Pruebas de POST /api/asistente/conversaciones/{id}/audio y derivación a Chatwoot (#324)."""

from __future__ import annotations

import json
import urllib.request
from decimal import Decimal
from pathlib import Path

import pytest

from fastapi import FastAPI
from fastapi.testclient import TestClient
from src.adapters.asistente.gateways.audio_wav import guardar_wav
from src.adapters.asistente.gateways.chatwoot_http import ChatwootHttpGateway
from src.adapters.asistente.gateways.chatwoot_memoria import BuzonChatwootMemoriaGateway
from src.application.asistente.use_cases.conversar import Conversar
from src.domain.asistente.services.espectro import extraer_mfcc
from src.domain.asistente.services.hmm import ClasificadorHMM, entrenar_hmm_izquierda_derecha
from src.domain.asistente.services.sintesis import sintetizar_vocal
from src.infrastructure.fastapi.routers.asistente.api import crear_router_asistente

from tests.integration.api.test_asistente import _con_asistente
from tests.unit.application.fakes import RelojFijo
from tests.unit.asistente.test_conversar import CotizadorFijo, RepoEnMemoria
from tests.unit.catalogo.vigente import CATALOGO


def _wav_bytes(tmp_path: Path, vocal: str, f0: float = 120.0) -> bytes:
    ruta = tmp_path / f"{vocal}_{f0}.wav"
    guardar_wav(ruta, sintetizar_vocal(vocal, 0.08, f0_hz=f0))
    return ruta.read_bytes()


def _modelo_prueba() -> ClasificadorHMM:
    mfcc_bolsas = extraer_mfcc(sintetizar_vocal("a", 0.08, f0_hz=120.0))
    mfcc_persona = extraer_mfcc(sintetizar_vocal("i", 0.08, f0_hz=120.0))
    return ClasificadorHMM(
        {
            "2000 bolsas": entrenar_hmm_izquierda_derecha(
                "2000 bolsas", [mfcc_bolsas], n_estados=3
            ),
            "quiero hablar con una persona": entrenar_hmm_izquierda_derecha(
                "persona", [mfcc_persona], n_estados=3
            ),
        }
    )


def _app_audio(
    tmp_path: Path, *, umbral: float = 0.65, con_chatwoot: bool = False
) -> tuple[TestClient, BuzonChatwootMemoriaGateway]:
    app = FastAPI()
    buzon = BuzonChatwootMemoriaGateway()
    conversar = Conversar(
        RepoEnMemoria(), CotizadorFijo(Decimal("1000")), RelojFijo(), catalogo=CATALOGO
    )
    textos = {
        "bienvenida": "Hola",
        "preguntar_medida": "¿Qué medida?",
        "confirmar_audio": "Entendí «{dato}». ¿Confirmás?",
        "derivar_pedido_del_cliente": "Te derivo con un asesor.",
    }
    app.include_router(
        crear_router_asistente(
            conversar,
            lambda _r, _t: None,
            textos,
            chatwoot=buzon if con_chatwoot else None,
            audio_habilitado=True,
            modelo_audio=_modelo_prueba(),
            umbral_audio=umbral,
        )
    )
    return TestClient(app), buzon


def test_audio_apagado_por_defecto_da_404(tmp_path: Path) -> None:
    cliente = _con_asistente(tmp_path)
    cfg = cliente.get("/api/configuracion").json()
    assert cfg["audio_habilitado"] is False
    id_ = cliente.post("/api/asistente/conversaciones", json={}).json()["id"]
    resp = cliente.post(f"/api/asistente/conversaciones/{id_}/audio", content=b"")
    assert resp.status_code == 404


def test_audio_alta_confianza_avanza_y_deriva_en_modo_local(tmp_path: Path) -> None:
    cliente, buzon = _app_audio(tmp_path, umbral=0.65)
    id_ = cliente.post("/api/asistente/conversaciones", json={}).json()["id"]

    avanza = cliente.post(
        f"/api/asistente/conversaciones/{id_}/audio", content=_wav_bytes(tmp_path, "a")
    )
    assert avanza.status_code == 200
    assert avanza.json()["respuesta"]["clave"] == "preguntar_medida"
    assert buzon.audios == []

    deriva = cliente.post(
        f"/api/asistente/conversaciones/{id_}/audio", content=_wav_bytes(tmp_path, "i")
    )
    assert deriva.status_code == 200
    assert deriva.json()["estado"] == "derivada"
    # Sin Chatwoot no hay bandeja: el audio no sale del sitio.
    assert buzon.audios == []


def test_audio_en_modo_chatwoot_va_a_la_bandeja_sin_respuesta_del_bot(tmp_path: Path) -> None:
    """Modo Chatwoot: el audio se reenvía a la bandeja y el bot no responde ni clasifica."""
    cliente, buzon = _app_audio(tmp_path, con_chatwoot=True)
    id_ = cliente.post("/api/asistente/conversaciones", json={}).json()["id"]
    resp = cliente.post(
        f"/api/asistente/conversaciones/{id_}/audio", content=_wav_bytes(tmp_path, "a")
    )
    assert resp.status_code == 200
    assert resp.json()["estado"] == "chatwoot"
    assert resp.json()["respuesta"]["texto"] == ""
    assert resp.json()["respuesta"]["opciones"] == []
    assert len(buzon.audios) == 1 and buzon.audios[0][0] == id_


def test_si_el_audio_no_llega_a_la_bandeja_el_visitante_ve_un_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cliente, buzon = _app_audio(tmp_path, con_chatwoot=True)
    id_ = cliente.post("/api/asistente/conversaciones", json={}).json()["id"]
    monkeypatch.setattr(buzon, "enviar_audio", lambda *_a, **_k: False)
    resp = cliente.post(
        f"/api/asistente/conversaciones/{id_}/audio", content=_wav_bytes(tmp_path, "a")
    )
    assert (resp.status_code, resp.json()) == (502, {"ok": False})


def test_audio_baja_confianza_pide_confirmacion_sin_avanzar(tmp_path: Path) -> None:
    cliente, _ = _app_audio(tmp_path, umbral=1.01)
    id_ = cliente.post("/api/asistente/conversaciones", json={}).json()["id"]
    resp = cliente.post(
        f"/api/asistente/conversaciones/{id_}/audio", content=_wav_bytes(tmp_path, "a")
    )
    assert resp.status_code == 200
    cuerpo = resp.json()
    assert cuerpo["estado"] == "saludo"
    assert cuerpo["respuesta"]["clave"] == "confirmar_audio"
    assert cuerpo["respuesta"]["opciones"] == ["si", "no"]
    assert "confianza" not in json.dumps(cuerpo)


def test_audio_invalido_da_422(tmp_path: Path) -> None:
    cliente, _ = _app_audio(tmp_path)
    id_ = cliente.post("/api/asistente/conversaciones", json={}).json()["id"]
    assert (
        cliente.post(f"/api/asistente/conversaciones/{id_}/audio", content=b"no-wav").status_code
        == 422
    )


def test_adaptador_chatwoot_http_envia_audio_multipart() -> None:
    peticiones: list[tuple[str, bytes, str]] = []

    def fake_tx(req: urllib.request.Request, _t: float) -> tuple[int, bytes]:
        if req.full_url.endswith("/contacts"):
            return 200, b'{"source_id": "src-1"}'
        if req.full_url.endswith("/conversations"):
            return 200, b'{"id": 99}'
        cuerpo = req.data if isinstance(req.data, bytes) else b""
        peticiones.append((req.full_url, cuerpo, req.get_header("Content-type") or ""))
        return 200, b'{"id": 1}'

    adaptador = ChatwootHttpGateway("https://chat.ejemplo.test", "inbox-1", transporte=fake_tx)
    adaptador.iniciar_conversacion("s1")
    adaptador.enviar_audio("s1", b"RIFFfakewav", "clip.wav")
    assert len(peticiones) == 1
    assert "multipart/form-data" in peticiones[0][2]
    assert b"RIFFfakewav" in peticiones[0][1]


def test_preprocesar_senal_recorta_silencio_y_normaliza() -> None:
    from src.application.asistente.use_cases.clasificar_audio import _preprocesar_senal
    from src.domain.asistente.value_objects import SenalAudio

    silencio = (0.0,) * 256
    tono_bajo = tuple(0.05 if i % 2 == 0 else -0.05 for i in range(256))
    senal = SenalAudio(muestras=silencio + tono_bajo + silencio, frecuencia_muestreo=16000)
    procesada = _preprocesar_senal(senal)
    assert len(procesada.muestras) < len(senal.muestras)
    assert abs(max(abs(x) for x in procesada.muestras) - 1.0) < 1e-6
    solo_silencio = SenalAudio(muestras=silencio, frecuencia_muestreo=16000)
    assert len(_preprocesar_senal(solo_silencio).muestras) == len(silencio)
