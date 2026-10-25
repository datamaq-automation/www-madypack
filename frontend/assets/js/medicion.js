/* Consentimiento de cookies. Por ahora solo guarda la elección del visitante y muestra u oculta el banner.
   Ninguna etiqueta de medición se carga desde este archivo todavía. */
(function () {
  var CLAVE = 'madypack-consentimiento';
  var banner = document.getElementById('mp-consent');
  var eleccion = null; // 'aceptado' | 'rechazado' | null (todavía no eligió)

  function leerEleccion() {
    try { return localStorage.getItem(CLAVE); } catch (e) { return null; }
  }
  function guardarEleccion(valor) {
    try { localStorage.setItem(CLAVE, valor); } catch (e) {}
  }

  function decidir(valor) {
    eleccion = valor;
    guardarEleccion(valor);
    banner.hidden = true;
  }

  banner.addEventListener('click', function (e) {
    var boton = e.target.closest('[data-consentimiento]');
    if (boton) decidir(boton.getAttribute('data-consentimiento'));
  });

  var guardada = leerEleccion();
  if (guardada === 'aceptado' || guardada === 'rechazado') {
    eleccion = guardada;
  } else {
    banner.hidden = false;
  }
})();
