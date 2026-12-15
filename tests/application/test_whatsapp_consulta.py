# SPDX-License-Identifier: AGPL-3.0-or-later
"""ES_WHATSAPP=false (#477): la consulta de «Escribinos» recibe el WhatsApp por correo.

Apagado por defecto: solo se envía si la política lo habilita (ES_WHATSAPP=false y
MAIL_WHATSAPP_CONSULTAS).
El mensaje del cliente no se repite en el correo.
"""

from __future__ import annotations

from application.cotizaciones.mappers.mensajes import url_whatsapp
from application.cotizaciones.use_cases.registrar_cotizacion import Entrada
from domain.cotizaciones.modo_cta import ModoCta
from tests.application.test_registrar import _caso, _politica

CONSULTA = {
    "nombre": "Ana Ficticia",
    "email": "ana@ejemplo.test",
    "celular": "",
    "empresa": "",
    "mensaje": "Necesito 3000 bolsas kraft de 24x32",
}


def _consulta() -> Entrada:
    return Entrada(datos=CONSULTA, ip="203.0.113.7", tiempo_relleno_ms=5000, canal_entrada="correo")


def test_con_el_modo_filtro_la_consulta_recibe_el_whatsapp() -> None:
    caso, repo, correo, _ = _caso(_politica(entrega_whatsapp_por_correo=True))
    assert caso.ejecutar(_consulta()).ok
    assert correo is not None and len(correo.enviados) == 2
    para_madypack, para_cliente = correo.enviados
    assert para_madypack.destinatario == "destino@ejemplo.test"
    assert para_cliente.destinatario == "ana@ejemplo.test"
    assert (
        url_whatsapp() in para_cliente.texto
        and url_whatsapp().replace("&", "&amp;") in para_cliente.html
    )
    assert "Necesito 3000" not in para_cliente.texto and "Necesito 3000" not in para_cliente.html
    assert next(iter(repo.registros.values())).estado_confirmacion == "enviada"


def test_sin_habilitarlo_la_consulta_no_recibe_nada() -> None:
    """Por defecto (ES_WHATSAPP=true o interruptor apagado): como antes, solo llega a Madypack."""
    caso, repo, correo, _ = _caso(_politica(mail_confirmacion=True))
    assert caso.ejecutar(_consulta()).ok
    assert correo is not None and len(correo.enviados) == 1
    assert next(iter(repo.registros.values())).estado_confirmacion == "no_aplica"


def test_con_el_modo_filtro_el_formulario_de_cotizacion_sigue_con_su_confirmacion() -> None:
    from tests.application.test_registrar import _entrada

    caso, _, correo, _ = _caso(_politica(entrega_whatsapp_por_correo=True))
    assert caso.ejecutar(_entrada()).ok
    assert correo is not None and len(correo.enviados) == 2
    assert "solicitud de cotización" in correo.enviados[1].asunto


def test_una_consulta_invalida_no_recibe_el_whatsapp() -> None:
    """El filtro: sin nombre, correo válido y mensaje no se acepta ni se entrega el número."""
    caso, repo, correo, _ = _caso(_politica(entrega_whatsapp_por_correo=True))
    entrada = Entrada(
        datos={**CONSULTA, "email": "no-es-correo", "mensaje": ""},
        ip="203.0.113.7",
        tiempo_relleno_ms=5000,
        canal_entrada="correo",
    )
    resultado = caso.ejecutar(entrada)
    assert not resultado.ok and resultado.codigo == 422
    assert repo.registros == {} and correo is not None and correo.enviados == []


def test_el_reenvio_respeta_el_interruptor_y_el_canal() -> None:
    from application.cotizaciones.use_cases.reenviar_pendientes import ReenviarPendientes

    caso, repo, correo, reloj = _caso(_politica(entrega_whatsapp_por_correo=True))
    assert correo is not None
    correo.fallar_en = {"confirmacion"}  # el correo al cliente falla y queda para reenviar
    assert caso.ejecutar(_consulta()).ok
    registro = next(iter(repo.registros.values()))
    assert registro.estado_confirmacion == "fallida"

    def reenviar(entrega: bool) -> tuple[int, int]:
        destino = type(correo)()
        paso = ReenviarPendientes(
            repo,
            destino,
            reloj,
            "destino@ejemplo.test",
            "respuestas@ejemplo.test",
            True,
            10,
            0,
            lambda _s: None,
            entrega_whatsapp=entrega,
        ).ejecutar(confirmar=True)
        return paso.enviados, len(destino.enviados)

    assert reenviar(False) == (0, 0)  # interruptor apagado: no se reenvía
    assert reenviar(True) == (1, 1)


def test_en_filtro_una_consulta_sin_la_necesidad_se_rechaza_y_con_ella_se_guarda() -> None:
    caso, repo, _, _ = _caso(_politica(modo_cta=ModoCta.ASISTIDO, entrega_whatsapp_por_correo=True))
    sin = caso.ejecutar(_consulta())
    assert not sin.ok and sin.codigo == 422
    assert set(sin.errores) == {"tipo_bolsa", "cantidad_aprox"} and repo.registros == {}
    datos = {**CONSULTA, "tipo_bolsa": "Kraft con manija", "cantidad_aprox": "3000"}
    con = caso.ejecutar(
        Entrada(datos=datos, ip="203.0.113.7", tiempo_relleno_ms=5000, canal_entrada="correo")
    )
    assert con.ok
    guardado = next(iter(repo.registros.values())).cotizacion.comentarios
    assert guardado.startswith("Tipo de bolsa: Kraft con manija\nCantidad aproximada: 3000")
