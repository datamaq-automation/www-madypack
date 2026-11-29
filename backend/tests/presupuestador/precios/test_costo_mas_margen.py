"""Política costo + margen y generador de la lista de 80 precios. Valores ficticios."""

import json
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
import yaml

from catalogo.valores import Cantidad, Combinacion, todas_las_combinaciones
from presupuestador.composicion import precios_desde_archivo, precios_desde_entorno
from presupuestador.costeo.adaptadores.parametros_yaml import ParametrosInvalidos
from presupuestador.generar_lista_precios import combinacion_de_nombre, completar_lista, main
from presupuestador.precios.adaptadores.parametros_precios import ParametrosDePrecios
from presupuestador.precios.aplicacion.precios_costo_mas_margen import PreciosCostoMasMargen
from presupuestador.precios.dominio.politica import precio_con_margen

from ..costeo.test_costo_de_combinacion import DATOS

MARGEN = "0.4321"
PARAMETROS: dict[str, Any] = {
    **DATOS,
    "precios": {"margen": MARGEN, "cantidad_de_referencia": 1000},
}


class CostosFijos:
    def __init__(self, costo: Decimal | None) -> None:
        self._costo = costo

    def costo_variable(self, combinacion: Combinacion, bolsas: int) -> Decimal | None:
        return self._costo

    def costo_completo(self, combinacion: Combinacion, bolsas: int) -> Decimal | None:
        return self._costo


def _nombre(c: Combinacion) -> str:
    return f"Bolsa de papel {c.papel}, {c.manija.lower()}, {c.medida.texto}, {c.logo.lower()}"


def _plantilla(orden: list[Combinacion] | None = None) -> dict[str, Any]:
    combinaciones = orden or list(todas_las_combinaciones())
    productos = [
        {
            "id": 91000 + i,
            "codigo": f"BOLSA-{i:03d}",
            "nombre": _nombre(c),
            "precio": None,
            "estado": "PENDIENTE",
        }
        for i, c in enumerate(combinaciones, 1)
    ]
    return {"simulado": True, "version": 1, "productos": productos}


def _archivo(tmp_path: Path, datos: dict[str, Any] = PARAMETROS) -> Path:
    ruta = tmp_path / "parametros-costos.yaml"
    ruta.write_text(yaml.safe_dump(datos, allow_unicode=True), encoding="utf-8")
    ruta.chmod(0o600)
    return ruta


def test_precio_es_costo_por_uno_mas_margen_con_centavos() -> None:
    assert precio_con_margen(Decimal("10"), Decimal("0.30")) == Decimal("13.00")
    assert precio_con_margen(Decimal("0.3726"), Decimal("0.4321")) == Decimal("0.53")


@pytest.mark.parametrize(("costo", "margen"), [("0", "0.3"), ("-1", "0.3"), ("5", "-0.1")])
def test_costo_o_margen_invalidos_se_rechazan(costo: str, margen: str) -> None:
    with pytest.raises(ValueError):
        precio_con_margen(Decimal(costo), Decimal(margen))


def test_la_fuente_usa_la_cantidad_de_la_linea_y_none_si_no_hay_costo() -> None:
    c = next(iter(todas_las_combinaciones()))
    assert PreciosCostoMasMargen(CostosFijos(Decimal(10)), Decimal("0.5"), 1000).precio_unitario(
        c, Cantidad(2000)
    ) == Decimal("15.00")
    assert (
        PreciosCostoMasMargen(CostosFijos(None), Decimal("0.5"), 1000).precio_unitario(
            c, Cantidad(2000)
        )
        is None
    )


def test_la_lista_cubre_las_80_combinaciones_con_la_cantidad_de_referencia(tmp_path: Path) -> None:
    lista = precios_desde_archivo(_archivo(tmp_path)).lista_de_precios()
    assert len(lista) == 80 and all(p is not None and p > 0 for p in lista.values())


def test_el_generador_mapea_por_codigo_sin_depender_del_orden(tmp_path: Path) -> None:
    lista = precios_desde_archivo(_archivo(tmp_path)).lista_de_precios()
    revuelto = list(reversed(list(todas_las_combinaciones())))
    salida = completar_lista(_plantilla(revuelto), lista)
    primero = salida["productos"][0]
    assert primero["codigo"] == "BOLSA-001"
    assert primero["precio"] == float(lista[combinacion_de_nombre(primero["nombre"])] or 0)
    assert salida["version"] == 2 and all(p["estado"] == "CARGADO" for p in salida["productos"])


def test_la_salida_no_trae_costos_ni_margen(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    plantilla = tmp_path / "plantilla.json"
    plantilla.write_text(json.dumps(_plantilla()), encoding="utf-8")
    salida = tmp_path / "salida.json"
    monkeypatch.setenv("PARAMETROS_COSTOS_RUTA", str(_archivo(tmp_path)))
    assert main(["--plantilla", str(plantilla), "--salida", str(salida)]) == 0
    texto = salida.read_text(encoding="utf-8")
    for prohibido in (MARGEN, "margen", "costo", "precio_del_kilo", "gramaje"):
        assert prohibido not in texto
    assert set(json.loads(texto)["productos"][0]) == {"id", "codigo", "nombre", "precio", "estado"}


def test_sin_el_archivo_el_generador_falla_sin_escribir(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("PARAMETROS_COSTOS_RUTA", raising=False)
    salida = tmp_path / "salida.json"
    assert main(["--plantilla", str(tmp_path / "p.json"), "--salida", str(salida)]) == 2
    assert "PARAMETROS_COSTOS_RUTA" in capsys.readouterr().err and not salida.exists()
    with pytest.raises(ParametrosInvalidos):
        precios_desde_entorno({})


@pytest.mark.parametrize(
    "precios",
    [
        {"margen": "PENDIENTE", "cantidad_de_referencia": 1000},
        {"margen": "11", "cantidad_de_referencia": 1000},
        {"margen": "0.3", "cantidad_de_referencia": 999},
        {"margen": "0.3"},
    ],
)
def test_los_parametros_de_precios_invalidos_se_rechazan_sin_repetir_el_valor(
    precios: dict[str, Any],
) -> None:
    with pytest.raises(ValueError) as error:
        ParametrosDePrecios.desde_mapa({"precios": precios})
    assert "PENDIENTE" not in str(error.value) or "margen" in str(error.value)
    assert "11" not in str(error.value) and "999" not in str(error.value)
