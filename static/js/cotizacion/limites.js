// SPDX-License-Identifier: AGPL-3.0-or-later
/* Límites del pedido. Salen de data/catalogo.yaml: el sitio los escribe en la página, en el bloque
 * <script type="application/json" id="config">, y acá solo se leen. */

export function leerLimites(doc) {
  const config = JSON.parse(doc.getElementById('config').textContent);
  return { maxBolsas: config.max_bolsas, cantidadMinima: config.cantidad_minima };
}
