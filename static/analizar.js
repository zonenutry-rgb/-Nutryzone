(function(){
  'use strict';

  const hamburger = document.getElementById('hamburger');
  const navLinks = document.getElementById('navLinks');
  if (hamburger && navLinks) {
    hamburger.addEventListener('click', () => navLinks.classList.toggle('open'));
  }

  const fotos = { top: null, side: null };
  let camaraActiva = null;
  let stream = null;
  let ultimosSegmentos = [];
  let ultimoAltura = 3.0;
  let ultimoTotalCal = 0;

  window.abrirCamara = function(vista) {
    camaraActiva = vista;
    document.getElementById('cameraModal').classList.add('active');
    const video = document.getElementById('cameraVideo');
    if (stream) stream.getTracks().forEach(t => t.stop());
    navigator.mediaDevices.getUserMedia({ video: { facingMode: 'environment', width: { ideal: 1280 }, height: { ideal: 720 } } })
      .then(s => { stream = s; video.srcObject = s; video.play(); })
      .catch(() => {
        navigator.mediaDevices.getUserMedia({ video: true })
          .then(s => { stream = s; video.srcObject = s; video.play(); })
          .catch(err => { alert('No se pudo acceder a la camara: ' + err.message); cerrarCamara(); });
      });
  };

  function cerrarCamara() {
    if (stream) { stream.getTracks().forEach(t => t.stop()); stream = null; }
    document.getElementById('cameraModal').classList.remove('active');
    document.getElementById('cameraVideo').srcObject = null;
    camaraActiva = null;
  }

  document.getElementById('cameraClose').addEventListener('click', cerrarCamara);
  document.getElementById('btnCancelCam').addEventListener('click', cerrarCamara);

  document.getElementById('btnCapture').addEventListener('click', function() {
    const video = document.getElementById('cameraVideo');
    const canvas = document.getElementById('cameraCanvas');
    canvas.width = video.videoWidth || 1280;
    canvas.height = video.videoHeight || 720;
    canvas.getContext('2d').drawImage(video, 0, 0);
    canvas.toBlob(function(blob) {
      if (!blob) return;
      const vista = camaraActiva;
      const previewId = vista === 'top' ? 'previewTop' : 'previewSide';
      const fileInput = vista === 'top' ? document.getElementById('fileTop') : document.getElementById('fileSide');
      const file = new File([blob], 'captura_' + vista + '.jpg', { type: 'image/jpeg' });
      const dt = new DataTransfer();
      dt.items.add(file);
      fileInput.files = dt.files;
      const url = URL.createObjectURL(blob);
      document.getElementById(previewId).innerHTML = '<img src="' + url + '" style="width:100%;border-radius:10px;display:block;">';
      fotos[vista] = blob;
      verificarFotos();
      cerrarCamara();
    }, 'image/jpeg', 0.9);
  });

  window.cargarArchivo = function(input, vista) {
    const file = input.files[0];
    if (!file) return;
    const previewId = vista === 'top' ? 'previewTop' : 'previewSide';
    const reader = new FileReader();
    reader.onload = function(e) {
      document.getElementById(previewId).innerHTML = '<img src="' + e.target.result + '" style="width:100%;border-radius:10px;display:block;">';
      fotos[vista] = file;
      verificarFotos();
    };
    reader.readAsDataURL(file);
  };

  function verificarFotos() {
    document.getElementById('btnAnalizar').disabled = !fotos.top;
  }

  window.analizarComida = function() {
    if (!fotos.top) return;
    const btn = document.getElementById('btnAnalizar');
    btn.disabled = true;
    btn.textContent = 'Analizando...';
    document.getElementById('analizarError').style.display = 'none';
    const formData = new FormData();
    formData.append('foto_top', fotos.top, 'foto_top.jpg');
    if (fotos.side) formData.append('foto_lateral', fotos.side, 'foto_lateral.jpg');

    fetch('/analizar/foto', { method: 'POST', body: formData })
      .then(r => r.json())
      .then(data => {
        btn.disabled = false;
        btn.textContent = 'Analizar comida';
        if (data.error) {
          document.getElementById('analizarError').textContent = data.error;
          document.getElementById('analizarError').style.display = 'block';
          return;
        }
        ultimosSegmentos = data.segmentos || [];
        mostrarResultados(data);
      })
      .catch(err => {
        btn.disabled = false;
        btn.textContent = 'Analizar comida';
        document.getElementById('analizarError').textContent = 'Error de conexion: ' + err.message;
        document.getElementById('analizarError').style.display = 'block';
      });
  };

  function mostrarResultados(data) {
    const panel = document.getElementById('resultadosPanel');
    panel.style.display = 'block';
    const segs = data.segmentos || [];
    ultimoAltura = data.altura_estimada_cm || 3.0;
    ultimoTotalCal = data.total_calorias || 0;
    let html = '<div class="result-summary">';
    html += '<div class="result-total">Total estimado: <strong id="totalCal">' + data.total_calorias + ' kcal</strong></div>';
    if (data.diametro_plato_px) html += '<div class="result-detail">Diametro plato: ' + data.diametro_plato_px + ' px</div>';
    html += '<div class="result-detail">Altura estimada: ' + data.altura_estimada_cm + ' cm</div>';
    html += '<div class="result-detail">Alimentos detectados: ' + data.total_alimentos + '</div>';
    html += '</div>';

    if (segs.length > 0) {
      html += '<div class="result-table-wrap"><table class="result-table"><thead><tr>';
      html += '<th>Alimento <span class="text3">(toca para editar)</span></th><th>Confianza</th><th>Area</th><th>Volumen</th><th>Gramos</th><th>Calorias</th>';
      html += '</tr></thead><tbody id="resultBody">';
      segs.forEach(function(d, i) {
        html += '<tr data-idx="' + i + '">';
        html += '<td><span class="editable-nombre" data-idx="' + i + '" onclick="editarNombre(' + i + ')">' + d.nombre_editable + '</span></td>';
        html += '<td>' + (d.confianza * 100).toFixed(0) + '%</td>';
        html += '<td>' + d.area_cm2 + ' cm²</td>';
        html += '<td class="vol-cell">' + d.volumen_cm3 + ' cm³</td>';
        html += '<td class="gramos-cell">' + d.gramos_estimados + ' g</td>';
        html += '<td class="cal-cell"><strong>' + d.calorias_estimadas + ' kcal</strong></td>';
        html += '</tr>';
      });
      html += '</tbody></table></div>';
      html += '<p class="text3" style="font-size:.78rem;margin-top:8px;">Haz clic en el nombre del alimento para corregirlo manualmente. Las calorias se recalculan automaticamente.</p>';
    } else {
      html += '<div class="result-summary" style="background:var(--orange-dim);">';
      html += '<p style="font-size:.85rem;"><strong>No se detectaron alimentos conocidos.</strong> Esto puede pasar si el ingrediente no esta en el modelo COCO (ej. pepino, pollo, arroz).</p>';
      html += '<p style="font-size:.82rem;margin-top:6px;">Podes <strong>agregar ingredientes manualmente</strong> abajo para calcular las calorias igualmente.</p>';
      html += '</div>';
      html += '<div id="manualSection"><button class="save-btn inline-action" onclick="agregarManual()">Agregar ingrediente manual</button></div>';
    }

    html += '<div style="margin-top:18px;text-align:center;"><button class="save-btn" onclick="guardarEnPerfil()">Guardar en mi perfil</button></div>';

    document.getElementById('resultadosContent').innerHTML = html;
    panel.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }

  window.editarNombre = function(idx) {
    const span = document.querySelector('.editable-nombre[data-idx="' + idx + '"]');
    if (!span) return;
    const actual = span.textContent;
    const input = document.createElement('input');
    input.type = 'text';
    input.value = actual;
    input.className = 'profile-input';
    input.style.width = '120px';
    input.style.padding = '2px 6px';
    input.style.border = '1px solid var(--green)';
    input.style.borderRadius = '6px';
    input.dataset.idx = idx;

    const guardar = function() {
      const nuevo = input.value.trim().toLowerCase() || actual;
      ultimosSegmentos[idx].nombre_editable = nuevo;
      const nuevoSpan = document.createElement('span');
      nuevoSpan.className = 'editable-nombre';
      nuevoSpan.setAttribute('data-idx', idx);
      nuevoSpan.textContent = nuevo;
      nuevoSpan.onclick = function(){ editarNombre(idx); };
      input.replaceWith(nuevoSpan);
      mostrarToast('"' + nuevo + '" — calorias recalculadas');
      recalcular();
    };

    input.addEventListener('blur', guardar);
    input.addEventListener('keydown', function(e) {
      if (e.key === 'Enter') { input.blur(); }
      if (e.key === 'Escape') { input.value = actual; input.blur(); }
    });

    span.replaceWith(input);
    input.focus();
    input.select();
  };

  function recalcular() {
    fetch('/analizar/recalcular', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ segmentos: ultimosSegmentos })
    })
    .then(r => r.json())
    .then(data => {
      ultimosSegmentos = data.segmentos || [];
      const body = document.getElementById('resultBody');
      if (!body) return;
      const filas = body.querySelectorAll('tr');
      data.segmentos.forEach(function(s, i) {
        if (filas[i]) {
          const celdas = filas[i].querySelectorAll('td');
          if (celdas[0]) {
            const span = celdas[0].querySelector('.editable-nombre');
            if (span) span.textContent = s.nombre_editable;
          }
          if (celdas[3]) celdas[3].textContent = s.volumen_cm3 + ' cm³';
          if (celdas[4]) celdas[4].textContent = s.gramos_estimados + ' g';
          if (celdas[5]) celdas[5].innerHTML = '<strong>' + s.calorias_estimadas + ' kcal</strong>';
        }
      });
      document.getElementById('totalCal').textContent = data.total_calorias + ' kcal';
    })
    .catch(function(){});
  }

  window.agregarManual = function() {
    const nombre = prompt('Que ingrediente es? (ej: pepino, pollo, arroz)');
    if (!nombre || !nombre.trim()) return;
    const vol = prompt('Volumen aproximado en cm³ (ej: 50 para una porcion chica, 200 para una grande):', '100');
    if (!vol || isNaN(vol)) return;
    ultimosSegmentos.push({
      nombre_editable: nombre.trim().toLowerCase(),
      clase: nombre.trim().toLowerCase(),
      confianza: 1.0,
      area_cm2: 0,
      volumen_cm3: parseFloat(vol),
      gramos_estimados: 0,
      calorias_estimadas: 0,
    });
    mostrarToast('"' + nombre.trim().toLowerCase() + '" agregado manualmente');
    recalcularYMostrar();
  };

  function recalcularYMostrar() {
    fetch('/analizar/recalcular', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ segmentos: ultimosSegmentos })
    })
    .then(r => r.json())
    .then(data => {
      ultimosSegmentos = data.segmentos || [];
      mostrarResultados({ segmentos: data.segmentos, total_calorias: data.total_calorias,
        diametro_plato_px: null, altura_estimada_cm: 3.0, total_alimentos: data.segmentos.length });
    })
    .catch(function(){});
  }

  function mostrarToast(msg) {
    var t = document.createElement('div');
    t.textContent = msg;
    t.style.cssText = 'position:fixed;bottom:24px;left:50%;transform:translateX(-50%);background:var(--green,#2ecc71);color:#fff;padding:10px 22px;border-radius:30px;font-size:.82rem;z-index:9999;box-shadow:0 4px 16px rgba(0,0,0,.25);transition:opacity .3s;';
    document.body.appendChild(t);
    setTimeout(function(){ t.style.opacity = '0'; setTimeout(function(){ t.remove(); }, 400); }, 2500);
  }

  window.guardarEnPerfil = function() {
    const btn = document.querySelector('button[onclick="guardarEnPerfil()"]');
    if (btn) { btn.disabled = true; btn.textContent = 'Guardando...'; }
    fetch('/analizar/guardar', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        segmentos: ultimosSegmentos,
        total_calorias: ultimoTotalCal,
        altura_estimada_cm: ultimoAltura
      })
    })
    .then(r => r.json())
    .then(data => {
      if (data.error) {
        alert(data.error);
        if (btn) { btn.disabled = false; btn.textContent = 'Guardar en mi perfil'; }
        return;
      }
      if (btn) { btn.textContent = 'Guardado!'; btn.style.background = 'var(--green)'; }
    })
    .catch(function(err) {
      alert('Error al guardar: ' + err.message);
      if (btn) { btn.disabled = false; btn.textContent = 'Guardar en mi perfil'; }
    });
  };
})();
