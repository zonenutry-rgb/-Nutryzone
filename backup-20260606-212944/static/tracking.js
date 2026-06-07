(function () {
  'use strict';

  var pageName = document.title || window.location.pathname || 'desconocida';

  function send(evento, detalle) {
    var msg = detalle || ('Pagina: ' + pageName + ' | ' + evento);
    try {
      navigator.sendBeacon('/track', JSON.stringify({ evento: evento, detalle: msg }));
    } catch (e) {}
  }

  document.addEventListener('click', function (e) {
    var el = e.target.closest('a, button, .nav-links a, .admin-action-link, .save-btn, .nav-login');
    if (!el) return;
    var texto = (el.textContent || el.innerText || '').trim().slice(0, 80) || 'elemento sin texto';
    var href = el.getAttribute('href') || '';
    send('click', 'Pagina: ' + pageName + ' | Click en: "' + texto + '"' + (href ? ' -> ' + href : ''));
  }, true);

  var secciones = document.querySelectorAll('section, .admin-dashboard, .admin-table-wrap, .analyzer-results, .chat-container, .hero, .features, .nav, footer');
  if (secciones.length) {
    var observer = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (entry.isIntersecting) {
          var id = entry.target.id || entry.target.className.split(' ')[0] || 'seccion';
          send('seccion', 'Pagina: ' + pageName + ' | Vio seccion: "' + id + '"');
        }
      });
    }, { threshold: 0.3 });
    secciones.forEach(function (s) { observer.observe(s); });
  }

  document.addEventListener('submit', function (e) {
    var form = e.target;
    var action = (form.action || form.getAttribute('action') || window.location.pathname || 'desconocido');
    var inputs = form.querySelectorAll('input[type="email"], input[type="text"], input[type="password"]');
    var primerCampo = inputs.length ? (inputs[0].name || inputs[0].placeholder || 'campo') : 'sin campos';
    send('formulario', 'Pagina: ' + pageName + ' | Envio form: ' + action.split('/').pop() + ' (' + primerCampo + ')');
  }, true);

  window.addEventListener('beforeunload', function () {
    send('salir_pagina', 'Pagina: ' + pageName + ' | Abandono la pagina');
  });
})();
