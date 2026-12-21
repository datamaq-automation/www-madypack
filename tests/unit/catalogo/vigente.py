# SPDX-License-Identifier: AGPL-3.0-or-later
# tests/unit/catalogo/vigente.py
"""El catálogo vigente (data/catalogo.yaml) para los tests, con un nombre por opción."""

from src.adapters.catalogo.gateways.yaml_catalogo import YamlCatalogoGateway

CATALOGO = YamlCatalogoGateway().cargar()
LIMITES = CATALOGO.limites
MEDIDAS = CATALOGO.medidas
PAPELES = CATALOGO.papeles
MANIJAS = CATALOGO.manijas
LOGOS = CATALOGO.logos
MAX_BOLSAS = CATALOGO.max_bolsas
CANTIDAD_MINIMA = CATALOGO.cantidad_minima
