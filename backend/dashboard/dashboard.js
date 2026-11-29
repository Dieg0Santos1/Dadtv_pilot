const $ = (id) => document.getElementById(id);
const labels = {
  consulta: 'Consulta', pedido: 'Pedido', reclamo: 'Reclamo',
  fuera_de_tema: 'Fuera de tema', ofensivo: 'Ofensivo', spam: 'Spam',
};
let token = '';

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

function empty(target, text) {
  const p = document.createElement('p');
  p.className = 'empty';
  p.textContent = text;
  target.append(p);
}

async function get(path) {
  const response = await fetch(path, {
    headers: { Authorization: `Bearer ${token}`, 'ngrok-skip-browser-warning': 'true' },
    cache: 'no-store',
  });
  if (response.status === 401) throw new Error('Token incorrecto o vencido.');
  if (!response.ok) throw new Error(`No se pudieron cargar los datos (HTTP ${response.status}).`);
  return response.json();
}

async function load() {
  token = $('token').value.trim();
  $('error').hidden = true;
  if (!token) { $('error').textContent = 'Ingresa el token administrativo.'; $('error').hidden = false; return; }
  $('load').disabled = true;
  try {
    const days = $('days').value;
    const [summary, paused, recent] = await Promise.all([
      get(`/admin/analytics?days=${days}`), get('/admin/analytics/handovers'),
      get('/admin/analytics/recent'),
    ]);
    $('consultas').textContent = summary.intent_conversations.consulta ?? 0;
    $('pedidos').textContent = summary.intent_conversations.pedido ?? 0;
    $('reclamos').textContent = summary.intent_conversations.reclamo ?? 0;
    $('fallos').textContent = summary.model_failures;
    for (const id of ['products', 'intents', 'paused', 'recent']) $(id).replaceChildren();
    for (const product of summary.product_interest_conversations) {
      row($('products'), product.name, product.conversations);
    }
    if (!summary.product_interest_conversations.length) empty($('products'), 'Aún no hay consultas sobre productos identificados en este período.');
    for (const [key, label] of Object.entries(labels)) {
      row($('intents'), label, summary.intent_conversations[key] ?? 0);
    }
    for (const chat of paused) {
      const phone = String(chat.phone || '');
      if (/^[1-9]\d{7,14}$/.test(phone)) {
        row($('paused'), `Contacto terminado en ${phone.slice(-4)}`, 'Abrir', `https://wa.me/${phone}`);
      }
    }
    if (!paused.length) empty($('paused'), 'No hay chats pausados por atención humana.');
    for (const event of recent) {
      const when = new Date(event.occurred_at * 1000).toLocaleString('es-PE');
      const label = labels[event.intent] || 'Sin clasificación';
      const score = event.confidence == null ? 'sin confianza' : `${Math.round(event.confidence * 100)} %`;
      row($('recent'), `${when} · ${label} · ${event.route} · ${score}`, event.status);
    }
    if (!recent.length) empty($('recent'), 'Aún no hay predicciones registradas.');
    $('foot').textContent = `${summary.messages_classified} mensajes procesados en ${days} día(s); ${summary.conversations} conversaciones; ${summary.clarifications} solicitudes de aclaración. ${summary.counting_rule}`;
    $('results').hidden = false;
  } catch (error) {
    $('error').textContent = error.message || 'No se pudo consultar el panel.';
    $('error').hidden = false;
    $('results').hidden = true;
  } finally { $('load').disabled = false; }
}

$('load').addEventListener('click', load);
$('days').addEventListener('change', () => { if (token) load(); });
$('token').addEventListener('keydown', (event) => { if (event.key === 'Enter') load(); });
