// Reglas del script en línea de index.html ANTES del refactor #76/#426 (commit 35263dc^), como
// referencia: el módulo nuevo tiene que dar lo mismo. Lo ejecuta test_formulario_js.py con Node.
import { writeFileSync } from 'node:fs';
import * as f from './formulario.js';
var MESSAGES = {
  nombre: { valueMissing: 'Ingresá tu nombre y apellido.' },
  email: { valueMissing: 'Ingresá tu email.', typeMismatch: 'Revisá el email: parece incompleto (ej: nombre@empresa.com).' },
  cantidad: { valueMissing: 'Ingresá la cantidad.', rangeUnderflow: 'Ingresá una cantidad mayor a 0.', stepMismatch: 'Ingresá un número entero.', badInput: 'Ingresá solo números.' }
};
function fmt(n) { return n.toLocaleString('es-AR'); }
function kind(input) { var m = input.name.match(/\[(\w+)\]$/); return m ? m[1] : input.name; }
function fieldError(input) {
  var v = input.validity, m = MESSAGES[kind(input)] || {};
  if (input.name === 'celular' && input.value.trim() && input.value.replace(/\D/g, '').length < 8) return 'Revisá el número: debe tener al menos 8 dígitos.';
  if (v.valid) return '';
  for (var k in m) if (v[k]) return m[k];
  return 'Revisá este campo.';
}
const MIN_TOTAL = 1000;
const nombres = ['nombre', 'email', 'celular', 'empresa', 'lineas[0][cantidad]', 'bolsas[2][cantidad]', 'otro'];
const valores = ['', '  ', 'x', '1234567', '12345678', '+54 9 11 1234-5678'];
const banderas = ['valid', 'valueMissing', 'typeMismatch', 'rangeUnderflow', 'stepMismatch', 'badInput', 'patternMismatch'];
let n = 0; const fallas = [];
for (const name of nombres) for (const value of valores) for (const b of banderas) {
  const validity = { valid: false, valueMissing: false, typeMismatch: false, rangeUnderflow: false,
    stepMismatch: false, badInput: false, patternMismatch: false };
  validity[b] = true;
  const campo = { name, value, validity };
  n++;
  if (fieldError(campo) !== f.mensajeDeCampo(campo)) fallas.push(['campo', name, value, b]);
}
for (const total of [0, 1, 300, 999, 1000, 1001, 1500, 12345, 1000000]) {
  n++;
  let txt = 'Total: ' + fmt(total) + ' unidades';
  if (total < MIN_TOTAL) txt += '. El pedido mínimo es de 1.000 unidades en total.';
  if (txt !== f.textoDelTotal(total, MIN_TOTAL)) fallas.push(['total', total]);
  if ((total < MIN_TOTAL) !== f.esTotalBajo(total, MIN_TOTAL)) fallas.push(['bajo', total]);
  const enlace = 'https://wa.me/5491100000000';
  const viejo = 'El pedido mínimo es de 1.000 unidades en total (ahora suma ' + fmt(total) + '). ' +
    'Para pedidos más chicos, escribinos por ' +
    '<a href="' + enlace + '" target="_blank" rel="noopener">WhatsApp</a>.';
  if (viejo !== f.textoMinimo(total, MIN_TOTAL, enlace)) fallas.push(['minimo', total]);
}
writeFileSync(process.argv[2], JSON.stringify({ n, fallas }));
