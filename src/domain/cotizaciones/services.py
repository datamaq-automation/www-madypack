# SPDX-License-Identifier: AGPL-3.0-or-later
# src/domain/cotizaciones/services.py
"""Servicios de cotizaciones: reglas, cálculos y funciones del dominio."""

from __future__ import annotations

import calendar
from collections.abc import Mapping
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal
from enum import StrEnum

from src.domain.compartido.value_objects import (
    CANTIDAD_MAXIMA,
    Catalogo,
)
from src.domain.cotizaciones.entities import Atribucion
from src.domain.cotizaciones.entities import (
    a_enviar as a_enviar,
)
from src.domain.cotizaciones.entities import (
    clave_de_limite as clave_de_limite,
)
from src.domain.cotizaciones.entities import (
    confirmar as confirmar,
)
from src.domain.cotizaciones.entities import (
    encolar as encolar,
)
from src.domain.cotizaciones.entities import (
    huella_del_cuerpo as huella_del_cuerpo,
)
from src.domain.cotizaciones.entities import (
    proximo_intento as proximo_intento,
)
from src.domain.cotizaciones.entities import (
    registrar_fallo as registrar_fallo,
)
from src.domain.cotizaciones.events import (
    archivo_de_ruta as archivo_de_ruta,
)
from src.domain.cotizaciones.events import (
    construir_export as construir_export,
)
from src.domain.cotizaciones.events import (
    dia_de_ayer as dia_de_ayer,
)
from src.domain.cotizaciones.events import (
    dia_de_negocio as dia_de_negocio,
)
from src.domain.cotizaciones.events import (
    llms_txt as llms_txt,
)
from src.domain.cotizaciones.events import (
    robots_txt as robots_txt,
)
from src.domain.cotizaciones.events import (
    sitemap_xml as sitemap_xml,
)
from src.domain.cotizaciones.exceptions import (
    ConflictoDeCuerpo as ConflictoDeCuerpo,
)
from src.domain.cotizaciones.exceptions import (
    ErroresDeValidacion,
)
from src.domain.cotizaciones.value_objects import (
    _BUSCADORES_REFERRER,
    _CONTROL,
    _EMAIL,
    _ENTERO_CON_MILES,
    _GCLID_VALIDO,
    _GOOGLE,
    _LARGO_EMAIL,
    _REDES_REFERRER,
    BUSCADORES,
    FUENTE_DIRECTA,
    FUENTES_DIRECTAS,
    GOOGLE_FUENTES,
    IA_DOMINIOS,
    LARGO_CAMPANA,
    LARGO_CANTIDAD_APROX,
    LARGO_FUENTE,
    LARGO_GCLID,
    LARGO_MEDIO,
    LARGO_MENSAJE_CONSULTA,
    LARGO_PAGINA,
    LARGO_TIPO_BOLSA,
    MEDIOS_PAGO,
    MEDIOS_PAGO_GOOGLE,
    META_FUENTES,
    PLAZO_DATOS_MESES,
    PLAZO_IP,
    Cotizacion,
    LineaBolsa,
)


def _es_o_subdominio(host: str, dominio: str) -> bool:
    return host == dominio or host.endswith("." + dominio)


def normalizar_referrer(host: str) -> tuple[str, str]:
    """(fuente, medio) de un sitio de referencia crudo. Sin `www.`; buscadores conocidos como
    medio `organic`, redes (incluye `l.`, `lm.`, `m.`) como `social` y chats de IA como `ia`.
    Lo desconocido queda como el host y sin medio. Las fuentes salen en las listas de `canales`,
    así el canal no cambia."""
    limpio = _CONTROL.sub("", (host or "").strip().lower()).rstrip(".")
    limpio = limpio.removeprefix("www.")
    if any(_es_o_subdominio(limpio, d) for d in IA_DOMINIOS):
        return limpio, "ia"
    if _GOOGLE.fullmatch(limpio):
        return "google", "organic"
    for dominio, nombre in _BUSCADORES_REFERRER.items():
        if _es_o_subdominio(limpio, dominio):
            return nombre, "organic"
    for dominio, nombre in _REDES_REFERRER.items():
        if _es_o_subdominio(limpio, dominio):
            return nombre, "social"
    return limpio, ""


