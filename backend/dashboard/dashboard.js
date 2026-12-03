const $ = (id) => document.getElementById(id);
const labels = {
  consulta: 'Consulta', pedido: 'Pedido', reclamo: 'Reclamo',
  fuera_de_tema: 'Fuera de tema', ofensivo: 'Ofensivo', spam: 'Spam',
};
let token = '';
const pageSize = 10;
const recentPageSize = 3;
const rankings = {};
let recentEvents = [];
let recentPage = 0;

function row(target, name, value, href) {
  const item = document.createElement('div');
  item.className = 'row';
  const title = href ? document.createElement('a') : document.createElement('span');
  title.textContent = name;
  if (href) { title.href = href; title.target = '_blank'; title.rel = 'noopener noreferrer'; }
  const count = document.createElement('b');
  count.textContent = String(value);
  item.append(title, count);
  target.append(item);
}

function empty(target, message) {
  const item = document.createElement('p');
  item.className = 'empty';
  item.textContent = message;
  target.append(item);
}

function showRanking(targetId) {
  const { entries, field, unit, noData, pagerId } = rankings[targetId];
  const target = $(targetId);
  const pager = $(pagerId);
  target.replaceChildren();
  pager.replaceChildren();
  if (!entries.length) { empty(target, noData); return; }
  const pageCount = Math.ceil(entries.length / pageSize);
  const page = Math.min(rankings[targetId].page, pageCount - 1);
  const start = page * pageSize;
  entries.slice(start, start + pageSize).forEach((entry, offset) => {
    const index = start + offset;
    const tag = entries.length === 1 ? 'Única' : index === 0 ? 'Más' : index === entries.length - 1 ? 'Menos' : '';
    row(target, `${tag ? tag + ': ' : ''}${entry.name}`, `${entry[field]} ${unit}`);
  });
  if (pageCount === 1) return;
  const previous = document.createElement('button');
  previous.type = 'button';
  previous.textContent = 'Anterior';
  previous.disabled = page === 0;
  previous.addEventListener('click', () => { rankings[targetId].page = page - 1; showRanking(targetId); });
  const position = document.createElement('span');
  position.textContent = `${start + 1}–${Math.min(start + pageSize, entries.length)} de ${entries.length}`;
  const next = document.createElement('button');
  next.type = 'button';
  next.textContent = 'Siguiente';
  next.disabled = page === pageCount - 1;
  next.addEventListener('click', () => { rankings[targetId].page = page + 1; showRanking(targetId); });
  pager.append(previous, position, next);
}

function ranked(targetId, pagerId, entries, field, unit, noData) {
  rankings[targetId] = { entries, field, unit, noData, pagerId, page: 0 };
  showRanking(targetId);
}

function showRecent() {
  const target = $('recent');
  const pager = $('recent-pager');
  target.replaceChildren();
  pager.replaceChildren();
  if (!recentEvents.length) {
    empty(target, 'Aún no hay predicciones nuevas. El historial inferido no crea eventos; estos aparecen cuando el bot procesa mensajes con el modelo activo.');
    return;
  }
  const pageCount = Math.ceil(recentEvents.length / recentPageSize);
  recentPage = Math.min(recentPage, pageCount - 1);
  const start = recentPage * recentPageSize;
  for (const event of recentEvents.slice(start, start + recentPageSize)) {
    const when = new Date(event.occurred_at * 1000).toLocaleString('es-PE');
    const label = labels[event.intent] || 'Sin clasificación';
    const score = event.confidence == null ? 'sin confianza' : `${Math.round(event.confidence * 100)} %`;
    row(target, `${when} · ${label} · ${event.route} · ${score}`, event.status);
  }
  if (pageCount === 1) return;
  const previous = document.createElement('button');
  previous.type = 'button';
  previous.textContent = 'Anterior';
  previous.disabled = recentPage === 0;
  previous.addEventListener('click', () => { recentPage -= 1; showRecent(); });
  const position = document.createElement('span');
  position.textContent = `${start + 1}–${Math.min(start + recentPageSize, recentEvents.length)} de ${recentEvents.length}`;
  const next = document.createElement('button');
  next.type = 'button';
  next.textContent = 'Siguiente';
  next.disabled = recentPage === pageCount - 1;
  next.addEventListener('click', () => { recentPage += 1; showRecent(); });
  pager.append(previous, position, next);
}

async function get(path) {
  const headers = { 'ngrok-skip-browser-warning': 'true' };
  if (token) headers.Authorization = `Bearer ${token}`;
  const response = await fetch(path, { headers, credentials: 'same-origin', cache: 'no-store' });
  if (response.status === 401) throw new Error('Token incorrecto o sesión vencida.');
  if (!response.ok) throw new Error(`No se pudieron cargar los datos (HTTP ${response.status}).`);
  return response.json();
}

async function loginIfNeeded() {
  const entered = $('token').value.trim();
  if (!entered) return;
  const response = await fetch('/admin/dashboard/login', {
    method: 'POST', credentials: 'same-origin',
    headers: { Authorization: `Bearer ${entered}`, 'ngrok-skip-browser-warning': 'true' },
  });
  if (response.status === 404) { token = entered; return; }
  if (!response.ok) throw new Error('Token incorrecto.');
  $('token').value = '';
  token = '';
}

