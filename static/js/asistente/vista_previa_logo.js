// SPDX-License-Identifier: AGPL-3.0-or-later
/* Vista previa flexográfica de logos en memoria (cuando el cliente elige "Con logo"). */

export function base64ABlobPng(base64) {
  const binario = globalThis.atob(base64);
  const bytes = new Uint8Array(binario.length);
  for (let i = 0; i < binario.length; i += 1) bytes[i] = binario.charCodeAt(i);
  return new globalThis.Blob([bytes], { type: 'image/png' });
}

export function renderizarVistaPreviaLogo(doc, contenedor, { alResultado }) {
  const caja = doc.createElement('div');
  caja.className = 'mp-asistente__logo-flexo';

  const titulo = doc.createElement('p');
  titulo.className = 'mp-asistente__logo-titulo';
  titulo.textContent = 'Vista previa flexográfica (en memoria)';
  caja.appendChild(titulo);

  const archivo = doc.createElement('input');
  archivo.type = 'file';
  archivo.accept = 'image/*,.svg,.pdf,application/pdf,image/svg+xml';
  archivo.setAttribute('aria-label', 'Subir logo para vista previa flexográfica');
  caja.appendChild(archivo);

  const selColores = doc.createElement('select');
  selColores.setAttribute('aria-label', 'Cantidad de colores de tinta');
  for (const [val, txt] of [['1', '1 color'], ['2', '2 colores']]) {
    const opt = doc.createElement('option');
    opt.value = val;
    opt.textContent = txt;
    selColores.appendChild(opt);
  }
  caja.appendChild(selColores);

  const selLpi = doc.createElement('select');
  selLpi.setAttribute('aria-label', 'Lineatura LPI');
  for (const lpi of [45, 55, 65, 85]) {
    const opt = doc.createElement('option');
    opt.value = String(lpi);
    opt.textContent = lpi + ' LPI';
    if (lpi === 65) opt.selected = true;
    selLpi.appendChild(opt);
  }
  caja.appendChild(selLpi);

  const selTinta1 = doc.createElement('select');
  selTinta1.setAttribute('aria-label', 'Tinta principal');
  for (const [id, nombre] of [['negro', 'Negro'], ['azul', 'Azul reflejo'], ['rojo', 'Rojo'], ['verde', 'Verde'], ['naranja', 'Naranja'], ['blanco', 'Blanco']]) {
    const opt = doc.createElement('option');
    opt.value = id;
    opt.textContent = nombre;
    selTinta1.appendChild(opt);
  }
  caja.appendChild(selTinta1);

  const selPapel = doc.createElement('select');
  selPapel.setAttribute('aria-label', 'Tipo de papel');
  for (const p of ['Kraft marrón', 'Kraft blanco']) {
    const opt = doc.createElement('option');
    opt.value = p;
    opt.textContent = p;
    selPapel.appendChild(opt);
  }
  caja.appendChild(selPapel);

  const btn = doc.createElement('button');
  btn.type = 'button';
  btn.className = 'mp-asistente__opcion';
  btn.textContent = 'Ver vista previa flexográfica';
  caja.appendChild(btn);

  const estado = doc.createElement('p');
  estado.className = 'mp-asistente__contacto-error';
  estado.setAttribute('role', 'alert');
  estado.hidden = true;
  caja.appendChild(estado);

  let urlActiva = null;
  btn.addEventListener('click', async () => {
    const fichero = archivo.files && archivo.files[0];
    if (!fichero) {
      estado.textContent = 'Elegí primero un archivo de imagen, SVG o PDF.';
      estado.hidden = false;
      return;
    }
    estado.hidden = true;
    btn.disabled = true;
    try {
      const form = new globalThis.FormData();
      form.append('archivo', fichero);
      form.append('colores', selColores.value);
      form.append('lpi', selLpi.value);
      form.append('tintas', selColores.value === '2' ? selTinta1.value + ',rojo' : selTinta1.value);
      form.append('papel', selPapel.value);
      const resp = await globalThis.fetch('/api/asistente/vista-previa-logo', { method: 'POST', body: form });
      const data = await resp.json();
      if (!resp.ok || !data.ok) {
        estado.textContent = (data && data.error) || 'No pudimos procesar el archivo.';
        estado.hidden = false;
        return;
      }
      if (urlActiva && typeof globalThis.URL.revokeObjectURL === 'function') globalThis.URL.revokeObjectURL(urlActiva);
      urlActiva = globalThis.URL.createObjectURL(base64ABlobPng(data.png_base64));
      alResultado({ url: urlActiva, lpi: selLpi.value, colores: selColores.value, cobertura: data.cobertura_tinta_pct });
    } catch {
      estado.textContent = 'Error de conexión al generar la vista previa.';
      estado.hidden = false;
    } finally {
      btn.disabled = false;
    }
  });

  contenedor.appendChild(caja);
}
