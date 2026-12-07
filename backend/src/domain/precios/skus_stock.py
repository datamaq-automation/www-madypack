# SPDX-License-Identifier: AGPL-3.0-or-later
"""SKU de la hoja STOCK (solo códigos de producto, sin stock ni clientes). Fuente: xubio-api.

Son la tabla de productos de la lista v2. El precio de cada uno depende de su gramaje y de su
modelo; ese mapeo está pendiente (ver docs/sku-y-gramaje.md), así que hoy ningún SKU tiene precio.
«120840» no está en la hoja: queda fuera hasta confirmarlo con el dueño.
"""

SKUS_STOCK: tuple[str, ...] = (
    "120819B080SML",
    "120819M100SML",
    "120826B080SML",
    "120826M100SML",
    "120841B080SML",
    "120841M100SML",
    "161024M100SML",
    "221020M100SML",
    "221030B100SML",
    "221030M100SML",
    "221041B100SML",
    "221041M100SML",
    "221230M100SML",
    "221241M100SML",
    "261236B100SML",
    "261236M100SML",
    "261241M100SML",
    "281236M100SML",
    "281241M080SML",
    "281638B100SML",
    "281638M080SML",
    "281638M100SML",
    "301232B100SML",
    "301232M100SML",
    "301241B100SML",
    "301241M080SML",
    "301241M100SML",
    "301643M100SML",
)