def _texto(valor: str | None, largo: int) -> str:
    limpio = _CONTROL.sub("", (valor or "").strip())
    return limpio[:largo]


def atribucion_desde(datos: Mapping[str, str]) -> Atribucion:
    """Arma el origen desde los campos que manda el formulario:
    `utm_source`, `utm_medium`, `utm_campaign`, `gclid`, `pagina_entrada` y `referrer` (solo el
    nombre del sitio de referencia, sin ruta ni parámetros).

    Fuente: `utm_source`; si no llegó, el sitio de referencia normalizado (con su medio, si no
    llegó `utm_medium`); si tampoco, `directo`."""
    utm_source = _texto(datos.get("utm_source"), LARGO_FUENTE)
    referrer = _texto(datos.get("referrer"), LARGO_FUENTE)
    medio_referrer = ""
    if utm_source:
        fuente = utm_source
    elif referrer:
        fuente, medio_referrer = normalizar_referrer(referrer)
    else:
        fuente = FUENTE_DIRECTA
    gclid = _GCLID_VALIDO.sub("", (datos.get("gclid") or "").strip())[:LARGO_GCLID]
    return Atribucion(
        fuente=fuente,
        medio=_texto(datos.get("utm_medium"), LARGO_MEDIO) or medio_referrer,
        campana=_texto(datos.get("utm_campaign"), LARGO_CAMPANA),
        pagina_entrada=_texto(datos.get("pagina_entrada"), LARGO_PAGINA),
        gclid=gclid,
    )


def _normalizar(valor: str) -> str:
    limpio = (valor or "").strip().lower().rstrip(".")
    return "" if limpio == "(none)" else limpio


def _es_ia(fuente: str) -> bool:
    return any(fuente == d or fuente.endswith("." + d) for d in IA_DOMINIOS)


def _canal_pago(f: str, m: str, gclid: str) -> str | None:
    if (gclid or "").strip():
        return "google_ads"
    if f in META_FUENTES:
        return "meta"
    if _es_ia(f):
        return "ia"
    if f in GOOGLE_FUENTES and m in MEDIOS_PAGO_GOOGLE:
        return "google_ads"
    return None


def _canal_no_pago(f: str, m: str) -> str:
    if m == "organic" or (f in BUSCADORES and m not in MEDIOS_PAGO):
        return "organico"
    if f in FUENTES_DIRECTAS:
        return "directo"
    return "otro"


def canal_de(fuente: str, medio: str, gclid: str) -> str:
    """Canal de una cotización según su fuente, medio y clic de Google Ads."""
    f = _normalizar(fuente)
    m = _normalizar(medio)
    return _canal_pago(f, m, gclid) or _canal_no_pago(f, m)


def _linea(valor: str, maximo: int) -> str:
    """Una sola línea, sin espacios sobrantes, recortada. Evita inyección de cabeceras."""
    limpio = " ".join(valor.replace("\r", " ").replace("\n", " ").replace("\t", " ").split())
    return limpio[:maximo]


def _bloque(valor: str, maximo: int) -> str:
    """Respeta los saltos de línea y reduce líneas vacías repetidas."""
    texto = valor.replace("\r\n", "\n").replace("\r", "\n").strip()
    while "\n\n\n" in texto:
        texto = texto.replace("\n\n\n", "\n\n")
    return texto[:maximo]


def _cantidad(valor: str) -> int | None:
    """Unidades escritas como entero, con o sin punto de miles: «1500» o «1.500».

    Misma regla que el navegador (`unidadesDe`, static/js/cotizacion/dominio.js). Lo ambiguo
    («1.5», «1,500») no se adivina: devuelve None y la validación lo rechaza.

    Un número enorme no se convierte: int() falla por encima de los 4300 dígitos y alcanza con
    devolver algo mayor al tope para que la validación lo rechace.
    """
    texto = valor.strip()
    if not _ENTERO_CON_MILES.fullmatch(texto):
        return None
    digitos = texto.replace(".", "").lstrip("0") or "0"
    if len(digitos) > len(str(CANTIDAD_MAXIMA)):
        return CANTIDAD_MAXIMA + 1
    return int(digitos)


