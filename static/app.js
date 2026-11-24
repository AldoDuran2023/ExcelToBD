const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const fmtBytes = (b) => (b < 1024 ? b + ' B' : b < 1048576 ? (b / 1024).toFixed(1) + ' KB' : (b / 1048576).toFixed(1) + ' MB');

/* Toasts */
function toast(msg, type = 'info', ms = 4500) {
  const icons = { ok: 'bi-check-circle-fill', err: 'bi-exclamation-octagon-fill', info: 'bi-info-circle-fill' };
  const el = document.createElement('div');
  el.className = 'toast ' + type;
  el.setAttribute('role', type === 'err' ? 'alert' : 'status');
  el.innerHTML = `<i class="bi ${icons[type]}"></i><div>${esc(msg).replace(/\n/g, '<br>')}</div>`;
  $('#toasts').appendChild(el);
  setTimeout(() => { el.classList.add('out'); setTimeout(() => el.remove(), 260); }, ms);
}

/* Diálogo de confirmación (reemplaza confirm()) */
function confirmDialog({ title, message, okText = 'Confirmar', danger = false }) {
  return new Promise((resolve) => {
    const dlg = $('#confirmDlg');
    $('#dlgTitle').textContent = title;
    $('#dlgMsg').textContent = message;
    const ok = $('#dlgOk'); ok.textContent = okText;
    dlg.returnValue = '';
    dlg.showModal();
    dlg.onclose = () => resolve(dlg.returnValue === 'ok');
  });
}

/* Llamadas a la API: lanza Error con el mensaje del servidor */
async function api(url, { json, form } = {}) {
  const opt = { method: 'POST' };
  if (json) { opt.headers = { 'Content-Type': 'application/json' }; opt.body = JSON.stringify(json); }
  if (form) opt.body = form;
  let res, data;
  try { res = await fetch(url, opt); data = await res.json(); }
  catch (e) { throw new Error('No se pudo comunicar con el servidor'); }
  if (!res.ok || !data.success) throw new Error(data.error || 'Error inesperado');
  return data;
}

/* Botón con estado de carga */
async function withBusy(btn, fn) {
  const html = btn.innerHTML; btn.disabled = true;
  btn.innerHTML = '<span class="spin"></span> Procesando…';
  try { return await fn(); } finally { btn.disabled = false; btn.innerHTML = html; }
}

/* Dropzone con drag & drop */
function initDropzone(root, onChange) {
  const input = $('input[type=file]', root), nameEl = $('.fname', root), sizeEl = $('.fsize', root);
  const set = () => {
    const f = input.files[0];
    root.classList.toggle('has-file', !!f);
    if (f) { nameEl.textContent = f.name; sizeEl.textContent = fmtBytes(f.size); }
    onChange && onChange(f);
  };
  input.addEventListener('change', set);
  ['dragenter', 'dragover'].forEach((e) => root.addEventListener(e, (ev) => { ev.preventDefault(); root.classList.add('over'); }));
  ['dragleave', 'drop'].forEach((e) => root.addEventListener(e, (ev) => { ev.preventDefault(); root.classList.remove('over'); }));
  root.addEventListener('drop', (ev) => { if (ev.dataTransfer.files.length) { input.files = ev.dataTransfer.files; set(); } });
}

/* Stepper + paneles */
function createSteps(max) {
  let current = 1, reached = 1;
  const go = (n) => {
    current = n; reached = Math.max(reached, n);
    $$('.panel[data-step]').forEach((p) => (p.hidden = +p.dataset.step !== n));
    $$('.stepper li').forEach((li, i) => {
      li.classList.toggle('active', i + 1 === n);
      li.classList.toggle('done', i + 1 < n);
    });
    window.scrollTo({ top: 0, behavior: 'smooth' });
  };
  $$('.stepper li').forEach((li, i) => li.addEventListener('click', () => { if (i + 1 < current) go(i + 1); }));
  go(1);
  return go;
}

/* Segmented control: devuelve value al cambiar */
function initSeg(root, onChange) {
  $$('button', root).forEach((b) => b.addEventListener('click', () => {
    $$('button', root).forEach((x) => x.setAttribute('aria-pressed', x === b));
    root.dataset.value = b.dataset.value; onChange && onChange(b.dataset.value);
  }));
}

