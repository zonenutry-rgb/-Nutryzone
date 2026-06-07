(function(){
  'use strict';

  /* -- Hero image ------------------------------------------
     Inyecta la imagen de comida (base64 embebida) en el
     elemento <img id="heroFoodImg"> del hero.
     La variable FOOD_IMG se define al inicio del script. */
  if (typeof FOOD_IMG !== 'undefined') {
    document.getElementById('heroFoodImg').src = FOOD_IMG;
  }

  /* -- Scroll del nav --------------------------------------
     Agrega/quita la clase .scrolled al nav cuando el usuario
     hace scroll ms de 30px. */
  const nav = document.getElementById('nav');
  window.addEventListener('scroll', () => nav.classList.toggle('scrolled', window.scrollY > 30), { paissive: true });

  /* -- Menu hamburguesa (mvil) ----------------------------
     Toggle de clase .open en .nav-links y animacin a X. */
  const hamburger = document.getElementById('hamburger');
  const navLinks  = document.getElementById('navLinks');
  hamburger.addEventListener('click', () => {
    const open = navLinks.classList.toggle('open');
    const s = hamburger.querySelectorAll('span');
    if (open) {
      s[0].style.transform = 'translateY(7px) rotate(45deg)';
      s[1].style.opacity   = '0';
      s[2].style.transform = 'translateY(-7px) rotate(-45deg)';
    } else {
      s.forEach(x => { x.style.transform = ''; x.style.opacity = ''; });
    }
  });

  /* -- Modal de contacto -----------------------------------
     openModal / closeModal: toggle de clase .active.
     Disparadores: navCta | Cierre: boton x, overlay, Escape.
     Al enviar: confirma y cierra tras 1.6s. */
  const overlay   = document.getElementById('modalOverlay');
  const btnClose  = document.getElementById('modalClose');
  const btnSubmit = document.getElementById('modalSubmit');

  function openModal()  { if (overlay) { overlay.classList.add('active');    document.body.style.overflow = 'hidden'; } }
  function closeModal() { if (overlay) { overlay.classList.remove('active'); document.body.style.overflow = '';       } }

  const navCta = document.getElementById('navCta');
  if (navCta) navCta.addEventListener('click', e => { e.preventDefault(); openModal(); });

  if (btnClose)  btnClose.addEventListener('click', closeModal);
  if (overlay) overlay.addEventListener('click', e => { if (e.target === overlay) closeModal(); });
  document.addEventListener('keydown', e => { if (e.key === 'Escape') closeModal(); });

  if (btnSubmit) {
    btnSubmit.addEventListener('click', () => {
      btnSubmit.textContent = 'Enviado, gracias!';
      btnSubmit.style.background = '#5a9e20';
      setTimeout(() => closeModal(), 1600);
    });
  }

  /* -- Chips de gustos a barra calorica -------------------
     BASE_CONSUMED: calorias base fijas del da (1200 kcal).
     calcMeta(): Harris-Benedict (Mifflin-St Jeor)  1.55  objetivo.
     updateCalBar(): suma data-cal de chips .selected + BASE_CONSUMED. */
  const BASE_CONSUMED = 1200;

  function calcMeta() {
    const pesoEl = document.getElementById('inp-peso');
    const alturaEl = document.getElementById('inp-altura');
    const edadEl = document.getElementById('inp-edad');
    const sexoEl = document.getElementById('inp-sexo');
    const objetivoEl = document.getElementById('inp-objetivo');
    if (!pesoEl || !alturaEl || !edadEl || !sexoEl || !objetivoEl) return 2200;

    const peso   = parseFloat(pesoEl.value);
    const altura = parseFloat(alturaEl.value);
    const edad   = parseInt(edadEl.value);
    const sexo   = sexoEl.value;
    const obj    = objetivoEl.value;

    if (!peso || !altura || !edad || !sexo) return 2200;

    /* Frmula Mifflin-St Jeor */
    let tmb;
    if (sexo === 'masculino') {
      tmb = (10 * peso) + (6.25 * altura * 100) - (5 * edad) + 5;
    } else {
      tmb = (10 * peso) + (6.25 * altura * 100) - (5 * edad) - 161;
    }

    let tdee = Math.round(tmb * 1.55);
    if (obj === 'perder') tdee = Math.round(tdee * 0.80);
    if (obj === 'ganar')  tdee = Math.round(tdee * 1.15);
    if (obj === 'ambos')  tdee = Math.round(tdee * 0.90);

    return tdee;
  }

  function updateCalBar() {
    const fill = document.getElementById('cbarFill');
    const consumedEl = document.getElementById('cbarConsumed');
    const metaEl = document.getElementById('cbarMeta');
    if (!fill || !consumedEl || !metaEl) return;

    let extra = 0;
    document.querySelectorAll('.taste-chip.selected').forEach(c => {
      extra += parseInt(c.dataset.cal || 0);
    });
    const total = BASE_CONSUMED + extra;
    const meta  = calcMeta();
    const pct   = Math.min(100, Math.round((total / meta) * 100));

    fill.style.width = pct + '%';
    consumedEl.textContent = total.toLocaleString('es') + ' kcal';
    metaEl.textContent = meta.toLocaleString('es') + ' kcal';
  }

  /* Chips: toggle + actualizar barra */
  document.querySelectorAll('.taste-chip').forEach(c => {
    c.addEventListener('click', () => { c.classList.toggle('selected'); updateCalBar(); });
  });

  /* Recalcular cuando cambian datos corporales */
  ['inp-peso','inp-altura','inp-edad','inp-sexo','inp-objetivo'].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.addEventListener('input',  updateCalBar);
    if (el) el.addEventListener('change', updateCalBar);
  });

  /* -- Validacin del perfil antes del POST ----------------
     validateField(): marca/desmarca error visual.
     validateProfile(): verifica todos los campos obligatorios.
     Si falla: preventDefault() y scroll al primer error.
     Si pasa: el <form> hace POST normalmente a Flask. */

  function validateField(inputId, condition, wrapId) {
    const wrap = document.getElementById(wrapId || ('wrap-' + inputId.replace('inp-', '')));
    if (!wrap) return condition;
    wrap.classList.toggle('field-error', !condition);
    return condition;
  }

  function validateProfile() {
    const nombre   = document.getElementById('inp-nombre').value.trim();
    const apellido = document.getElementById('inp-apellido').value.trim();
    const celular  = document.getElementById('inp-celular').value.trim();
    const edad     = document.getElementById('inp-edad').value;
    const sexo     = document.getElementById('inp-sexo').value;
    const peso     = document.getElementById('inp-peso').value;
    const altura   = document.getElementById('inp-altura').value;
    const objetivo = document.getElementById('inp-objetivo').value;

    let valid = true;
    valid = validateField('inp-nombre',   nombre.length >= 2,              'wrap-nombre')   && valid;
    valid = validateField('inp-apellido', apellido.length >= 2,            'wrap-apellido') && valid;
    valid = validateField('inp-celular',  celular.length >= 7,             'wrap-celular')  && valid;
    valid = validateField('inp-edad',     edad >= 10 && edad <= 99,        'wrap-edad')     && valid;
    valid = validateField('inp-sexo',     sexo !== '',                     'wrap-sexo')     && valid;
    valid = validateField('inp-peso',     peso >= 30 && peso <= 300,       'wrap-peso')     && valid;
    valid = validateField('inp-altura',   altura >= 1.00 && altura <= 2.50,'wrap-altura')   && valid;
    valid = validateField('inp-objetivo', objetivo !== '',                  'wrap-objetivo') && valid;
    return valid;
  }

  /* Interceptar el submit del form para validar antes de enviar a Flask */
  const profileForm = document.getElementById('profileForm');
  if (profileForm) {
    profileForm.addEventListener('submit', function(e) {
      if (!validateProfile()) {
        e.preventDefault(); /* Detiene el POST si hay errores */
        const firstErr = document.querySelector('.field-error');
        if (firstErr) firstErr.scrollIntoView({ behavior: 'smooth', block: 'center' });
      }
      /* Si pasa la validacin, el form hace POST normalmente */
    });
  }

  /* Limpiar error visual cuando el usuario empieza a escribir */
  document.querySelectorAll('.profile-input, .profile-select').forEach(el => {
    el.addEventListener('input', () => {
      const wrapId = 'wrap-' + el.id.replace('inp-', '');
      const wrap = document.getElementById(wrapId);
      if (wrap) wrap.classList.remove('field-error');
    });
  });

  /* -- Plan semanal interactivo ----------------------------
     plans[]: 7 dias  3 comidias con emoji, nombre, macros y kcal.
     renderDay(idx): inyecta HTML en #mealRows.
     Las pestanas .day-tab disparan renderDay al hacer clic. */
  const plans = [
    [
      { emoji:'', name:'Avena con frutas y protena',           macros:'C: 52g  P: 28g  G: 8g',  kcal:'390 kcal' },
      { emoji:'', name:'Pechuga al horno con arroz integral',   macros:'C: 48g  P: 42g  G: 10g', kcal:'450 kcal' },
      { emoji:'', name:'Ensalada mediterrnea con atn',        macros:'C: 18g  P: 32g  G: 14g', kcal:'320 kcal' },
    ],
    [
      { emoji:'', name:'Huevos revueltos con aguacate',         macros:'C: 8g  P: 22g  G: 20g',  kcal:'300 kcal' },
      { emoji:'', name:'Lentejas con vegetales al curry',       macros:'C: 55g  P: 20g  G: 6g',  kcal:'370 kcal' },
      { emoji:'', name:'Salmon al vapor con esprragos',        macros:'C: 10g  P: 38g  G: 18g', kcal:'350 kcal' },
    ],
    [
      { emoji:'', name:'Yogur griego con granola',              macros:'C: 42g  P: 18g  G: 6g',  kcal:'300 kcal' },
      { emoji:'', name:'Pasta integral con pesto y pollo',      macros:'C: 65g  P: 35g  G: 15g', kcal:'530 kcal' },
      { emoji:'', name:'Bowl de quinoa con brocoli',            macros:'C: 38g  P: 22g  G: 12g', kcal:'350 kcal' },
    ],
    [
      { emoji:'', name:'Tostada de centeno con aguacate',       macros:'C: 30g  P: 10g  G: 16g', kcal:'300 kcal' },
      { emoji:'', name:'Tacos de res con guacamole',            macros:'C: 40g  P: 30g  G: 22g', kcal:'480 kcal' },
      { emoji:'', name:'Crema de calabaza con semillas',        macros:'C: 25g  P: 8g  G: 10g',  kcal:'220 kcal' },
    ],
    [
      { emoji:'', name:'Pancakes de platano con miel',          macros:'C: 58g  P: 12g  G: 6g',  kcal:'340 kcal' },
      { emoji:'', name:'Wrap de pollo con verduras asadias',     macros:'C: 45g  P: 32g  G: 12g', kcal:'420 kcal' },
      { emoji:'', name:'Ramen de miso con edamame',             macros:'C: 52g  P: 20g  G: 10g', kcal:'390 kcal' },
    ],
    [
      { emoji:'', name:'Gofres proteicos con fresas',           macros:'C: 48g  P: 22g  G: 8g',  kcal:'360 kcal' },
      { emoji:'', name:'Costillas de cerdo con ensalada',       macros:'C: 12g  P: 40g  G: 28g', kcal:'460 kcal' },
      { emoji:'', name:'Ensalada Nioise con atn',             macros:'C: 20g  P: 34g  G: 14g', kcal:'340 kcal' },
    ],
    [
      { emoji:'', name:'Smoothie bowl tropical',                macros:'C: 60g  P: 14g  G: 4g',  kcal:'330 kcal' },
      { emoji:'', name:'Paella vegetariana',                    macros:'C: 72g  P: 16g  G: 8g',  kcal:'430 kcal' },
      { emoji:'', name:'Lomo de res con pure de coliflor',      macros:'C: 14g  P: 44g  G: 16g', kcal:'380 kcal' },
    ],
  ];

  const mealLabels = ['Desayuno', 'Almuerzo', 'Cena'];

  function renderDay(idx) {
    document.getElementById('mealRows').innerHTML = plans[idx].map((m, i) => `
      <div class="meal-row">
        <div style="font-size:.58rem;color:var(--text3);font-weight:700;min-width:60px;text-align:center;">${mealLabels[i]}</div>
        <div class="meal-emoji">${m.emoji}</div>
        <div class="meal-info">
          <div class="meal-name">${m.name}</div>
          <div class="meal-macros">${m.macros}</div>
        </div>
        <div class="meal-kcal">${m.kcal}</div>
      </div>`).join('');
  }

  renderDay(0);

  document.getElementById('dayTabs').addEventListener('click', e => {
    const tab = e.target.closest('.day-tab');
    if (!tab) return;
    document.querySelectorAll('.day-tab').forEach(t => t.classList.remove('active'));
    tab.classList.add('active');
    renderDay(parseInt(tab.dataset.day));
  });

  /* -- Sistema de ingredientes -----------------------------
     ingredients[]: array {name, cat}.
     mealBank: banco de recetas por tipo de comida.
     findBestMeal(): punta recetas por coincidencia de ingredientes.
     generateMeals(): desayuno/almuerzo/cena y renderiza en #ingResultMeals. */
  const ingredients = [];

  const mealBank = {
    desayuno: [
      { needs:['Huevos'],         emoji:'', name:'Huevos revueltos',          desc:'Con sal y pimienta, perfectos para empezar el da con protena.' },
      { needs:['Avena'],          emoji:'', name:'Bowl de avena',              desc:'Con agua o leche, puedes aadir frutas o miel.' },
      { needs:['Leche','Huevos'], emoji:'', name:'Tortitas de leche y huevo',  desc:'Ligeras y esponjosas, listas en 10 minutos.' },
      { needs:['Queso','Huevos'], emoji:'', name:'Omelette de queso',          desc:'Relleno con queso fundido, ideal para un desayuno completo.' },
      { needs:['Aguacate'],       emoji:'', name:'Tostada de aguacate',        desc:'Con limon y sal, una opcion rapida y nutritiva.' },
      { needs:['Leche'],          emoji:'', name:'Desayuno continental',        desc:'Con leche caliente y lo que tengas disponible en casa.' },
    ],
    almuerzo: [
      { needs:['Pollo','Arroz'],       emoji:'', name:'Arroz con pollo',          desc:'Clsico y nutritivo. Cocina el pollo con ajo y arroz al gusto.' },
      { needs:['Pasta','Tomate'],      emoji:'', name:'Pasta con salsa de tomate', desc:'Sencilla y deliciosa. Agrega queso rallado si tienes.' },
      { needs:['Salmon'],              emoji:'', name:'Salmon al vapor',           desc:'Con limon y hierbas, listo en 15 minutos. Alto en omega-3.' },
      { needs:['Lentejas'],            emoji:'', name:'Sopa de lentejas',          desc:'Nutritiva y sustanciosa. Perfecta con zanahoria y cebolla.' },
      { needs:['Pollo','Tomate'],      emoji:'', name:'Ensalada de pollo',         desc:'Pollo desmechado con tomate, cebolla y vinagreta.' },
      { needs:['Papa','Huevos'],       emoji:'', name:'Tortilla espaola',         desc:'Papa con huevo al sarten, un clasico nutritivo.' },
      { needs:['Zanahoria','Cebolla'], emoji:'', name:'Sopa de verduras',          desc:'Con las verduras que tengas disponibles. Reconfortante y ligera.' },
      { needs:['Arroz','Huevos'],      emoji:'', name:'Arroz con huevo frito',     desc:'Rapido, economico y proteico.' },
    ],
    cena: [
      { needs:['Espinaca','Huevos'],   emoji:'', name:'Quiche de espinaca',        desc:'Ligera y nutritiva para la noche.' },
      { needs:['Tomate','Queso'],      emoji:'', name:'Ensalada caprese',          desc:'Tomate con queso y aceite de oliva. Fresca y sencilla.' },
      { needs:['Pollo'],               emoji:'', name:'Pechuga a la plancha',      desc:'Simple y proteica. Perfecta con cualquier ensalada.' },
      { needs:['Papa'],                emoji:'', name:'Papais al horno',            desc:'Rociadias con aceite y sal, crujientes y deliciosas.' },
      { needs:['Zanahoria','Espinaca'],emoji:'', name:'Ensalada de verduras',      desc:'Con las verduras disponibles, alinada con aceite y limon.' },
      { needs:['Lentejas','Tomate'],   emoji:'', name:'Estofado de lentejas',      desc:'Reconfortante y completo. Ideal para una cena reparadora.' },
      { needs:['Huevos','Tomate'],     emoji:'', name:'Huevos en salsa de tomate', desc:'Rapido y sabroso. Solo 20 minutos.' },
      { needs:['Aguacate','Huevos'],   emoji:'', name:'Bowl de aguacate y huevo',  desc:'Fresco y ligero. Ideal para cenar sin sentirte pesado.' },
    ],
  };

  function findBestMeal(arr, names) {
    return arr.map(m => ({
      ...m,
      score: m.needs.filter(n =>
        names.some(i => i.toLowerCase().includes(n.toLowerCase()) || n.toLowerCase().includes(i.toLowerCase()))
      ).length
    })).sort((a, b) => b.score - a.score)[0];
  }

  function generateMeals() {
    const names = ingredients.map(i => i.name);
    const d = findBestMeal(mealBank.desayuno, names);
    const a = findBestMeal(mealBank.almuerzo, names);
    const c = findBestMeal(mealBank.cena,     names);

    document.getElementById('ingEmptyState').style.display = 'none';
    const result = document.getElementById('ingResult');
    result.classList.add('visible');

    document.getElementById('ingResultMeals').innerHTML = [
      { time:'Desayuno', meal: d },
      { time:'Almuerzo', meal: a },
      { time:'Cena',      meal: c },
    ].map(r => `
      <div class="ing-meal-card">
        <div class="ing-meal-time">${r.time}</div>
        <div class="ing-meal-name">${r.meal.emoji} ${r.meal.name}</div>
        <div class="ing-meal-desc">${r.meal.desc}</div>
      </div>`).join('');
  }

  function updateIngCount() {
    const n = ingredients.length;
    document.getElementById('ingCount').textContent = n + (n === 1 ? ' ingrediente' : ' ingredientes');
    document.getElementById('ingGenerateBtn').disabled = n < 1;
  }

  function renderIngredients() {
    const list = document.getElementById('ingList');
    list.innerHTML = ingredients.map((ing, i) => `
      <div class="ing-tag">
        ${ing.name}
        <button class="ing-tag-remove" data-idx="${i}" title="Eliminar">x</button>
      </div>`).join('') || '<span style="font-size:.76rem;color:var(--text3);font-style:italic;">An no hay ingredientes</span>';

    list.querySelectorAll('.ing-tag-remove').forEach(btn => {
      btn.addEventListener('click', () => {
        ingredients.splice(parseInt(btn.dataset.idx), 1);
        renderIngredients();
        updateIngCount();
        if (ingredients.length === 0) {
          document.getElementById('ingResult').classList.remove('visible');
          document.getElementById('ingEmptyState').style.display = '';
        }
      });
    });
    updateIngCount();
  }

  function addIngredient(name, cat) {
    name = name.trim();
    if (!name) return;
    if (ingredients.some(i => i.name.toLowerCase() === name.toLowerCase())) return;
    ingredients.push({ name, cat: cat || 'otro' });
    renderIngredients();
  }

  const ingInput  = document.getElementById('ingInput');
  const ingAddBtn = document.getElementById('ingAddBtn');

  function doAdd() { addIngredient(ingInput.value, 'otro'); ingInput.value = ''; ingInput.focus(); }
  ingAddBtn.addEventListener('click', doAdd);
  ingInput.addEventListener('keydown', e => { if (e.key === 'Enter') doAdd(); });

  document.getElementById('ingSuggestions').addEventListener('click', e => {
    const btn = e.target.closest('.ing-suggestion');
    if (btn) addIngredient(btn.dataset.item, btn.dataset.cat);
  });

  document.getElementById('ingGenerateBtn').addEventListener('click', () => {
    if (ingredients.length < 1) return;
    generateMeals();
  });

  renderIngredients();

  /* -- Animacion de entrada al hacer scroll ----------------
     IntersectionObserver con threshold 8%.
     Delay escalonado de i60ms para efecto en cadena.
     unobserve tras activar para eficiencia. */
  const reveals = document.querySelectorAll('.reveal');
  const io = new IntersectionObserver(entries => {
    entries.forEach((e, i) => {
      if (e.isIntersecting) {
        setTimeout(() => e.target.classList.add('visible'), i * 60);
        io.unobserve(e.target);
      }
    });
  }, { threshold: 0.08 });
  reveals.forEach(el => io.observe(el));

  /* -- Inicializacion de la barra calorica -----------------
     Delay de 600ms para que la animacin CSS sea visible. */
  setTimeout(updateCalBar, 600);

})();
