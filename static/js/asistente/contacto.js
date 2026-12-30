// SPDX-License-Identifier: AGPL-3.0-or-later
/* Mini-formulario de contacto dentro de MadyBot (#340, Opción A). */

const CLAVES_ATRIBUCION = [
  'utm_source',
  'utm_medium',
  'utm_campaign',
  'utm_term',
  'utm_content',
  'gclid',
];

const OBLIGATORIOS = ['nombre', 'email', 'celular'];

export function atribucionDesdeUrl(loc) {
  const salida = {};
  if (!loc || !loc.search) return salida;
  try {
    const params = new URLSearchParams(loc.search);
    for (const clave of CLAVES_ATRIBUCION) {
      const val = (params.get(clave) || '').trim();
      if (val) salida[clave] = val;
    }
  } catch {
    return {};
  }
  return salida;
}

export function renderizarFormularioContacto(doc, contenedor, alEnviar) {
  const form = doc.createElement('form');
  form.className = 'mp-asistente__contacto';

  const campos = [
    { name: 'nombre', rotulo: 'Nombre y apellido', type: 'text', autocomplete: 'name', placeholder: 'Nombre y apellido *', required: true, max: 120 },
    { name: 'email', rotulo: 'Email', type: 'email', autocomplete: 'email', placeholder: 'Email *', required: true, max: 160 },
    { name: 'celular', rotulo: 'Celular / WhatsApp', type: 'tel', autocomplete: 'tel', placeholder: 'Celular / WhatsApp *', required: true, max: 40 },
    { name: 'empresa', rotulo: 'Empresa (opcional)', type: 'text', autocomplete: 'organization', placeholder: 'Empresa (opcional)', required: false, max: 120 },
  ];
  const inputs = {};
  for (const cfg of campos) {
    const id = 'mp-contacto-' + cfg.name;
    const etiqueta = doc.createElement('label');
    etiqueta.className = 'mp-sr-only';
    etiqueta.htmlFor = id;
    etiqueta.textContent = cfg.rotulo;
    form.appendChild(etiqueta);
    const inp = doc.createElement('input');
    inp.id = id;
    inp.type = cfg.type;
    inp.name = cfg.name;
    inp.autocomplete = cfg.autocomplete;
    inp.placeholder = cfg.placeholder;
    inp.maxLength = cfg.max;
    inp.required = cfg.required;
    inputs[cfg.name] = inp;
    form.appendChild(inp);
  }

  // role="alert" anuncia el error al lector de pantalla; aria-invalid marca los campos con error.
  const err = doc.createElement('p');
  err.className = 'mp-asistente__contacto-error';
  err.setAttribute('role', 'alert');
  err.hidden = true;
  form.appendChild(err);

  const btn = doc.createElement('button');
  btn.type = 'submit';
  btn.className = 'mp-btn mp-btn--primary';
  btn.textContent = 'Ver valor estimado';
  form.appendChild(btn);

  form.addEventListener('submit', async (evento) => {
    evento.preventDefault();
    err.hidden = true;
    const datos = {
      nombre: inputs.nombre.value.trim(),
      email: inputs.email.value.trim(),
      celular: inputs.celular.value.trim(),
      empresa: inputs.empresa.value.trim(),
    };
    const vacios = OBLIGATORIOS.filter((c) => !datos[c]);
    for (const c of OBLIGATORIOS) {
      inputs[c].setAttribute('aria-invalid', vacios.includes(c) ? 'true' : 'false');
    }
    if (vacios.length) {
      err.textContent = 'Completá nombre, email y celular.';
      err.hidden = false;
      inputs[vacios[0]].focus();
      return;
    }
    let destino = null;
    btn.disabled = true;
    try {
      const res = await alEnviar(datos);
      if (res && res.error) {
        err.textContent = 'Revisá los datos ingresados e intentá de nuevo.';
        err.hidden = false;
        /* El servidor dice qué campos rechazó: se marcan y el foco va al primero. */
        const rechazados = OBLIGATORIOS.filter((c) => (res.errores || []).includes(c));
        for (const c of rechazados) inputs[c].setAttribute('aria-invalid', 'true');
        destino = rechazados.length ? inputs[rechazados[0]] : btn;
      }
    } finally {
      btn.disabled = false;
      if (destino) destino.focus();
    }
  });

  contenedor.appendChild(form);
  if (typeof inputs.nombre.focus === 'function') inputs.nombre.focus();
  return form;
}

/* Aviso de privacidad del panel, antes de escribir. El servidor manda el texto solo si corresponde. */
export async function mostrarAviso(doc, panel, antesDe, campo) {
  try {
    const cfg = await (await globalThis.fetch('/api/configuracion', { headers: { Accept: 'application/json' } })).json();
    if (!cfg.aviso_chat) return;
    const aviso = doc.createElement('p');
    aviso.id = 'mp-asistente-aviso';
    aviso.className = 'mp-asistente__aviso';
    aviso.textContent = cfg.aviso_chat + ' ';
    const enlace = doc.createElement('a');
    enlace.href = 'politica-de-privacidad.html';
    enlace.target = '_blank';
    enlace.rel = 'noopener';
    enlace.textContent = 'Política de privacidad';
    aviso.appendChild(enlace);
    panel.insertBefore(aviso, antesDe);
    campo.setAttribute('aria-describedby', aviso.id);
  } catch { /* sin configuración no hay aviso que mostrar */ }
}
