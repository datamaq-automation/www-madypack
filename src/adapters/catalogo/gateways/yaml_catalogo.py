# SPDX-License-Identifier: AGPL-3.0-or-later
# src/adapters/catalogo/gateways/yaml_catalogo.py
"""Catálogo del negocio desde `data/catalogo.yaml`, validado con un esquema estricto al cargarse."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path
from typing import Annotated, Any, Final, Self

import yaml
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, PositiveInt, model_validator
from src.domain.compartido.value_objects import Catalogo, LimitesMaquina

RUTA_POR_DEFECTO: Final = Path(__file__).resolve().parents[4] / "data" / "catalogo.yaml"


def _sin_repetidos[T](valores: tuple[T, ...]) -> tuple[T, ...]:
    if len(set(valores)) != len(valores):
        raise ValueError("hay valores repetidos")
    return valores


_Medida = Annotated[str, Field(pattern=r"^\d+(,\d+)? x \d+ x \d+ cm$")]
_Texto = Annotated[str, Field(min_length=1)]
# YAML entrega listas y enteros: se aceptan para tuplas y decimales; el resto es estricto.
_Centimetros = Annotated[Decimal, Field(gt=0, strict=False)]
type _Lista[T] = Annotated[
    tuple[T, ...], Field(min_length=1, strict=False), AfterValidator(_sin_repetidos)
]
# Dos opciones, en orden: el asistente toma de acá marrón/blanco y con/sin.
type _Par = Annotated[tuple[_Texto, _Texto], Field(strict=False), AfterValidator(_sin_repetidos)]


class _Esquema(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class _EsquemaLimites(_Esquema):
    anchos_mm: _Lista[PositiveInt]
    fuelle_minimo_mm: PositiveInt
    fuelle_maximo_mm: PositiveInt
    cutoff_maximo_cm: _Centimetros
    gramajes: _Lista[PositiveInt]
    colores: _Lista[_Texto]
    solapa_minima_cm: _Centimetros
    solapa_maxima_cm: _Centimetros

    @model_validator(mode="after")
    def _rangos(self) -> Self:
        if self.fuelle_minimo_mm > self.fuelle_maximo_mm:
            raise ValueError("fuelle_minimo_mm supera a fuelle_maximo_mm")
        if self.solapa_minima_cm > self.solapa_maxima_cm:
            raise ValueError("solapa_minima_cm supera a solapa_maxima_cm")
        return self


class _EsquemaCatalogo(_Esquema):
    medidas: _Lista[_Medida]
    textos_anteriores: dict[_Medida, _Medida]
    papeles: _Par
    manijas: _Par
    logos: _Par
    max_bolsas: PositiveInt
    cantidad_minima: PositiveInt
    limites_maquina: _EsquemaLimites

    @model_validator(mode="after")
    def _textos_anteriores(self) -> Self:
        if not set(self.textos_anteriores.values()) <= set(self.medidas):
            raise ValueError("textos_anteriores lleva a una medida que no está en el catálogo")
        if set(self.textos_anteriores) & set(self.medidas):
            raise ValueError("textos_anteriores repite una medida vigente")
        return self


class YamlCatalogoGateway:
    """Implementa `CatalogoGateway`. Un archivo ausente o que no cumple el esquema es error."""

    def __init__(self, ruta: Path = RUTA_POR_DEFECTO) -> None:
        self._ruta = ruta

    def cargar(self) -> Catalogo:
        datos: Any = yaml.safe_load(self._ruta.read_text(encoding="utf-8"))
        campos = dict(_EsquemaCatalogo.model_validate(datos))
        limites: _EsquemaLimites = campos.pop("limites_maquina")
        return Catalogo(**campos, limites=LimitesMaquina(**dict(limites)))