def _bolsas(
    datos: Mapping[str, str], errores: list[str], catalogo: Catalogo
) -> tuple[LineaBolsa, ...]:
    """Lee `bolsas[i][campo]`, con i desde 0 hasta el tope del catálogo. Una línea
    totalmente vacía se ignora."""
    lineas: list[LineaBolsa] = []
    for i in range(catalogo.max_bolsas):
        campo = f"bolsas[{i}][{{}}]".format
        papel = _linea(datos.get(campo("papel"), ""), 20)
        manija = _linea(datos.get(campo("manija"), ""), 20)
        medida = _linea(datos.get(campo("medida"), ""), 60)
        logo = _linea(datos.get(campo("logo"), ""), 20)
        cantidad_escrita = datos.get(campo("cantidad"), "")
        if not (cantidad_escrita.strip() or papel or manija or medida or logo):
            continue
        cantidad = _cantidad(cantidad_escrita)

        for nombre, valor, validos in (
            ("papel", papel, catalogo.papeles),
            ("manija", manija, catalogo.manijas),
            ("medida", medida, catalogo.medidas),
            ("logo", logo, catalogo.logos),
        ):
            if valor and valor not in validos:
                errores.append(campo(nombre))

        if cantidad is None or not 1 <= cantidad <= CANTIDAD_MAXIMA:
            errores.append(campo("cantidad"))
            continue
        lineas.append(LineaBolsa(papel, manija, medida, logo, cantidad))
    return tuple(lineas)


def _validar_necesidad(datos: Mapping[str, str], errores: list[str], exigir: bool) -> str:
    """Tipo de bolsa (texto) y cantidad aproximada (con al menos un número). Vacío si no se exige y
    no vinieron."""
    tipo = _linea(datos.get("tipo_bolsa", ""), LARGO_TIPO_BOLSA)
    cantidad = _linea(datos.get("cantidad_aprox", ""), LARGO_CANTIDAD_APROX)
    if exigir and not tipo:
        errores.append("tipo_bolsa")
    if (exigir or cantidad) and not any(c.isdigit() for c in cantidad):
        errores.append("cantidad_aprox")
    lineas = []
    if tipo:
        lineas.append(f"Tipo de bolsa: {tipo}")
    if cantidad:
        lineas.append(f"Cantidad aproximada: {cantidad}")
    return "\n".join(lineas)


def _validar_contacto(datos: Mapping[str, str], errores: list[str]) -> tuple[str, str, str, str]:
    nombre = _linea(datos.get("nombre", ""), 120)
    if not nombre:
        errores.append("nombre")
    empresa = _linea(datos.get("empresa", ""), 120)
    email = _linea(datos.get("email", ""), _LARGO_EMAIL + 1)
    if len(email) > _LARGO_EMAIL or not _EMAIL.match(email):
        errores.append("email")
    celular = _linea(datos.get("celular", ""), 40)
    if celular and sum(c.isdigit() for c in celular) < 8:
        errores.append("celular")
    return nombre, empresa, email, celular


def validar_consulta(datos: Mapping[str, str], *, exigir_necesidad: bool = False) -> Cotizacion:
    """«Escribinos» (SPEC 20): los mismos datos de contacto y un mensaje obligatorio, sin bolsas.
    Con el filtro del CTA activo (#474, criterio #480 opción A) se exige además qué necesita: tipo
    de bolsa y cantidad aproximada, que se anteponen al mensaje. Lanza ErroresDeValidacion."""
    errores: list[str] = []
    nombre, empresa, email, celular = _validar_contacto(datos, errores)
    mensaje = _bloque(datos.get("mensaje", ""), LARGO_MENSAJE_CONSULTA)
    if not mensaje:
        errores.append("mensaje")
    necesidad = _validar_necesidad(datos, errores, exigir_necesidad)
    if errores:
        raise ErroresDeValidacion(errores)
    if necesidad:
        mensaje = f"{necesidad}\n\n{mensaje}"
    return Cotizacion(
        nombre=nombre,
        empresa=empresa,
        email=email,
        celular=celular,
        bolsas=(),
        comentarios=mensaje,
        acepta_promociones=datos.get("novedades", "") == "Sí",
    )


