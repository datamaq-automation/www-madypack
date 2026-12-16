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
    { name: 'nombre', type: 'text', placeholder: 'Nombre y apellido *', required: true, max: 120 },
    { name: 'email', type: 'email', placeholder: 'Email *', required: true, max: 160 },
    { name: 'celular', type: 'tel', placeholder: 'Celular / WhatsApp *', required: true, max: 40 },
    { name: 'empresa', type: 'text', placeholder: 'Empresa (opcional)', required: false, max: 120 },
  ];
  const inputs = {};
  for (const cfg of campos) {
    const inp = doc.createElement('input');
    inp.type = cfg.type;
    inp.name = cfg.name;
    inp.placeholder = cfg.placeholder;
    inp.maxLength = cfg.max;
    inp.required = cfg.required;
    inputs[cfg.name] = inp;
    form.appendChild(inp);
  }

  const err = doc.createElement('p');
  err.className = 'mp-asistente__contacto-error';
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
    if (!datos.nombre || !datos.email || !datos.celular) {
      err.textContent = 'Completá nombre, email y celular.';
      err.hidden = false;
      return;
    }
    btn.disabled = true;
    try {
      const res = await alEnviar(datos);
      if (res && res.error) {
        err.textContent = 'Revisá los datos ingresados e intentá de nuevo.';
        err.hidden = false;
      }
    } finally {
      btn.disabled = false;
    }
  });

  contenedor.appendChild(form);
  if (typeof inputs.nombre.focus === 'function') inputs.nombre.focus();
  return form;
}
