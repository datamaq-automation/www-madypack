# SPDX-License-Identifier: AGPL-3.0-or-later
"""Servicios de cotizaciones: reglas, cálculos y funciones del dominio."""

from __future__ import annotations

import calendar
import hashlib
import ipaddress
import json
import statistics
from collections.abc import Iterable, Mapping
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from domain.catalogo.value_objects import (
    CANTIDAD_MAXIMA,
    CANTIDAD_MINIMA,
    LOGOS,
    MANIJAS,
    MAX_BOLSAS,
    MEDIDAS,
    PAPELES,
)
from domain.cotizaciones.exceptions import (
    ConflictoDeCuerpo,
    ErroresDeValidacion,
)
from domain.cotizaciones.value_objects import (
    _BUSCADORES_REFERRER,
    _CONTROL,
    _EMAIL,
    _FECHA,
    _GCLID_VALIDO,
    _GOOGLE,
    _LARGO_EMAIL,
    _REDES_REFERRER,
    BASE_PUBLICA,
    BASE_SEGUNDOS,
    BOTS_BLOQUEADOS,
    BOTS_PERMITIDOS,
    BUSCADORES,
    CANALES,
    CANALES_ENTRADA,
    DIMENSIONES_BOLSA,
    ESTADOS_COMERCIALES,
    ESTADOS_MAIL,
    FUENTE_DIRECTA,
    FUENTES_DIRECTAS,
    GOOGLE_FUENTES,
    HORAS_SIN_RESPONDER_POR_DEFECTO,
    IA_DOMINIOS,
    INTENTOS_MAXIMOS,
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
    MOTIVOS_RECHAZO,
    PATRON_TOKEN,
    PLAZO_DATOS_MESES,
    PLAZO_IP,
    RUTAS_PUBLICAS,
    TOPE_SEGUNDOS,
    VERSION_ESQUEMA,
    ZONA_NEGOCIO,
    Atribucion,
    Cotizacion,
    Entrada,
    Estado,
    Fila,
    LineaBolsa,
    LineaDeBolsa,
    Seguimiento,
    Widget,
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


def huella_del_cuerpo(cuerpo: dict[str, Any]) -> str:
    """Huella estable del cuerpo (claves ordenadas): sirve para la idempotencia."""
    serializado = json.dumps(cuerpo, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return "sha256:" + hashlib.sha256(serializado.encode("utf-8")).hexdigest()


def proximo_intento(ahora: datetime, intentos: int) -> datetime:
    """Retroceso exponencial: 60 s, 120 s, 240 s… con tope de 6 horas."""
    segundos = min(BASE_SEGUNDOS * (2 ** max(intentos - 1, 0)), TOPE_SEGUNDOS)
    return ahora + timedelta(seconds=segundos)


def encolar(
    existentes: dict[str, Entrada],
    clave_externa: str,
    tipo: str,
    cuerpo: dict[str, Any],
    ahora: datetime,
) -> tuple[dict[str, Entrada], Entrada]:
    """Agrega una entrada, o devuelve la existente si el cuerpo es el mismo (si no, conflicto)."""
    huella = huella_del_cuerpo(cuerpo)
    if clave_externa in existentes:
        previa = existentes[clave_externa]
        if previa.huella != huella:
            raise ConflictoDeCuerpo(f"la clave {clave_externa} ya existe con otro cuerpo")
        return existentes, previa
    nueva = Entrada(
        clave_externa=clave_externa,
        tipo=tipo,
        huella=huella,
        cuerpo=cuerpo,
        estado=Estado.PENDIENTE,
        intentos=0,
        proximo=ahora,
        creada_en=ahora,
    )
    return {**existentes, clave_externa: nueva}, nueva


def a_enviar(existentes: dict[str, Entrada], ahora: datetime, limite: int) -> list[Entrada]:
    """Entradas pendientes cuyo próximo intento ya llegó, más antiguas primero."""
    listas = [e for e in existentes.values() if e.estado is Estado.PENDIENTE and e.proximo <= ahora]
    return sorted(listas, key=lambda e: (e.proximo, e.creada_en))[:limite]


def registrar_fallo(entrada: Entrada, ahora: datetime, tipo_error: str) -> Entrada:
    """Un intento fallido: reprograma con retroceso, o pasa a fallido con alerta al agotarlos."""
    intentos = entrada.intentos + 1
    if intentos >= INTENTOS_MAXIMOS:
        return replace(
            entrada,
            intentos=intentos,
            estado=Estado.FALLIDO,
            ultimo_error=tipo_error,
            alerta=True,
        )
    return replace(
        entrada,
        intentos=intentos,
        proximo=proximo_intento(ahora, intentos),
        ultimo_error=tipo_error,
    )


def confirmar(entrada: Entrada, referencia_externa: str) -> Entrada:
    """Xubio confirmó: se purga el cuerpo y queda solo la referencia."""
    if not referencia_externa:
        raise ValueError("la confirmación necesita la referencia externa")
    return replace(
        entrada,
        estado=Estado.CONFIRMADO,
        cuerpo=None,
        referencia_externa=referencia_externa,
        ultimo_error="",
        alerta=False,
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
    """Entero con los dígitos del texto. Sin dígitos devuelve None.

    Un número enorme no se convierte: int() falla por encima de los 4300 dígitos y alcanza con
    devolver algo mayor al tope para que la validación lo rechace.
    """
    solo_digitos = "".join(c for c in valor if c.isdecimal())
    if not solo_digitos:
        return None
    if len(solo_digitos) > len(str(CANTIDAD_MAXIMA)):
        return CANTIDAD_MAXIMA + 1
    return int(solo_digitos)


def _bolsas(datos: Mapping[str, str], errores: list[str]) -> tuple[LineaBolsa, ...]:
    """Lee `bolsas[i][campo]`, con i de 0 a 9. Una línea totalmente vacía se ignora."""
    lineas: list[LineaBolsa] = []
    for i in range(MAX_BOLSAS):
        campo = f"bolsas[{i}][{{}}]".format
        papel = _linea(datos.get(campo("papel"), ""), 20)
        manija = _linea(datos.get(campo("manija"), ""), 20)
        medida = _linea(datos.get(campo("medida"), ""), 60)
        logo = _linea(datos.get(campo("logo"), ""), 20)
        cantidad = _cantidad(datos.get(campo("cantidad"), ""))
        if cantidad is None and not (papel or manija or medida or logo):
            continue

        for nombre, valor, validos in (
            ("papel", papel, PAPELES),
            ("manija", manija, MANIJAS),
            ("medida", medida, MEDIDAS),
            ("logo", logo, LOGOS),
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


def _validar_pedido(bolsas: list[LineaBolsa] | tuple[LineaBolsa, ...], errores: list[str]) -> None:
    hay_error_de_linea = any(e.startswith("bolsas[") for e in errores)
    if not bolsas and not hay_error_de_linea:
        errores.append("pedido")
    elif not hay_error_de_linea and sum(linea.cantidad for linea in bolsas) < CANTIDAD_MINIMA:
        # Regla de MadyPack, sin excepciones: el mínimo es sobre el total de las líneas.
        errores.append("minimo")


def validar_cotizacion(datos: Mapping[str, str]) -> Cotizacion:
    """Valida y normaliza los campos del formulario. Lanza ErroresDeValidacion."""
    errores: list[str] = []
    nombre, empresa, email, celular = _validar_contacto(datos, errores)
    bolsas = _bolsas(datos, errores)
    _validar_pedido(bolsas, errores)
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


def dia_de_negocio(creada_en: datetime) -> date:
    if creada_en.tzinfo is None:
        raise ValueError("creada_en debe tener zona horaria")
    return creada_en.astimezone(ZONA_NEGOCIO).date()


def _seguimiento(
    items: Iterable[Seguimiento], ahora: datetime, horas_sin_responder: int
) -> tuple[dict[str, int], int, float | None]:
    """(conteo por estado comercial, sin responder, mediana de horas hasta la primera respuesta)."""
    por_estado = {estado: 0 for estado in ESTADOS_COMERCIALES}
    sin_responder = 0
    demoras: list[float] = []
    limite = timedelta(hours=horas_sin_responder)
    for item in items:
        if item.estado not in por_estado:
            raise ValueError(f"estado comercial desconocido: {item.estado!r}")
        por_estado[item.estado] += 1
        if item.primera_respuesta_en is not None:
            demoras.append((item.primera_respuesta_en - item.creada_en).total_seconds() / 3600)
        elif item.estado == "nueva" and ahora - item.creada_en > limite:
            sin_responder += 1
    mediana = round(statistics.median(demoras), 1) if demoras else None
    return por_estado, sin_responder, mediana


def dia_de_ayer(ahora: datetime) -> date:
    """Día de negocio anterior al de `ahora`: el que cubre el export diario de las 06:00."""
    return dia_de_negocio(ahora) - timedelta(days=1)


def _contar_filas(filas: Iterable[Fila]) -> tuple[dict[str, int], dict[str, int], Decimal, int]:
    por_estado: dict[str, int] = {estado: 0 for estado in ESTADOS_MAIL}
    por_canal: dict[str, int] = {canal: 0 for canal in CANALES}
    valor_total = Decimal(0)
    sin_valor = 0
    for fila in filas:
        estado, canal = fila[0], fila[1]
        valor = fila[2] if len(fila) > 2 else None
        if valor is None:
            sin_valor += 1
        else:
            valor_total += valor
        if canal not in por_canal:
            raise ValueError(f"canal desconocido: {canal!r}")
        por_estado[estado] = por_estado.get(estado, 0) + 1
        por_canal[canal] += 1
    return por_estado, por_canal, valor_total, sin_valor


def _por_canal_entrada(total: int, canales: Iterable[str] | None) -> dict[str, int]:
    conteo = {canal: 0 for canal in CANALES_ENTRADA}
    if canales is None:
        conteo["formulario"] = total
        return conteo
    for canal in canales:
        if canal not in conteo:
            raise ValueError(f"canal de entrada desconocido: {canal!r}")
        conteo[canal] += 1
    if sum(conteo.values()) != total:
        raise ValueError("el conteo por canal de entrada no coincide con el total")
    return conteo


def _clics_validados(clics: Mapping[str, int] | None) -> dict[str, int]:
    conteo = {canal: 0 for canal in CANALES}
    for canal, cantidad in (clics or {}).items():
        if canal not in conteo:
            raise ValueError(f"canal de clic desconocido: {canal!r}")
        conteo[canal] = cantidad
    return conteo


def _por_canal_tipo_bolsa(
    lineas: Iterable[LineaDeBolsa] | None,
) -> dict[str, dict[str, dict[str, int]]]:
    conteo: dict[str, dict[str, dict[str, int]]] = {
        canal: {dimension: {} for dimension in DIMENSIONES_BOLSA} for canal in CANALES
    }
    for canal, papel, manija, medida, unidades in lineas or ():
        if canal not in conteo:
            raise ValueError(f"canal de atribución desconocido: {canal!r}")
        if unidades < 0:
            raise ValueError("unidades negativas en una línea de bolsa")
        valores = {"papel": papel, "manija": manija, "medida": medida}
        for dimension, valor in valores.items():
            cuenta = conteo[canal][dimension]
            cuenta[valor] = cuenta.get(valor, 0) + unidades
    return {
        canal: {dimension: dict(sorted(v.items())) for dimension, v in dims.items()}
        for canal, dims in conteo.items()
    }


def _rechazos_validados(rechazos: Mapping[str, int] | None) -> dict[str, int]:
    rechazados = {motivo: 0 for motivo in MOTIVOS_RECHAZO}
    for motivo, cantidad in (rechazos or {}).items():
        if motivo not in rechazados:
            raise ValueError(f"motivo de rechazo desconocido: {motivo!r}")
        rechazados[motivo] = cantidad
    return rechazados


def _bloque_comercial(
    total: int,
    seguimiento: Iterable[Seguimiento] | None,
    ahora: datetime | None,
    horas_sin_responder: int,
) -> tuple[dict[str, int], int, float | None]:
    if seguimiento is None:
        comerciales = {estado: 0 for estado in ESTADOS_COMERCIALES}
        comerciales["nueva"] = total
        return comerciales, 0, None
    if ahora is None:
        raise ValueError("con seguimiento hace falta `ahora`")
    comerciales, sin_responder, mediana = _seguimiento(seguimiento, ahora, horas_sin_responder)
    if sum(comerciales.values()) != total:
        raise ValueError("el seguimiento no coincide con el total")
    return comerciales, sin_responder, mediana


def construir_export(
    fecha: date,
    filas: Iterable[Fila],
    rechazos: Mapping[str, int] | None = None,
    seguimiento: Iterable[Seguimiento] | None = None,
    ahora: datetime | None = None,
    horas_sin_responder: int = HORAS_SIN_RESPONDER_POR_DEFECTO,
    canales_entrada: Iterable[str] | None = None,
    clics_whatsapp: Mapping[str, int] | None = None,
    tipos_de_bolsa: Iterable[LineaDeBolsa] | None = None,
) -> dict[str, object]:
    """Arma el agregado de un día. `filas` trae (estado_mail, canal[, valor_estimado]) por cada
    cotización de ese día. Los canales siempre aparecen (aunque valgan 0) y su suma es el total.
    Sin tercer elemento, o con None, la cotización cuenta como sin valor (v3). `rechazos` trae los
    envíos descartados por motivo (v4); un motivo ausente vale 0 y uno desconocido es un error.

    v7: `seguimiento` trae un elemento por cotización del día. Sin él, todas cuentan como «nueva»,
    sin responder 0 y sin mediana. `sin_responder` y la mediana son una FOTO al momento `ahora`:
    repetir la fecha más tarde puede dar otro valor (el resto del archivo no cambia).

    v8 (SPEC 20, solo aditiva): `canales_entrada` trae el canal de entrada de cada cotización del
    día (sin él, todas cuentan como «formulario»). `clics_whatsapp` trae los clics del día por canal
    de atribución; un canal ausente vale 0 y uno desconocido es un error.

    v9 (solo aditiva): `tipos_de_bolsa` trae una línea por tipo de bolsa pedido ese día (canal de
    atribución, papel, manija, medida y unidades). Sin él, `por_canal_tipo_bolsa` va en cero.
    Solo conteos: ni cotización, ni cliente, ni contenido."""
    por_estado, por_canal, valor_total, sin_valor = _contar_filas(filas)
    rechazados = _rechazos_validados(rechazos)
    total = sum(por_estado.values())
    if sum(por_canal.values()) != total:
        raise ValueError("el conteo por canal no coincide con el total")
    comerciales, sin_responder, mediana = _bloque_comercial(
        total, seguimiento, ahora, horas_sin_responder
    )
    return {
        "version": VERSION_ESQUEMA,
        "fecha": fecha.isoformat(),
        "total": total,
        "por_estado": dict(sorted(por_estado.items())),
        "por_canal": {canal: por_canal[canal] for canal in CANALES},
        "valor_estimado_total": int(valor_total),
        "cotizaciones_sin_valor": sin_valor,
        "rechazos_robots": rechazados,
        "por_estado_comercial": comerciales,
        "sin_responder": sin_responder,
        "primera_respuesta_horas_mediana": mediana,
        "por_canal_entrada": _por_canal_entrada(total, canales_entrada),
        "clics_whatsapp": _clics_validados(clics_whatsapp),
        "por_canal_tipo_bolsa": _por_canal_tipo_bolsa(tipos_de_bolsa),
    }


def robots_txt(indexable: bool) -> str:
    if not indexable:
        return "User-agent: *\nDisallow: /\n"
    permitidos = "".join(f"User-agent: {bot}\nAllow: /\n\n" for bot in BOTS_PERMITIDOS)
    bloqueados = "".join(f"User-agent: {bot}\nDisallow: /\n\n" for bot in BOTS_BLOQUEADOS)
    return (
        f"User-agent: *\nAllow: /\n\n{permitidos}{bloqueados}Sitemap: {BASE_PUBLICA}/sitemap.xml\n"
    )


def archivo_de_ruta(ruta: str) -> str:
    """Archivo del frontend que sirve una ruta pública: "/" es index.html."""
    return "index.html" if ruta == "/" else ruta.lstrip("/")


def sitemap_xml(fechas: Mapping[str, str] | None = None) -> str:
    """`fechas`: ruta pública -> AAAA-MM-DD del último cambio real. Sin fecha, no hay lastmod."""
    fechas = fechas or {}
    for ruta, fecha in fechas.items():
        if not _FECHA.fullmatch(fecha):
            raise ValueError(f"fecha inválida para {ruta}: {fecha!r}")
    entradas = "".join(
        f"  <url>\n    <loc>{BASE_PUBLICA}{ruta}</loc>\n"
        + (f"    <lastmod>{fechas[ruta]}</lastmod>\n" if ruta in fechas else "")
        + "  </url>\n"
        for ruta in RUTAS_PUBLICAS
    )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f"{entradas}"
        "</urlset>\n"
    )


def llms_txt() -> str:
    """Resumen para modelos de lenguaje (llms.txt). Solo hechos que ya están en la portada: sin
    precios ni promesas nuevas. El contacto se remite a la portada para no repetir (y desalinear)
    datos que viven allí. Si cambia la portada, se revisa este texto (lo cubre un test)."""
    return (
        "# MadyPack\n\n"
        "> Fábrica cooperativa de bolsas de papel en Garín, Buenos Aires. Fabricamos bolsas de "
        "papel kraft marrón y kraft blanco, con y sin manija, y personalizadas con el logo del "
        "cliente. Es una marca de la Cooperativa de Trabajo Madygraf Ltda.\n\n"
        "## Qué ofrecemos\n\n"
        "- Bolsa de papel kraft blanco con manija\n"
        "- Bolsa de papel kraft marrón con manija\n"
        "- Bolsa de papel kraft blanco sin manija\n"
        "- Bolsa de papel kraft marrón sin manija\n"
        "- Bolsa de papel personalizada con logo\n\n"
        "## Condiciones\n\n"
        "- Pedido mínimo: 1.000 unidades.\n"
        "- Envíos a todo el país. El envío es gratis a AMBA a partir de 5.000 unidades.\n"
        "- Se paga por transferencia o en efectivo. Facturamos A y B.\n"
        "- El precio depende del modelo, la cantidad y la personalización: se cotiza por "
        "formulario o por WhatsApp.\n\n"
        "## Enlaces\n\n"
        f"- [Portada, catálogo y preguntas frecuentes]({BASE_PUBLICA}/)\n"
        f"- [Pedir una cotización]({BASE_PUBLICA}/#cotizar)\n"
        f"- [Contacto y ubicación]({BASE_PUBLICA}/#contacto)\n"
        f"- [Política de privacidad]({BASE_PUBLICA}/politica-de-privacidad.html)\n"
    )


def clave_de_limite(ip: str) -> str:
    texto = (ip or "").strip()
    try:
        direccion = ipaddress.ip_address(texto)
    except ValueError:
        return ip
    if direccion.version == 6:
        if direccion.ipv4_mapped is not None:
            return str(direccion.ipv4_mapped)
        return str(ipaddress.ip_network(f"{direccion}/64", strict=False))
    return str(direccion)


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


def widget_del_sitio(asistido: bool, url: str, token: str) -> tuple[Widget | None, str | None]:
    """El widget a montar, o (None, motivo) si no se monta. En modo directo: (None, None)."""
    if not asistido:
        return None, None
    if not url:
        return None, "CHATWOOT_URL está vacío: el widget no se monta"
    if not token:
        return None, "CHATWOOT_TOKEN está vacío: el widget no se monta"
    if not PATRON_TOKEN.match(token):
        return None, "CHATWOOT_TOKEN tiene caracteres no válidos: el widget no se monta"
    return Widget(url=url.rstrip("/"), token=token), None


def configuracion_publica(widget: Widget | None) -> dict[str, object]:
    """Lo que devuelve /api/configuracion: solo la URL del widget, nunca el token."""
    return {"widget": None if widget is None else {"url": widget.url}}
