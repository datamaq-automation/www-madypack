# SPDX-License-Identifier: AGPL-3.0-or-later
"""Texto de los mails. Son funciones puras: reciben la cotización y devuelven el mensaje."""

from __future__ import annotations

from html import escape
from urllib.parse import quote, urlencode
from zoneinfo import ZoneInfo

from application.cotizaciones.modelos import Mensaje, Registro
from domain.cotizaciones.value_objects import Cotizacion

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


def _tabla(filas: list[tuple[str, str]]) -> str:
    cuerpo = "".join(
        f'<tr><th style="text-align:left;padding:8px;border:1px solid #d6dde8;background:#eef1f6;">'
        f"{escape(etiqueta)}</th>"
        f'<td style="padding:8px;border:1px solid #d6dde8;">{escape(valor)}</td></tr>'
        for etiqueta, valor in filas
    )
    return f'<table style="width:100%;border-collapse:collapse;font-size:14px;">{cuerpo}</table>'


def _datos_contacto(cot: Cotizacion) -> list[tuple[str, str]]:
    return [
        _fila("Nombre y apellido", cot.nombre),
        _fila("Empresa", cot.empresa),
        _fila("Email", cot.email),
        _fila("Celular", cot.celular),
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


def _pedido_html(cot: Cotizacion) -> str:
    """Tabla del pedido: una fila por tipo de bolsa y el total al pie."""
    borde = "padding:8px;border:1px solid #d6dde8;"
    encabezado = "".join(
        f'<th style="text-align:left;background:#eef1f6;{borde}">{titulo}</th>'
        for titulo in ("#", "Papel", "Manija", "Medida", "Logo", "Cantidad")
    )
    filas = ""
    for i, linea in enumerate(cot.bolsas, start=1):
        celdas = "".join(
            f'<td style="{borde}">{escape(valor) if valor else "—"}</td>'
            for valor in (linea.papel, linea.manija, linea.medida, linea.logo)
        )
        filas += (
            f'<tr><td style="{borde}">{i}</td>{celdas}'
            f'<td style="text-align:right;white-space:nowrap;{borde}">'
            f"{_numero(linea.cantidad)}</td></tr>"
        )
    pie = (
        f'<tr><td colspan="5" style="text-align:right;font-weight:bold;{borde}">Total</td>'
        f'<td style="text-align:right;font-weight:bold;white-space:nowrap;{borde}">'
        f"{_numero(cot.total)}</td></tr>"
    )
    return (
        '<table style="width:100%;border-collapse:collapse;font-size:14px;margin:0 0 16px;">'
        f"<tr>{encabezado}</tr>{filas}{pie}</table>"
    )


def mensaje_madypack(registro: Registro, destino: str) -> Mensaje:
    """Mail interno con todo el detalle, comentarios incluidos."""
    if registro.canal_entrada == "correo":
        return _mensaje_consulta(registro, destino)
    cot = registro.cotizacion
    fecha = registro.creada_en.astimezone(ZONA_LOCAL).strftime("%d/%m/%Y %H:%M")
    filas = [
        *_datos_contacto(cot),
        _fila("Comentarios", cot.comentarios),
        _fila("Acepta promociones", cot.acepta_promociones),
    ]
    html = (
        '<!DOCTYPE html><html lang="es"><body style="font-family:Arial,sans-serif;color:#0f172a;">'
        '<h2 style="color:#1e3a7b;font-size:20px;">Nueva solicitud de cotización</h2>'
        f'<p style="font-size:13px;color:#4b5563;">Enviada desde la web el {fecha} h · '
        f"{_tipos(cot)} · {_cantidad(cot.total)} en total</p>"
        f"{_pedido_html(cot)}"
        f"{_tabla(filas)}"
        '<p style="font-size:13px;color:#4b5563;">'
        "Respondé este mail para contestarle al cliente.</p>"
        "</body></html>"
    )
    texto = f"Nueva solicitud de cotización ({fecha})\n\nPEDIDO\n{_pedido_texto(cot)}\n" + "".join(
        f"{etiqueta}: {valor}\n" for etiqueta, valor in filas
    )
    asunto = f"Cotización web · {cot.nombre} · {_numero(cot.total)} u. · {_tipos(cot)}"
    return Mensaje(
        destinatario=destino,
        asunto=asunto,
        texto=texto,
        html=html,
        responder_a=cot.email,
    )


def _mensaje_consulta(registro: Registro, destino: str) -> Mensaje:
    """Mail interno de «Escribinos» (SPEC 20): datos de contacto y el mensaje, sin pedido."""
    cot = registro.cotizacion
    fecha = registro.creada_en.astimezone(ZONA_LOCAL).strftime("%d/%m/%Y %H:%M")
    filas = [
        *_datos_contacto(cot),
        _fila("Mensaje", cot.comentarios),
        _fila("Acepta promociones", cot.acepta_promociones),
    ]
    html = (
        '<!DOCTYPE html><html lang="es"><body style="font-family:Arial,sans-serif;color:#0f172a;">'
        '<h2 style="color:#1e3a7b;font-size:20px;">Nueva consulta (Escribinos)</h2>'
        f'<p style="font-size:13px;color:#4b5563;">Enviada desde la web el {fecha} h</p>'
        f"{_tabla(filas)}"
        '<p style="font-size:13px;color:#4b5563;">'
        "Respondé este mail para contestarle al cliente.</p>"
        "</body></html>"
    )
    texto = f"Nueva consulta (Escribinos) ({fecha})\n\n" + "".join(
        f"{etiqueta}: {valor}\n" for etiqueta, valor in filas
    )
    return Mensaje(
        destinatario=destino,
        asunto=f"Consulta web (Escribinos) · {cot.nombre}",
        texto=texto,
        html=html,
        responder_a=cot.email,
    )


def mensaje_confirmacion(registro: Registro, respuestas: str) -> Mensaje:
    """Confirmación para el cliente. NO incluye comentarios: evita usar el formulario para
    mandar texto libre a terceros."""
    cot = registro.cotizacion
    nombre = cot.nombre.split(" ")[0][:40]
    filas_contacto = [
        *_datos_contacto(cot),
        _fila("Acepta promociones", cot.acepta_promociones),
    ]
    pie = (
        f"MadyPack · Cooperativa de trabajo<br>{DIRECCION}<br>{CONTACTO}<br><br>"
        "Recibiste este mail porque completaste el formulario de cotización en nuestra web. "
        "Si no fuiste vos, podés ignorarlo. "
        "Para pedir acceso, corrección o eliminación de tus datos, o darte de baja de las "
        "novedades, respondé este mail."
    )
    html = (
        '<!DOCTYPE html><html lang="es"><body style="font-family:Arial,sans-serif;color:#0f172a;">'
        '<p style="font-size:22px;font-weight:bold;color:#1e3a7b;">MADYPACK</p>'
        '<h1 style="font-size:22px;color:#1e3a7b;">'
        f"¡Gracias por contactarte, {escape(nombre)}!</h1>"
        '<p style="font-size:15px;color:#4b5563;">Recibimos tu solicitud de cotización. Un asesor '
        "de MadyPack va a analizar tu pedido y se va a poner en contacto con vos por e-mail muy "
        "pronto.</p>"
        '<p style="font-size:15px;color:#4b5563;">'
        "Si querés corregir o sumar algo, respondé este mail.</p>"
        "<h3>Tu pedido</h3>"
        f"{_pedido_html(cot)}"
        "<h3>Tus datos de contacto</h3>"
        f"{_tabla(filas_contacto)}"
        '<p style="font-size:15px;color:#4b5563;">¿Es urgente? Escribinos por WhatsApp:</p>'
        f'<p style="margin:0 0 24px;"><a href="{escape(url_whatsapp())}"'
        ' style="display:inline-block;'
        "padding:12px 24px;background:#0b6bcb;color:#ffffff;text-decoration:none;font-weight:bold;"
        'font-size:14px;border-radius:8px;">Consultar por WhatsApp</a></p>'
        f'<p style="font-size:12px;color:#4b5563;">{pie}</p>'
        "</body></html>"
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


def mensaje_whatsapp_consulta(registro: Registro, respuestas: str) -> Mensaje:
    """Correo al cliente que escribió por «Escribinos» y pasó el filtro (#474, #477): le da el
    enlace de WhatsApp. NO repite su mensaje ni sus datos: evita usar el formulario para mandar
    texto libre a terceros. Texto público: se enciende recién con el OK del dueño."""
    cot = registro.cotizacion
    nombre = cot.nombre.split(" ")[0][:40]
    pie = (
        f"MadyPack · Cooperativa de trabajo<br>{DIRECCION}<br>{CONTACTO}<br><br>"
        "Recibiste este mail porque nos escribiste desde nuestra web. Si no fuiste vos, podés "
        "ignorarlo. Para pedir acceso, corrección o eliminación de tus datos, respondé este mail."
    )
    html = (
        '<!DOCTYPE html><html lang="es"><body style="font-family:Arial,sans-serif;color:#0f172a;">'
        '<p style="font-size:22px;font-weight:bold;color:#1e3a7b;">MADYPACK</p>'
        '<h1 style="font-size:22px;color:#1e3a7b;">'
        f"¡Gracias por escribirnos, {escape(nombre)}!</h1>"
        '<p style="font-size:15px;color:#4b5563;">Recibimos tu consulta. Para hablar con un asesor '
        "al instante, escribinos por WhatsApp:</p>"
        f'<p style="margin:0 0 24px;"><a href="{escape(url_whatsapp())}"'
        ' style="display:inline-block;'
        "padding:12px 24px;background:#0b6bcb;color:#ffffff;text-decoration:none;font-weight:bold;"
        'font-size:14px;border-radius:8px;">Consultar por WhatsApp</a></p>'
        f'<p style="font-size:12px;color:#4b5563;">{pie}</p>'
        "</body></html>"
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


def mensaje_al_cliente(registro: Registro, respuestas: str) -> Mensaje:
    """El correo que corresponde al canal de entrada: «correo» (Escribinos) recibe el del WhatsApp;
    el formulario, la confirmación de cotización."""
    if registro.canal_entrada == "correo":
        return mensaje_whatsapp_consulta(registro, respuestas)
    return mensaje_confirmacion(registro, respuestas)