async function load() {
  $('error').hidden = true;
  $('load').disabled = true;
  try {
    await loginIfNeeded();
    const days = $('days').value;
    const [summary, paused, recent] = await Promise.all([
      get(`/admin/analytics?days=${days}`), get('/admin/analytics/handovers'),
      get('/admin/analytics/recent'),
    ]);
    const [historicalResult, commerceResult] = await Promise.allSettled([
      get(`/admin/analytics/history?days=${days}`),
      get(`/admin/analytics/commerce?days=${days}`),
    ]);
    const historical = historicalResult.status === 'fulfilled' ? historicalResult.value : null;
    const commerce = commerceResult.status === 'fulfilled' ? commerceResult.value : null;
    const selectedHistory = $('source').value === 'history' && historical;
    const active = selectedHistory ? historical : summary;
    $('source-note').textContent = selectedHistory
      ? `Histórico inferido: ${historical.warning}`
      : $('source').value === 'history'
        ? 'El histórico inferido no está disponible; se muestran solo predicciones nuevas del bot.'
        : 'Predicciones nuevas registradas por el bot PROY. No incluyen mensajes anteriores a su activación.';
    $('consultas').textContent = active.intent_conversations.consulta ?? 0;
    $('pedidos').textContent = active.intent_conversations.pedido ?? 0;
    $('reclamos').textContent = active.intent_conversations.reclamo ?? 0;
    $('fallos').textContent = active.model_failures;
    ranked('products', 'products-pager', active.product_interest_conversations, 'conversations', 'conversación(es)',
      'No hay plataformas identificadas en este período.');
    $('intents').replaceChildren();
    for (const [key, label] of Object.entries(labels)) {
      row($('intents'), label, active.intent_conversations[key] ?? 0);
    }
    $('paused').replaceChildren();
    for (const chat of paused) {
      const phone = String(chat.phone || '');
      if (/^[1-9]\d{7,14}$/.test(phone)) {
        row($('paused'), `Contacto terminado en ${phone.slice(-4)}`, 'Abrir', `https://wa.me/${phone}`);
      }
    }
    if (!paused.length) empty($('paused'), 'No hay chats pausados por atención humana.');
    recentEvents = recent;
    recentPage = 0;
    showRecent();
    $('receipt-review').replaceChildren();
    const receipts = commerce?.receipt_review;
    if (receipts?.available) {
      row($('receipt-review'), 'Pendientes de revisión', receipts.counts.pending);
      row($('receipt-review'), 'Aprobados según registro', receipts.counts.approved);
      row($('receipt-review'), 'Rechazados según registro', receipts.counts.rejected);
      $('receipt-note').textContent = receipts.note;
    } else {
      empty($('receipt-review'), 'No se pudieron consultar los comprobantes.');
      $('receipt-note').textContent = 'No se interpreta una consulta fallida como cero comprobantes.';
    }
    if (commerce) {
      $('ventas').textContent = commerce.confirmed_sales;
      $('renovaciones').textContent = commerce.recorded_renewals;
      $('tasa').textContent = commerce.observed_renewal.percent == null
        ? 'Sin datos' : `${commerce.observed_renewal.percent} %`;
      $('sin-plataforma').textContent = commerce.unmapped_sales;
      $('renewal-note').textContent = commerce.observed_renewal.label;
      ranked('sales-products', 'sales-products-pager', commerce.platform_sales, 'confirmed_sales', 'venta(s)',
        'No hay compras con plataforma identificable en este período.');
    } else {
      for (const id of ['ventas', 'renovaciones', 'tasa', 'sin-plataforma']) $(id).textContent = '—';
      ranked('sales-products', 'sales-products-pager', [], 'confirmed_sales', 'venta(s)',
        'No se pudieron consultar las ventas de Supabase.');
    }
    $('foot').textContent = `${active.messages_classified} mensajes en ${days} día(s); `
      + `${active.conversations} conversaciones; ${active.clarifications} aclaraciones. ${active.counting_rule}`;
    $('results').hidden = false;
    $('logout').hidden = false;
    $('access').hidden = token === '';
  } catch (error) {
    $('error').textContent = error.message || 'No se pudo consultar el panel.';
    $('error').hidden = false;
    $('results').hidden = true;
    if (error.message?.includes('Token incorrecto') || error.message?.includes('sesión vencida')) {
      $('access').hidden = false;
      $('logout').hidden = true;
    }
  } finally { $('load').disabled = false; }
}

async function logout() {
  await fetch('/admin/dashboard/logout', { method: 'POST', credentials: 'same-origin' });
  token = '';
  $('token').value = '';
  $('logout').hidden = true;
  $('access').hidden = false;
  $('error').hidden = true;
  $('results').hidden = true;
}

$('load').addEventListener('click', load);
$('logout').addEventListener('click', logout);
$('days').addEventListener('change', load);
$('source').addEventListener('change', load);
$('token').addEventListener('keydown', (event) => { if (event.key === 'Enter') load(); });
async function initialize() {
  try {
    const response = await fetch('/health', {
      headers: { 'ngrok-skip-browser-warning': 'true' }, cache: 'no-store',
    });
    if (response.ok) {
      const health = await response.json();
      if (health.mode === 'live') {
        $('source').value = 'live';
        $('mode-note').textContent = 'Bot activo: las predicciones nuevas aparecen en este panel.';
      } else if (health.mode === 'dashboard_only') {
        $('mode-note').textContent = 'Bot detenido: se muestran datos históricos, sin procesar mensajes nuevos.';
      }
    }
  } catch (_) { /* El panel de datos mostrará el error de conexión. */ }
  await load();
}
initialize();
