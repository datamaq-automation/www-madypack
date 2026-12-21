# SPDX-License-Identifier: AGPL-3.0-or-later
# src/domain/costeo/services.py
"""Servicios del costeo: papel, pegamento, mano de obra, sistemas de costo, rutas y vigencias."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from src.domain.compartido.services import ancho_de_bobina_cm, cutoff_cm, motivos_de_rechazo
from src.domain.compartido.value_objects import FormatoBolsa, LimitesMaquina
from src.domain.costeo.entities import (
    COMPLETO_INTEGRAL as COMPLETO_INTEGRAL,
)
from src.domain.costeo.entities import (
    COMPLETO_NORMALIZADO_INTEGRAL as COMPLETO_NORMALIZADO_INTEGRAL,
)
from src.domain.costeo.entities import (
    COMPLETO_POR_ABSORCION as COMPLETO_POR_ABSORCION,
)
from src.domain.costeo.entities import (
    SISTEMA_VIGENTE as SISTEMA_VIGENTE,
)
from src.domain.costeo.entities import (
    VARIABLE_RESULTANTE as VARIABLE_RESULTANTE,
)
from src.domain.costeo.entities import (
    VIGENTE as VIGENTE,
)
from src.domain.costeo.entities import (
    CapacidadPotencial as CapacidadPotencial,
)
from src.domain.costeo.entities import (
    PromedioMovil as PromedioMovil,
)
from src.domain.costeo.entities import (
    _Sistema as _Sistema,
)
from src.domain.costeo.entities import (
    cerrar_vigente as cerrar_vigente,
)
from src.domain.costeo.entities import (
    elementos_del_alcance as elementos_del_alcance,
)
from src.domain.costeo.entities import (
    total_del_alcance as total_del_alcance,
)
from src.domain.costeo.entities import (
    validar_cambio as validar_cambio,
)
from src.domain.costeo.entities import (
    version_capacidad as version_capacidad,
)
from src.domain.costeo.entities import (
    version_potencial as version_potencial,
)
from src.domain.costeo.exceptions import (
    CuentaSinMapear,
)
from src.domain.costeo.ports import (
    ParametrosCosteadorRepository,
    ParametrosCosteoRepository,
    ParametrosManoObraRepository,
    ParametrosPegamentoRepository,
)
from src.domain.costeo.value_objects import (
    _CM2_POR_M2,
    _G_POR_KG,
    CENTAVO,
    CERO,
    ESCALA_DEL_DINERO,
    FONDO,
    SOLAPA,
    CapacidadDeRuta,
    CapacidadNormal,
    CentroDeCosto,
    ElementoDelCosto,
    GastoMensualPromedio,
    GrupoDeCosto,
    RenglonDeGasto,
    Ruta,
)


def redondear_dinero(monto: Decimal) -> Decimal:
    return monto.quantize(ESCALA_DEL_DINERO, rounding=ROUND_HALF_UP)


def promedio_mensual_por_grupo(
    renglones: Iterable[RenglonDeGasto],
    mapa_cuenta_grupo: Mapping[str, GrupoDeCosto],
    meses: int,
) -> dict[GrupoDeCosto, Decimal]:
    """Promedio mensual por grupo. Sin renglones, el grupo no aparece (queda pendiente).

    Cuenta sin mapear: CuentaSinMapear. Los meses deben ser positivos.
    """
    if meses <= 0:
        raise ValueError("los meses del promedio deben ser positivos")
    totales: dict[GrupoDeCosto, Decimal] = {}
    for renglon in renglones:
        grupo = mapa_cuenta_grupo.get(renglon.cuenta_codigo)
        if grupo is None:
            raise CuentaSinMapear(f"la cuenta {renglon.cuenta_codigo} no está mapeada a un grupo")
        totales[grupo] = totales.get(grupo, Decimal(0)) + renglon.importe
    return {grupo: total / Decimal(meses) for grupo, total in totales.items()}


def elemento_del_grupo(
    grupo: GrupoDeCosto, centro: CentroDeCosto | None
) -> ElementoDelCosto | None:
    """A qué elemento del costo va cada grupo. None si falta el centro para mano de obra
    (pendiente)."""
    if grupo is GrupoDeCosto.ELECTRICIDAD:
        return ElementoDelCosto.INDIRECTOS_DE_PRODUCCION
    if grupo is GrupoDeCosto.ADMINISTRATIVOS:
        return ElementoDelCosto.ADMINISTRACION
    if centro is None:
        return None
    if centro is CentroDeCosto.PRODUCCION:
        return ElementoDelCosto.INDIRECTOS_DE_PRODUCCION
    return ElementoDelCosto.ADMINISTRACION


def reparto_por_bolsa(
    gasto: GastoMensualPromedio,
    bolsas_por_mes: Decimal | None,
) -> Decimal | None:
    """Costo del grupo por bolsa: gasto mensual / capacidad normal (bolsas por mes). None si falta
    algo."""
    if gasto.importe is None or bolsas_por_mes is None:
        return None
    if gasto.importe < 0:
        raise ValueError("un gasto mensual no puede ser negativo")
    if bolsas_por_mes <= 0:
        raise ValueError("la capacidad normal debe ser positiva")
    return (gasto.importe / bolsas_por_mes).quantize(CENTAVO, rounding=ROUND_HALF_UP)


def _puede_alimentar(grupo: GrupoDeCosto, elemento: ElementoDelCosto) -> bool:
    if grupo is GrupoDeCosto.MANO_DE_OBRA:
        return True
    if grupo is GrupoDeCosto.ELECTRICIDAD:
        return elemento is ElementoDelCosto.INDIRECTOS_DE_PRODUCCION
    return elemento is ElementoDelCosto.ADMINISTRACION


def costos_por_elemento(
    gastos: dict[GrupoDeCosto, GastoMensualPromedio],
    bolsas_por_mes: Decimal | None,
) -> dict[ElementoDelCosto, Decimal | None]:
    """Costo fijo por bolsa de cada elemento. Si falta un grupo que aporta, el elemento queda
    pendiente.

    Un grupo ausente pone pendientes a todos los elementos que podría alimentar: mano de obra puede
    ir a
    indirectos o a administración, así que sin ella ninguno de los dos se calcula.
    """
    resultado: dict[ElementoDelCosto, Decimal | None] = {e: Decimal(0) for e in ElementoDelCosto}
    for grupo in GrupoDeCosto:
        posibles = [e for e in ElementoDelCosto if _puede_alimentar(grupo, e)]
        gasto = gastos.get(grupo)
        if gasto is None:
            for e in posibles:
                resultado[e] = None
            continue
        elemento = elemento_del_grupo(grupo, gasto.centro)
        if elemento is None:
            for e in posibles:
                resultado[e] = None
            continue
        valor = reparto_por_bolsa(gasto, bolsas_por_mes)
        actual = resultado[elemento]
        if actual is None:
            continue
        resultado[elemento] = None if valor is None else actual + valor
    return resultado


def financieros_por_bolsa(
    importe_mensual: Decimal | None, bolsas_por_mes: Decimal | None
) -> Decimal | None:
    """Gastos financieros por bolsa: importe mensual / capacidad normal. None si falta algo."""
    if importe_mensual is None or bolsas_por_mes is None:
        return None
    if importe_mensual < 0:
        raise ValueError("un gasto financiero mensual no puede ser negativo")
    if bolsas_por_mes <= 0:
        raise ValueError("la capacidad normal debe ser positiva")
    return (importe_mensual / bolsas_por_mes).quantize(CENTAVO, rounding=ROUND_HALF_UP)


def bolsas_buenas_por_hora(
    maquina: str,
    bolsas: int,
    produccion: ParametrosManoObraRepository,
    calidad: ParametrosCosteoRepository,
) -> Decimal:
    tasa = (
        produccion.velocidad_ideal_por_hora(maquina)
        * produccion.disponibilidad(maquina)
        * produccion.performance(maquina)
        * calidad.calidad(bolsas)
    )
    if tasa <= 0:
        raise ValueError(f"la máquina {maquina!r} no produce bolsas buenas por hora")
    return tasa


def _por_bolsa(
    costo_hora: Decimal,
    maquina: str,
    bolsas: int,
    produccion: ParametrosManoObraRepository,
    calidad: ParametrosCosteoRepository,
) -> Decimal:
    if bolsas <= 0:
        raise ValueError(f"la tirada debe tener bolsas: {bolsas}")
    tasa = bolsas_buenas_por_hora(maquina, bolsas, produccion, calidad)
    preparacion = produccion.horas_de_preparacion(maquina) / bolsas
    return costo_hora * (preparacion + 1 / tasa)


def mano_de_obra_variable(
    maquina: str,
    bolsas: int,
    produccion: ParametrosManoObraRepository,
    calidad: ParametrosCosteoRepository,
) -> Decimal:
    """Mano de obra variable por bolsa buena: entra al costo marginal."""
    return _por_bolsa(produccion.costo_hora_variable(maquina), maquina, bolsas, produccion, calidad)


def mano_de_obra_fija_absorbida(
    maquina: str,
    bolsas: int,
    produccion: ParametrosManoObraRepository,
    calidad: ParametrosCosteoRepository,
) -> Decimal:
    """Mano de obra fija absorbida por bolsa buena: costo estándar, solo informativo."""
    return _por_bolsa(produccion.costo_hora_fijo(maquina), maquina, bolsas, produccion, calidad)


@dataclass(frozen=True, slots=True)
class CostoPorBolsa:
    """Costo de una bolsa buena, por componente, ya redondeado."""

    papel: Decimal
    pegamento: Decimal
    mano_de_obra_variable: Decimal
    costo_variable: Decimal
    mano_de_obra_fija_absorbida: Decimal
    costo_estandar: Decimal


def superficie_cm2(formato: FormatoBolsa, ancho_bobina_cm: Decimal) -> Decimal:
    """Superficie de papel de una bolsa: ancho de bobina por cutoff."""
    return ancho_bobina_cm * cutoff_cm(formato)


def peso_teorico_g(formato: FormatoBolsa, ancho_bobina_cm: Decimal) -> Decimal:
    """Peso de papel de una bolsa sin merma: superficie por gramaje."""
    return superficie_cm2(formato, ancho_bobina_cm) / _CM2_POR_M2 * formato.gramaje


def papel_comprado_g(formato: FormatoBolsa, ancho_bobina_cm: Decimal, calidad: Decimal) -> Decimal:
    """Papel a comprar por bolsa buena: peso teórico dividido por Q."""
    if not 0 < calidad <= 1:
        raise ValueError(f"calidad fuera de (0, 1]: {calidad}")
    return peso_teorico_g(formato, ancho_bobina_cm) / calidad


def costo_papel(
    formato: FormatoBolsa,
    parametros: ParametrosCosteoRepository,
    bolsas: int,
    limites: LimitesMaquina,
    ancho_bobina_cm: Decimal | None = None,
) -> Decimal:
    """Costo del papel por bolsa buena de una tirada de `bolsas` (define Q).

    Sin ancho de bobina explícito usa la solapa por defecto.
    """
    if ancho_bobina_cm is None:
        ancho_bobina_cm = ancho_de_bobina_cm(formato, parametros.solapa_cm(), limites)
    gramos = papel_comprado_g(formato, ancho_bobina_cm, parametros.calidad(bolsas))
    return gramos / _G_POR_KG * parametros.precio_del_kilo_de_papel(formato.color)


def superficie_encolada_cm2(formato: FormatoBolsa, aplicacion: str, solapa_cm: Decimal) -> Decimal:
    if aplicacion == SOLAPA:
        return cutoff_cm(formato) * solapa_cm
    if aplicacion == FONDO:
        return formato.ancho_cm * formato.fuelle_cm
    raise ValueError(f"aplicación de pegamento desconocida: {aplicacion!r}")


def gramos_de_pegamento(
    formato: FormatoBolsa,
    aplicacion: str,
    solapa_cm: Decimal,
    parametros: ParametrosPegamentoRepository,
) -> Decimal:
    superficie = superficie_encolada_cm2(formato, aplicacion, solapa_cm)
    return superficie / _CM2_POR_M2 * parametros.cobertura_g_m2(aplicacion)


def costo_pegamento(
    formato: FormatoBolsa, solapa_cm: Decimal, parametros: ParametrosPegamentoRepository
) -> Decimal:
    """Costo del pegamento por bolsa: solapa más fondo."""
    total = Decimal(0)
    for aplicacion in (SOLAPA, FONDO):
        gramos = gramos_de_pegamento(formato, aplicacion, solapa_cm, parametros)
        total += gramos / _G_POR_KG * parametros.precio_del_kilo_de_pegamento(aplicacion)
    return total


class Costeador:
    def __init__(self, parametros: ParametrosCosteadorRepository, limites: LimitesMaquina) -> None:
        self._p = parametros
        self._limites = limites

    def costear(self, formato: FormatoBolsa, maquina: str, bolsas: int) -> CostoPorBolsa:
        motivos = motivos_de_rechazo(formato, self._limites)
        if motivos:
            raise ValueError("formato no presupuestable: " + "; ".join(motivos))
        solapa = self._p.solapa_cm()
        bobina = ancho_de_bobina_cm(formato, solapa, self._limites)
        if bobina > self._p.ancho_maximo_de_bobina_cm():
            raise ValueError(f"ancho de bobina {bobina} cm supera el máximo de la máquina")
        papel = costo_papel(formato, self._p, bolsas, self._limites, bobina)
        pegamento = costo_pegamento(formato, solapa, self._p)
        variable_mo = mano_de_obra_variable(maquina, bolsas, self._p, self._p)
        fija = mano_de_obra_fija_absorbida(maquina, bolsas, self._p, self._p)
        variable = papel + pegamento + variable_mo
        return CostoPorBolsa(
            papel=redondear_dinero(papel),
            pegamento=redondear_dinero(pegamento),
            mano_de_obra_variable=redondear_dinero(variable_mo),
            costo_variable=redondear_dinero(variable),
            mano_de_obra_fija_absorbida=redondear_dinero(fija),
            costo_estandar=redondear_dinero(variable + fija),
        )


def capacidad_de_ruta(
    ruta: Ruta, capacidades: Mapping[str, CapacidadNormal | None]
) -> CapacidadDeRuta | None:
    """Capacidad de la ruta = la menor de sus etapas. None si falta alguna."""
    mas_lenta: tuple[str, CapacidadNormal] | None = None
    versiones: list[str] = []
    for etapa in ruta.etapas:
        cap = capacidades.get(etapa.nombre)
        if cap is None:
            return None
        versiones.append(cap.version)
        if mas_lenta is None or cap.bolsas_por_mes < mas_lenta[1].bolsas_por_mes:
            mas_lenta = (etapa.nombre, cap)
    assert mas_lenta is not None  # una ruta tiene al menos una etapa
    return CapacidadDeRuta(
        bolsas_por_mes=mas_lenta[1].bolsas_por_mes,
        cuello_de_botella=mas_lenta[0],
        versiones=tuple(versiones),
    )


def costo_de_ruta(ruta: Ruta, costos_por_etapa: Mapping[str, Decimal | None]) -> Decimal | None:
    """Suma el costo por bolsa de las etapas. Si falta alguno, devuelve None (pendiente)."""
    total = Decimal(0)
    for etapa in ruta.etapas:
        costo = costos_por_etapa.get(etapa.nombre)
        if costo is None:
            return None
        total += costo
    return total


def costo_de_variante(
    sufijo: str,
    *,
    costo_manijas: Decimal | None,
    costo_impresion: Decimal | None,
) -> Decimal | None:
    if len(sufijo) != 3 or sufijo[0] not in "CS" or sufijo[1] != "M" or sufijo[2] not in "LI":
        raise ValueError(f"sufijo de variante inválido: {sufijo!r}")
    total = CERO
    if sufijo[0] == "C":
        if costo_manijas is None:
            return None
        total += costo_manijas
    if sufijo[2] == "I":
        if costo_impresion is None:
            return None
        total += costo_impresion
    return total