/* Tabs */
function initTabs(root) {
  const btns = $$('[role=tab]', root);
  btns.forEach((b) => b.addEventListener('click', () => {
    btns.forEach((x) => { x.setAttribute('aria-selected', x === b); $('#' + x.getAttribute('aria-controls')).hidden = x !== b; });
  }));
}

/* ===== Conexión a BD compartida (Migrar + Script SQL) ===== */
function initConnection() {
  const KEY = 'xs_conn', defaultPorts = { postgresql: '5432', mysql: '3306' };
  const ids = ['dbEngine', 'dbUrl', 'dbFile', 'dbHost', 'dbPort', 'dbName', 'dbUser', 'dbPassword'];
  const listeners = [];

  const applyEngine = () => {
    const m = $('#dbEngine').value;
    $$('.db-field').forEach((el) => (el.hidden = m === 'url' || m === 'sqlite'));
    $$('.db-url').forEach((el) => (el.hidden = m !== 'url'));
    $$('.db-file').forEach((el) => (el.hidden = m !== 'sqlite'));
    $('#dbPort').placeholder = defaultPorts[m] || '';
  };
  const applyMode = (v) => { $('#customConn').hidden = v !== 'custom'; };
  const save = () => {
    try {
      const o = { mode: $('#connMode').dataset.value, ssl: $('#dbSsl').checked };
      ids.forEach((i) => (o[i] = $('#' + i).value));
      sessionStorage.setItem(KEY, JSON.stringify(o));
    } catch {}
    listeners.forEach((f) => f());
  };

  /* Restaurar */
  try {
    const o = JSON.parse(sessionStorage.getItem(KEY) || 'null');
    if (o) {
      ids.forEach((i) => { if (o[i] != null) $('#' + i).value = o[i]; });
      $('#dbSsl').checked = !!o.ssl;
      if (o.mode === 'custom') { $$('#connMode button').forEach((b) => b.setAttribute('aria-pressed', b.dataset.value === 'custom')); $('#connMode').dataset.value = 'custom'; applyMode('custom'); }
    }
  } catch {}

  initSeg($('#connMode'), (v) => { applyMode(v); $('#dbStatus').textContent = ''; save(); });
  $('#dbEngine').addEventListener('change', () => { applyEngine(); save(); });
  [...ids, 'dbSsl'].forEach((i) => $('#' + i).addEventListener('input', save));
  applyEngine();

  const get = () => {
    if ($('#connMode').dataset.value === 'local') return {};
    const engine = $('#dbEngine').value, v = (id) => $('#' + id).value.trim();
    if (engine === 'url') return { url: v('dbUrl') };
    if (engine === 'sqlite') return { engine, database: v('dbFile') };
    return { engine, host: v('dbHost'), port: v('dbPort'), database: v('dbName'), user: v('dbUser'), password: $('#dbPassword').value, ssl: $('#dbSsl').checked };
  };
  /* Motor efectivo (para decidir la traducción de sintaxis) */
  const engine = () => {
    if ($('#connMode').dataset.value === 'local') return 'postgresql';
    const e = $('#dbEngine').value;
    if (e !== 'url') return e;
    const m = $('#dbUrl').value.trim().match(/^([a-z0-9]+)/i);
    return m ? m[1].toLowerCase() : 'postgresql';
  };

  $('#testDbBtn').addEventListener('click', (ev) => withBusy(ev.currentTarget, async () => {
    const st = $('#dbStatus'); st.className = 'small'; st.textContent = '';
    try {
      const d = await api('/db/test', { json: { connection: get() } });
      st.className = 'small pill ok'; st.innerHTML = '<i class="bi bi-check-circle-fill"></i> ' + esc(d.dialect) + ' conectado'; st.title = d.version;
    } catch (err) { st.className = 'small pill err'; st.innerHTML = '<i class="bi bi-x-circle-fill"></i> No se pudo conectar'; toast(err.message, 'err', 9000); }
  }));

  return { get, engine, onChange: (f) => listeners.push(f) };
}
