# SPDX-License-Identifier: AGPL-3.0-or-later
# src/application/cotizaciones/mappers/mensajes.py
"""Texto de los mails. Son funciones puras: reciben la cotización y devuelven el mensaje."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any
from urllib.parse import quote, urlencode
from zoneinfo import ZoneInfo

from src.domain.cotizaciones.entities import (
    Atribucion,
    Mensaje,
    Registro,
    correo_al_cliente,
    es_consulta,
)
from src.domain.cotizaciones.services import canal_de
from src.domain.cotizaciones.value_objects import FUENTES_DIRECTAS, Cotizacion, es_email

# Cómo se nombra cada canal de `canal_de` en el correo interno.
ETIQUETAS_ORIGEN = {
    "google_ads": "Google Ads",
    "meta": "Meta",
    "organico": "Google o Bing (orgánico)",
    "directo": "Directo",
    "ia": "Asistente de IA",
    "otro": "Otro",
}

# Título, cómo llegó y asunto del mail interno de una consulta sin pedido, por canal de entrada.
TEXTOS_CONSULTA = {
    "correo": (
        "Nueva consulta (Escribinos)",
        "Enviada desde la web",
        "Consulta web (Escribinos)",
    ),
    "anuncio": (
        "Nueva consulta de un anuncio",
        "Recibida del formulario de un anuncio de Google",
        "Consulta de anuncio",
    ),
}
_CONSULTA_OTRA = ("Nueva consulta", "Recibida", "Consulta")

RenderizadorPlantilla = Callable[[str, Mapping[str, Any]], str]

ZONA_LOCAL = ZoneInfo("America/Argentina/Buenos_Aires")
DIRECCION = "Ruta Panamericana km 36.7, Garín, Buenos Aires"
CONTACTO = "atencionalcliente@madypack.com.ar · WhatsApp +54 9 11 2579-4649"

# Fuente única del mensaje predefinido de WhatsApp: lo usan el botón del sitio (vía
# GET /api/whatsapp) y el enlace del mail de confirmación.
WHATSAPP_NUMERO = "541125794649"
WHATSAPP_MENSAJE = (
    "¡Hola! Estoy en su web y quiero hacerles una consulta específica y rápida sobre las bolsas "
    "de papel. ¿Me ayudan?"
)


def _responder_a(cot: Cotizacion) -> str:
    """El aviso a ventas sale siempre: si la dirección no sirve, va sin «Responder a»."""
    return cot.email if es_email(cot.email) else ""


def url_whatsapp() -> str:
    """Enlace a WhatsApp con el mensaje predefinido. quote (no quote_plus) para que el espacio
    quede como %20, igual que los enlaces ya publicados."""
    consulta = urlencode(
        {
            "phone": WHATSAPP_NUMERO,
            "text": WHATSAPP_MENSAJE,
            "type": "phone_number",
            "app_absent": "0",
            "utm_source": "web",
        },
        quote_via=quote,
    )
    return f"https://api.whatsapp.com/send/?{consulta}"


def _numero(valor: int) -> str:
    return f"{valor:,}".replace(",", ".")


def _cantidad(valor: int) -> str:
    return _numero(valor) + " unidades"


def _tipos(cot: Cotizacion) -> str:
    cuantos = len(cot.bolsas)
    return "1 tipo de bolsa" if cuantos == 1 else f"{cuantos} tipos de bolsa"


def _fila(etiqueta: str, valor: str | int | bool) -> tuple[str, str]:
    if isinstance(valor, bool):
        return etiqueta, "Sí" if valor else "No"
    if isinstance(valor, int):
        return etiqueta, _cantidad(valor)
    return etiqueta, valor if valor else "—"


def _datos_contacto(cot: Cotizacion) -> list[tuple[str, str]]:
    return [
        _fila("Nombre y apellido", cot.nombre),
        _fila("Empresa", cot.empresa),
        _fila("Email", cot.email),
        _fila("Celular", cot.celular),
    ]


def _numero_de(registro: Registro) -> str:
    """El número de la consulta, para cruzar el correo interno con los demás avisos."""
    return "" if registro.id is None else f" N.º {registro.id}"


def _fila_numero(registro: Registro) -> list[tuple[str, str]]:
    return [] if registro.id is None else [_fila("Número", str(registro.id))]


def _fila_respondida(enlace: str) -> list[tuple[str, str]]:
    return [_fila("Marcar como respondida", enlace)] if enlace else []


def _filas_origen(atribucion: Atribucion) -> list[tuple[str, str]]:
    """Por dónde llegó la persona, solo para el correo interno. Nunca muestra el gclid.

    Sin ningún dato (un envío sin JavaScript, por ejemplo) la fuente se guarda como «directo»; el
    formulario manda siempre la página de entrada, así que si tampoco está, el origen no se sabe."""
    a = atribucion
    if a.fuente in FUENTES_DIRECTAS and not (a.medio or a.campana or a.pagina_entrada or a.gclid):
        return [_fila("Origen", "sin dato")]
    filas = [_fila("Origen", ETIQUETAS_ORIGEN[canal_de(a.fuente, a.medio, a.gclid)])]
    return [*filas, _fila("Campaña", a.campana)] if a.campana else filas


def _bolsas_para_plantilla(cot: Cotizacion) -> list[dict[str, str]]:
    return [
        {
            "indice": str(i),
            "papel": linea.papel or "—",
            "manija": linea.manija or "—",
            "medida": linea.medida or "—",
            "logo": linea.logo or "—",
            "cantidad": _numero(linea.cantidad),
        }
        for i, linea in enumerate(cot.bolsas, start=1)
    ]


def _pedido_texto(cot: Cotizacion) -> str:
    """Una línea por tipo de bolsa y el total. Lo que no se eligió figura como "sin especificar"."""
    lineas = []
    for i, linea in enumerate(cot.bolsas, start=1):
        partes = [
            valor or f"{nombre} sin especificar"
            for nombre, valor in (
                ("papel", linea.papel),
                ("manija", linea.manija),
                ("medida", linea.medida),
                ("logo", linea.logo),
            )
        ]
        lineas.append(f"{i}) " + " · ".join(partes) + f" · {_numero(linea.cantidad)} u.\n")
    return "".join(lineas) + f"Total: {_cantidad(cot.total)}\n"


def mensaje_madypack(
    registro: Registro,
    destino: str,
    *,
    renderizar: RenderizadorPlantilla | None = None,
    enlace_respondida: str = "",
) -> Mensaje:
    """Mail interno con todo el detalle, comentarios incluidos."""
    if es_consulta(registro.canal_entrada, len(registro.cotizacion.bolsas)):
        return _mensaje_consulta(
            registro, destino, renderizar=renderizar, enlace_respondida=enlace_respondida
        )
    cot = registro.cotizacion
    fecha = registro.creada_en.astimezone(ZONA_LOCAL).strftime("%d/%m/%Y %H:%M")
    filas = [
        *_fila_numero(registro),
        *_datos_contacto(cot),
        _fila("Comentarios", cot.comentarios),
        _fila("Acepta promociones", cot.acepta_promociones),
        *_filas_origen(registro.atribucion),
        *_fila_respondida(enlace_respondida),
    ]
    html = (
        renderizar(
            "correos/internal-quote.html.j2",
            {
                "fecha": fecha,
                "tipos": _tipos(cot),
                "total_texto": _cantidad(cot.total),
                "bolsas": _bolsas_para_plantilla(cot),
                "total_numero": _numero(cot.total),
                "filas": filas,
            },
        )
        if renderizar is not None
        else ""
    )
    texto = f"Nueva solicitud de cotización ({fecha})\n\nPEDIDO\n{_pedido_texto(cot)}\n" + "".join(
        f"{etiqueta}: {valor}\n" for etiqueta, valor in filas
    )
    pedido = f"{_numero(cot.total)} u. · {_tipos(cot)}"
    asunto = f"Cotización web{_numero_de(registro)} · {cot.nombre} · {pedido}"
    return Mensaje(
        destinatario=destino,
        asunto=asunto,
        texto=texto,
        html=html,
        responder_a=_responder_a(cot),
    )


def _mensaje_consulta(
    registro: Registro,
    destino: str,
    *,
    renderizar: RenderizadorPlantilla | None = None,
    enlace_respondida: str = "",
) -> Mensaje:
    """Mail interno de una consulta sin pedido («Escribinos», SPEC 20, o un anuncio): datos de
    contacto y el mensaje."""
    cot = registro.cotizacion
    titulo, enviada, asunto = TEXTOS_CONSULTA.get(registro.canal_entrada, _CONSULTA_OTRA)
    if _responder_a(cot):
        respuesta = "Respondé este mail para contestarle al cliente."
    else:
        respuesta = "No dejó un e-mail válido: este correo no se puede responder."
        respuesta += " Usá el celular." if cot.celular else " Tampoco dejó un celular."
    fecha = registro.creada_en.astimezone(ZONA_LOCAL).strftime("%d/%m/%Y %H:%M")
    filas = [
        *_fila_numero(registro),
        *_datos_contacto(cot),
        _fila("Mensaje", cot.comentarios),
        _fila("Acepta promociones", cot.acepta_promociones),
        *(_filas_origen(registro.atribucion) if registro.canal_entrada == "anuncio" else ()),
        *_fila_respondida(enlace_respondida),
    ]
    html = (
        renderizar(
            "correos/internal-inquiry.html.j2",
            {
                "titulo": titulo,
                "enviada": enviada,
                "fecha": fecha,
                "filas": filas,
                "respuesta": respuesta,
            },
        )
        if renderizar is not None
        else ""
    )
    texto = f"{titulo} ({fecha})\n\n" + "".join(
        f"{etiqueta}: {valor}\n" for etiqueta, valor in filas
    )
    return Mensaje(
        destinatario=destino,
        asunto=f"{asunto}{_numero_de(registro)} · {cot.nombre or 'sin nombre'}",
        texto=texto,
        html=html,
        responder_a=_responder_a(cot),
    )


def mensaje_confirmacion(
    registro: Registro,
    respuestas: str,
    *,
    renderizar: RenderizadorPlantilla | None = None,
) -> Mensaje:
    """Confirmación para el cliente. NO incluye comentarios: evita usar el formulario para
    mandar texto libre a terceros."""
    cot = registro.cotizacion
    nombre = cot.nombre.split(" ")[0][:40]
    filas_contacto = [
        *_datos_contacto(cot),
        _fila("Acepta promociones", cot.acepta_promociones),
    ]
    html = (
        renderizar(
            "correos/customer-confirmation.html.j2",
            {
                "nombre": nombre,
                "bolsas": _bolsas_para_plantilla(cot),
                "total_numero": _numero(cot.total),
                "filas": filas_contacto,
                "whatsapp_url": url_whatsapp(),
                "direccion": DIRECCION,
                "contacto": CONTACTO,
            },
        )
        if renderizar is not None
        else ""
    )
    texto = (
        f"¡Gracias por contactarte, {nombre}!\n\n"
        "Recibimos tu solicitud de cotización. Un asesor de MadyPack va a analizar tu pedido y "
        "se va a poner en contacto con vos por e-mail muy pronto.\n"
        "Si querés corregir o sumar algo, respondé este mail.\n\n"
        f"TU PEDIDO\n{_pedido_texto(cot)}"
        + "\nTUS DATOS DE CONTACTO\n"
        + "".join(f"{e}: {v}\n" for e, v in filas_contacto)
        + f"\n¿Es urgente? Escribinos por WhatsApp: {url_whatsapp()}\n"
        + f"\nMadyPack · Cooperativa de trabajo\n{DIRECCION}\n{CONTACTO}\n"
    )
    return Mensaje(
        destinatario=cot.email,
        asunto="Recibimos tu solicitud de cotización · MadyPack",
        texto=texto,
        html=html,
        responder_a=respuestas,
    )


def mensaje_whatsapp_consulta(
    registro: Registro,
    respuestas: str,
    *,
    renderizar: RenderizadorPlantilla | None = None,
) -> Mensaje:
    """Correo al cliente que escribió por «Escribinos» y pasó el filtro (#474, #477): le da el
    enlace de WhatsApp. NO repite su mensaje ni sus datos: evita usar el formulario para mandar
    texto libre a terceros. Texto público: se enciende recién con el OK del dueño."""
    cot = registro.cotizacion
    nombre = cot.nombre.split(" ")[0][:40]
    html = (
        renderizar(
            "correos/whatsapp-inquiry.html.j2",
            {
                "nombre": nombre,
                "whatsapp_url": url_whatsapp(),
                "direccion": DIRECCION,
                "contacto": CONTACTO,
            },
        )
        if renderizar is not None
        else ""
    )
    texto = (
        f"¡Gracias por escribirnos, {nombre}!\n\n"
        "Recibimos tu consulta. Para hablar con un asesor al instante, escribinos por WhatsApp:\n"
        f"{url_whatsapp()}\n\n"
        f"MadyPack · Cooperativa de trabajo\n{DIRECCION}\n{CONTACTO}\n"
    )
    return Mensaje(
        destinatario=cot.email,
        asunto="Recibimos tu consulta · MadyPack",
        texto=texto,
        html=html,
        responder_a=respuestas,
    )


def mensaje_al_cliente(
    registro: Registro,
    respuestas: str,
    *,
    renderizar: RenderizadorPlantilla | None = None,
) -> Mensaje:
    """El correo que corresponde al canal de entrada: «correo» (Escribinos) recibe el del WhatsApp;
    el formulario, la confirmación de cotización."""
    if correo_al_cliente(registro.canal_entrada) == "whatsapp":
        return mensaje_whatsapp_consulta(registro, respuestas, renderizar=renderizar)
    return mensaje_confirmacion(registro, respuestas, renderizar=renderizar)
