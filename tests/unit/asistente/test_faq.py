# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/asistente/test_faq.py
"""Preguntas frecuentes por TF-IDF (SPEC 20, PR 11). Preguntas sintéticas de prueba."""

from __future__ import annotations

from dataclasses import fields
from pathlib import Path

import pytest
import yaml
from src.adapters.asistente.gateways.faq_yaml import CONTENIDO, cargar_faq
from src.application.asistente.use_cases.conversar import Conversar
from src.domain.asistente.services.dialogo import IndiceFaq, normalizar
from src.domain.asistente.value_objects import REQUERIDOS, PreguntaFrecuente, Slots

from tests.unit.application.fakes import RelojFijo
from tests.unit.asistente.test_conversar import CotizadorFijo, RepoEnMemoria
from tests.unit.catalogo.vigente import CATALOGO

INDICE = IndiceFaq(
    [
        PreguntaFrecuente("envios", ("hacen envios al interior", "mandan a domicilio")),
        PreguntaFrecuente("plazo", ("cuanto tardan en entregar", "en cuantos dias entregan")),
        PreguntaFrecuente("reciclado", ("el papel es reciclado", "son bolsas reciclables")),
    ]
)


@pytest.mark.parametrize(
    ("texto", "id_"),
    [
        ("Hacen envíos a Córdoba?", "envios"),
        ("en cuántos días me las entregan", "plazo"),
        ("las bolsas son recicladas?", "reciclado"),
        ("hola", None),
        ("tienen bolsas de plástico?", None),
        ("", None),
    ],
)
def test_busca_la_pregunta_mas_parecida_sobre_el_umbral(texto: str, id_: str | None) -> None:
    coincidencia = INDICE.buscar(normalizar(texto))
    assert (coincidencia.id if coincidencia else None) == id_


def test_un_umbral_alto_no_acepta_coincidencias_parciales() -> None:
    estricto = IndiceFaq([PreguntaFrecuente("envios", ("hacen envios al interior",))], umbral=0.99)
    assert estricto.buscar(normalizar("hacen envios?")) is None


def test_indice_vacio_nunca_responde() -> None:
    assert IndiceFaq([]).buscar(normalizar("hacen envios?")) is None


@pytest.mark.parametrize("umbral", [0, 1.5])
def test_umbral_invalido(umbral: float) -> None:
    with pytest.raises(ValueError):
        IndiceFaq([], umbral)


def test_ids_repetidos_fallan() -> None:
    with pytest.raises(ValueError):
        IndiceFaq([PreguntaFrecuente("a", ("x",)), PreguntaFrecuente("a", ("y",))])


def test_el_yaml_del_repo_carga_preguntas_frecuentes() -> None:
    datos = yaml.safe_load((CONTENIDO / "faq.yaml").read_text(encoding="utf-8"))
    assert len(datos["preguntas"]) >= 4
    coincidencia = cargar_faq().buscar(normalizar("hacen envios?"))
    assert coincidencia is not None and coincidencia.id == "envios"


def test_cargar_un_yaml_con_preguntas(tmp_path: Path) -> None:
    ruta = tmp_path / "faq.yaml"
    ruta.write_text(
        "umbral: 0.4\npreguntas:\n  - id: envios\n    formas: [hacen envios al interior]\n",
        encoding="utf-8",
    )
    coincidencia = cargar_faq(ruta).buscar(normalizar("hacen envios?"))
    assert coincidencia is not None and coincidencia.id == "envios"


def test_la_conversacion_responde_la_pregunta_frecuente_sin_cambiar_el_estado() -> None:
    repo = RepoEnMemoria()
    caso = Conversar(repo, CotizadorFijo(None), RelojFijo(), faq=INDICE, catalogo=CATALOGO)
    id_ = caso.iniciar().id
    caso.mensaje(id_, "2000 bolsas")
    turno = caso.mensaje(id_, "hacen envios al interior?")
    assert turno is not None and turno.respuesta.clave == "faq_envios"
    assert repo.conversaciones[id_].slots.cantidad == 2000
    assert repo.conversaciones[id_].fallos == 0


def test_los_datos_del_pedido_ganan_sobre_la_pregunta_frecuente() -> None:
    caso = Conversar(
        RepoEnMemoria(), CotizadorFijo(None), RelojFijo(), faq=INDICE, catalogo=CATALOGO
    )
    turno = caso.mensaje(caso.iniciar().id, "2000 bolsas, hacen envios?")
    assert turno is not None and turno.respuesta.clave == "preguntar_medida"


def test_textos_yaml_tiene_todas_las_claves_y_textos_completos() -> None:
    textos = yaml.safe_load((CONTENIDO / "texts.yaml").read_text(encoding="utf-8"))
    faq = yaml.safe_load((CONTENIDO / "faq.yaml").read_text(encoding="utf-8"))
    campos = [f.name for f in fields(Slots) if f.name != "conflictos"]
    esperadas = {
        "bienvenida", "saludo", "confirmar", "confirmar_audio", "que_cambiar", "calculando_precio",
        "precio",
        "cierre", "pregunta_frecuente", "limite_mensajes",
        "califica", "no_califica_minimo", "no_califica_medida", "sin_asesor", "sin_entender",
        "califica_limite", "aclarar_varias_medidas",
        "ya_tenes_enlace", "formulario", "medidas_disponibles",
        "califica_faq_logo", "califica_faq_plazos",
        "aviso_chat",
        *(f"preguntar_{c}" for c in REQUERIDOS),
        *(f"aclarar_{c}" for c in campos),
        *(f"derivar_{m}" for m in (
            "pedido_del_cliente", "fuera_de_catalogo", "bajo_el_minimo", "sin_precio",
            "no_entiende",
        )),
        *(f"estado_{e}" for e in ("precio", "contacto", "cierre", "derivada")),
        *(f"faq_{p['id']}" for p in faq["preguntas"]),
    }  # fmt: skip
    assert set(textos) == esperadas
    assert all(isinstance(v, str) and v.strip() != "" for v in textos.values())
    assert "{dato}" in textos["confirmar"]
    assert "{dato}" in textos["precio"]


def test_faq_yaml_resuelve_retiro_y_formas_de_pago() -> None:
    indice = cargar_faq()
    retiro = indice.buscar(normalizar("donde retiro mi pedido"))
    assert retiro is not None and retiro.id == "ubicacion"
    for consulta in ("puedo pagar con tarjeta o transferencia", "se puede pagar en cuotas"):
        pago = indice.buscar(normalizar(consulta))
        assert pago is not None and pago.id == "pagos"
