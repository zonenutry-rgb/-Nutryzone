(function(){
  'use strict';

  const form = document.getElementById('iaForm');
  const input = document.getElementById('iaQuestion');
  const messages = document.getElementById('iaMessages');
  const sendBtn = document.getElementById('iaSendBtn');
  const hamburger = document.getElementById('hamburger');
  const navLinks = document.getElementById('navLinks');
  const endpoint = form ? form.dataset.endpoint : '/ia/preguntar';

  if (hamburger && navLinks) {
    hamburger.addEventListener('click', () => navLinks.classList.toggle('open'));
  }

  function addMessage(type, text) {
    const item = document.createElement('div');
    item.className = 'ia-message ' + (type === 'user' ? 'ia-message-user' : 'ia-message-bot');

    const label = document.createElement('div');
    label.className = 'ia-message-label';
    label.textContent = type === 'user' ? 'Tu' : 'IA';

    const body = document.createElement('div');
    body.className = 'ia-message-body';
    body.textContent = text;

    item.append(label, body);
    messages.appendChild(item);
    messages.scrollTop = messages.scrollHeight;
    return item;
  }

  form.addEventListener('submit', async (event) => {
    event.preventDefault();

    const pregunta = input.value.trim();
    if (!pregunta) return;

    addMessage('user', pregunta);
    input.value = '';
    input.focus();

    sendBtn.disabled = true;
    sendBtn.textContent = 'Pensando...';
    const loading = addMessage('bot', 'GPT4All esta generando una respuesta.');

    try {
      const response = await fetch(endpoint || '/ia/preguntar', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ pregunta })
      });

      const raw = await response.text();
      let data = {};
      try {
        data = raw ? JSON.parse(raw) : {};
      } catch (parseError) {
        data = { error: raw || 'La IA no devolvio una respuesta valida.' };
      }

      loading.querySelector('.ia-message-body').textContent = response.ok
        ? data.respuesta
        : (data.error || 'No fue posible obtener respuesta de la IA.');
    } catch (error) {
      loading.querySelector('.ia-message-body').textContent = 'No se pudo conectar con la IA local.';
    } finally {
      sendBtn.disabled = false;
      sendBtn.textContent = 'Preguntar';
      messages.scrollTop = messages.scrollHeight;
    }
  });
})();