def _validar_pedido(
    bolsas: list[LineaBolsa] | tuple[LineaBolsa, ...], errores: list[str], cantidad_minima: int
) -> None:
    hay_error_de_linea = any(e.startswith("bolsas[") for e in errores)
    if not bolsas and not hay_error_de_linea:
        errores.append("pedido")
    elif not hay_error_de_linea and sum(linea.cantidad for linea in bolsas) < cantidad_minima:
        # Regla de MadyPack, sin excepciones: el mínimo es sobre el total de las líneas.
        errores.append("minimo")


def validar_cotizacion(datos: Mapping[str, str], catalogo: Catalogo) -> Cotizacion:
    """Valida y normaliza los campos del formulario. Lanza ErroresDeValidacion."""
    errores: list[str] = []
    nombre, empresa, email, celular = _validar_contacto(datos, errores)
    bolsas = _bolsas(datos, errores, catalogo)
    _validar_pedido(bolsas, errores, catalogo.cantidad_minima)
    comentarios = _bloque(datos.get("mensaje", ""), 1000)
    acepta = datos.get("novedades", "") == "Sí"

    if errores:
        raise ErroresDeValidacion(errores)

    return Cotizacion(
        nombre=nombre,
        empresa=empresa,
        email=email,
        celular=celular,
        bolsas=bolsas,
        comentarios=comentarios,
        acepta_promociones=acepta,
    )


def sumar_meses(momento: datetime, meses: int) -> datetime:
    """`momento` más `meses` calendario (negativos, restar). Si el día no existe en el mes destino,
    cae al último día del mes. Siempre devuelve un datetime con zona UTC."""
    total = momento.year * 12 + (momento.month - 1) + meses
    anio, mes_base = divmod(total, 12)
    mes = mes_base + 1
    dia = min(momento.day, calendar.monthrange(anio, mes)[1])
    base = momento if momento.tzinfo is not None else momento.replace(tzinfo=UTC)
    return base.astimezone(UTC).replace(year=anio, month=mes, day=dia)


def vencimientos(creada_en: datetime, meses: int = PLAZO_DATOS_MESES) -> tuple[datetime, datetime]:
    """(vence_datos, vence_ip) para una cotización creada en `creada_en`. Sin zona, se toma UTC.
    `meses` es el plazo de los datos personales (RETENCION_COTIZACIONES_MESES)."""
    utc = creada_en.replace(tzinfo=UTC) if creada_en.tzinfo is None else creada_en.astimezone(UTC)
    return sumar_meses(utc, meses), utc + PLAZO_IP


def redondear_a_centena(monto: Decimal) -> Decimal:
    """Redondea al múltiplo de 100 más cercano; en el medio, hacia arriba."""
    return (monto / 100).quantize(Decimal(1), rounding=ROUND_HALF_UP) * 100


def es_precio_utilizable(precio: Decimal) -> bool:
    """R11: un precio unitario se muestra solo si es finito, positivo y con como mucho centavos."""
    return precio.is_finite() and precio > 0 and precio == precio.quantize(Decimal("0.01"))


class ModoCta(StrEnum):
    """Modo de contacto principal configurado para la portada."""

    DIRECTO = "directo"
    ASISTIDO = "asistido"

    @property
    def es_asistido(self) -> bool:
        """Indica si el CTA principal pasa por el flujo asistido."""
        return self is ModoCta.ASISTIDO

    @property
    def exige_necesidad(self) -> bool:
        """Indica si una consulta por correo exige describir la necesidad."""
        return self is ModoCta.ASISTIDO


def modo_cta_desde_es_whatsapp(es_whatsapp: bool | None) -> ModoCta:
    """Traduce la bandera ES_WHATSAPP al enum de dominio (por defecto directo)."""
    if es_whatsapp is False:
        return ModoCta.ASISTIDO
    return ModoCta.DIRECTO
