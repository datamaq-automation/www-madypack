// SPDX-License-Identifier: AGPL-3.0-or-later
/* Depuración controlada. Escribe en la consola solo si la página tiene ?probar-medicion=1 o si
 * localStorage tiene mp-debug=1. En uso normal no hace nada. Prefijo fijo: [madypack].
 *
 * REGLA (no negociable): nunca se escriben nombres, correos, celulares, empresas ni valores de campos.
 * El filtro de abajo deja pasar solo las claves de DETALLES_PERMITIDOS, con textos cortos (sin "@"),
 * números, booleanos o listas de textos. Cualquier otro dato se descarta en silencio.
 * Ver docs/medicion-gtm.md, sección de depuración. Este es el único archivo que puede usar console. */

export const PREFIJO = '[madypack]';

const DETALLES_PERMITIDOS = new Set([
  'motivo', 'evento', 'campo', 'campos', 'codigo', 'ok', 'errores', 'unidades', 'cantidad_items',
  'tiene_precio', 'form_name', 'transaction_id', 'value', 'currency', 'content_name', 'file_name',
  'ubicacion', 'tipos_de_bolsa', 'id_transaccion', 'valor_estimado',
]);

const MAX_TEXTO = 80;
const MAX_LISTA = 10;

function limpiarTexto(valor) {
  if (typeof valor !== 'string') return null;
  if (valor.includes('@')) return null; /* un correo nunca sale por la depuración */
  return valor.slice(0, MAX_TEXTO);
}

function limpiarValor(valor) {
  if (typeof valor === 'number' || typeof valor === 'boolean') return valor;
  if (typeof valor === 'string') return limpiarTexto(valor);
  if (Array.isArray(valor)) {
    return valor.map(limpiarTexto).filter((v) => v !== null).slice(0, MAX_LISTA);
  }
  return null;
}

/* Solo las claves permitidas y con valores de tipo seguro. Nunca se lanza un error por esto. */
export function limpiarDetalle(detalle) {
  const salida = {};
  if (!detalle || typeof detalle !== 'object') return salida;
  for (const clave of Object.keys(detalle)) {
    if (!DETALLES_PERMITIDOS.has(clave)) continue;
    const valor = limpiarValor(detalle[clave]);
    if (valor !== null && valor !== undefined) salida[clave] = valor;
  }
  return salida;
}

/* Activa si la URL trae ?probar-medicion=1 o si el almacenamiento tiene mp-debug=1. Sin acceso al almacenamiento, no. */
export function depuracionActiva(busqueda, almacen) {
  if (/[?&]probar-medicion=1\b/.test(busqueda || '')) return true;
  try {
    return Boolean(almacen) && almacen.getItem('mp-debug') === '1';
  } catch {
    return false;
  }
}

/* Crea mpDebug(etapa, detalle). La etapa pasa a minúsculas y se limpia a letras y guiones bajos. Nunca lanza errores. */
export function crearDepuracion({ busqueda, almacen, consola }) {
  const activa = depuracionActiva(busqueda, almacen);
  return function mpDebug(etapa, detalle) {
    if (!activa) return;
    try {
      const nombre = String(etapa).toLowerCase().replace(/[^a-z_]/g, '').slice(0, 40);
      consola.info(PREFIJO + ' ' + nombre + ' ' + JSON.stringify(limpiarDetalle(detalle)));
    } catch {
      /* la depuración nunca rompe la página */
    }
  };
}
