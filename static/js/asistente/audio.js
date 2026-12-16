// SPDX-License-Identifier: AGPL-3.0-or-later
/* Codificador WAV PCM 16-bit mono y grabador de micrófono vía Web Audio API (#333). */

export function codificarWavPcm16(muestras, frecuenciaMuestreo = 16000) {
  const largoDatos = muestras.length * 2;
  const buffer = new ArrayBuffer(44 + largoDatos);
  const vista = new DataView(buffer);
  const escribirTexto = (offset, texto) => {
    for (let i = 0; i < texto.length; i += 1) vista.setUint8(offset + i, texto.charCodeAt(i));
  };
  escribirTexto(0, 'RIFF');
  vista.setUint32(4, 36 + largoDatos, true);
  escribirTexto(8, 'WAVE');
  escribirTexto(12, 'fmt ');
  vista.setUint32(16, 16, true);
  vista.setUint16(20, 1, true);
  vista.setUint16(22, 1, true);
  vista.setUint32(24, frecuenciaMuestreo, true);
  vista.setUint32(28, frecuenciaMuestreo * 2, true);
  vista.setUint16(32, 2, true);
  vista.setUint16(34, 16, true);
  escribirTexto(36, 'data');
  vista.setUint32(40, largoDatos, true);
  for (let i = 0; i < muestras.length; i += 1) {
    const s = Math.max(-1, Math.min(1, muestras[i]));
    vista.setInt16(44 + i * 2, s < 0 ? s * 0x8000 : s * 0x7fff, true);
  }
  return new Uint8Array(buffer);
}

export function crearGrabador({ nav = globalThis.navigator, AudioCtx = globalThis.AudioContext } = {}) {
  let stream = null;
  let ctx = null;
  let fuente = null;
  let procesador = null;
  let ganancia = null;
  let bloques = [];
  let grabando = false;

  const soportado = () => Boolean(nav && nav.mediaDevices && typeof nav.mediaDevices.getUserMedia === 'function' && AudioCtx);

  async function iniciar() {
    if (!soportado()) throw new Error('micrófono no soportado');
    stream = await nav.mediaDevices.getUserMedia({ audio: true });
    ctx = new AudioCtx();
    fuente = ctx.createMediaStreamSource(stream);
    procesador = ctx.createScriptProcessor(4096, 1, 1);
    ganancia = ctx.createGain();
    ganancia.gain.value = 0;
    bloques = [];
    procesador.onaudioprocess = (ev) => {
      if (grabando) bloques.push(new Float32Array(ev.inputBuffer.getChannelData(0)));
    };
    fuente.connect(procesador);
    procesador.connect(ganancia);
    ganancia.connect(ctx.destination);
    grabando = true;
  }

  async function detener() {
    grabando = false;
    const fs = ctx ? ctx.sampleRate : 16000;
    if (procesador) procesador.disconnect();
    if (fuente) fuente.disconnect();
    if (ganancia) ganancia.disconnect();
    if (stream) stream.getTracks().forEach((t) => t.stop());
    if (ctx && typeof ctx.close === 'function') await ctx.close();
    const total = bloques.reduce((acc, b) => acc + b.length, 0);
    const unido = new Float32Array(total);
    let pos = 0;
    for (const b of bloques) {
      unido.set(b, pos);
      pos += b.length;
    }
    const wav = codificarWavPcm16(unido, fs);
    return new Blob([wav], { type: 'audio/wav' });
  }

  return { soportado, iniciar, detener, get grabando() { return grabando; } };
}
