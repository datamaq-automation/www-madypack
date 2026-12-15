// SPDX-License-Identifier: AGPL-3.0-or-later
/* Reglas puras del dominio de opiniones/reseñas (sin DOM ni red). */

export function normalizarEstrellas(valor) {
  return Math.max(0, Math.min(5, Math.round(Number(valor) || 0)));
}

export function filtrarResenasValidas(datos, maximo = 3) {
  const lista = datos && Array.isArray(datos.resenas) ? datos.resenas : [];
  return lista.filter((r) => r && r.texto && r.autor).slice(0, maximo);
}

export function formatearResumen(promedio, total) {
  if (!promedio || !total) return null;
  const prom = Number(promedio).toLocaleString('es-AR', {
    minimumFractionDigits: 1,
    maximumFractionDigits: 1,
  });
  const cant = Number(total).toLocaleString('es-AR');
  return `${prom} de 5 estrellas · ${cant} reseñas en Google`;
}

export function esUrlSegura(url) {
  return Boolean(url && /^https:\/\//.test(url));
}
