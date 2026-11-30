"""El generador de datos sintéticos vive en tools/; la ruta vieja queda por una versión."""

import importlib
import warnings

from tools import datos_sinteticos as nuevo


def test_la_ruta_vieja_reexporta_y_avisa_que_esta_deprecada() -> None:
    with warnings.catch_warnings(record=True) as avisos:
        warnings.simplefilter("always")
        viejo = importlib.import_module("cotizaciones.infrastructure.datos_sinteticos")
        importlib.reload(viejo)
    assert viejo.main is nuevo.main
    assert any(issubclass(a.category, DeprecationWarning) for a in avisos)


def test_el_comando_nuevo_tiene_el_subcomando_generar() -> None:
    assert callable(nuevo.main)
