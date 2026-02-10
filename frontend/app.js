const API_BASE = ''; // same origin when served from backend

const form = document.getElementById('incident-form');
const submitBtn = document.getElementById('submit-btn');
const resultCard = document.getElementById('result-card');
const resultContent = document.getElementById('result-content');
const copyStatusBtn = document.getElementById('copy-status');
const newIncidentBtn = document.getElementById('new-incident');
const incidentsList = document.getElementById('incidents-list');
const incidentsEmpty = document.getElementById('incidents-empty');

let lastAnalysis = null;

form.addEventListener('submit', async (e) => {
  e.preventDefault();
  const payload = {
    title: document.getElementById('title').value.trim(),
    description: document.getElementById('description').value.trim() || null,
    service: document.getElementById('service').value.trim() || null,
    source: document.getElementById('source').value.trim() || null,
  };

  submitBtn.disabled = true;
  submitBtn.classList.add('loading');

  try {
    const res = await fetch(`${API_BASE}/api/analyze`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    if (!res.ok) throw new Error(await res.text());
    const analysis = await res.json();
    lastAnalysis = analysis;
    renderAnalysis(analysis);
    resultCard.classList.remove('hidden');
    resultCard.scrollIntoView({ behavior: 'smooth', block: 'start' });

    const createRes = await fetch(`${API_BASE}/api/incidents`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    if (createRes.ok) loadIncidents();
  } catch (err) {
    resultContent.innerHTML = `<p class="muted">Error: ${err.message}. Is the backend running on ${API_BASE}?</p>`;
    resultCard.classList.remove('hidden');
  } finally {
    submitBtn.disabled = false;
    submitBtn.classList.remove('loading');
  }
});

function renderAnalysis(a) {
  let html = `<span class="severity ${a.suggested_severity}">${a.suggested_severity}</span>`;
  html += `<div class="block"><h3>Summary</h3><p>${escapeHtml(a.summary)}</p></div>`;
  html += `<div class="block"><h3>Impact</h3><p>${escapeHtml(a.impact_assessment)}</p></div>`;
  if (a.likely_areas?.length) {
    html += `<div class="block"><h3>Likely areas</h3><ul>${a.likely_areas.map(x => `<li>${escapeHtml(x)}</li>`).join('')}</ul></div>`;
  }
  if (a.immediate_actions?.length) {
    html += `<div class="block"><h3>Immediate actions</h3><ul>${a.immediate_actions.map(x => `<li>${escapeHtml(x)}</li>`).join('')}</ul></div>`;
  }
  if (a.runbook_suggestions?.length) {
    html += `<div class="block"><h3>Runbook suggestions</h3>`;
    a.runbook_suggestions.forEach(r => {
      html += `<div class="runbook"><strong>${escapeHtml(r.name)}</strong><p>${escapeHtml(r.description)}</p>`;
      if (r.commands_or_steps?.length) {
        html += `<div class="steps">${r.commands_or_steps.map(s => escapeHtml(s)).join('<br>')}</div>`;
      }
      html += `</div>`;
    });
    html += `</div>`;
  }
  if (a.status_update_draft) {
    html += `<div class="block"><h3>Status draft</h3><p id="status-draft">${escapeHtml(a.status_update_draft)}</p></div>`;
  }
  if (a.confidence_note) {
    html += `<div class="block"><h3>Note</h3><p class="muted">${escapeHtml(a.confidence_note)}</p></div>`;
  }
  resultContent.innerHTML = html;
}

function escapeHtml(s) {
  if (!s) return '';
  const div = document.createElement('div');
  div.textContent = s;
  return div.innerHTML;
}

copyStatusBtn.addEventListener('click', () => {
  const el = document.getElementById('status-draft');
  const text = el ? el.textContent : (lastAnalysis?.status_update_draft || '');
  if (text && navigator.clipboard) {
    navigator.clipboard.writeText(text);
    copyStatusBtn.textContent = 'Copied!';
    setTimeout(() => { copyStatusBtn.textContent = 'Copy status draft'; }, 2000);
  }
});

newIncidentBtn.addEventListener('click', () => {
  resultCard.classList.add('hidden');
  form.reset();
});

async function loadIncidents() {
  try {
    const res = await fetch(`${API_BASE}/api/incidents`);
    if (!res.ok) return;
    const list = await res.json();
    if (list.length === 0) {
      incidentsEmpty.classList.remove('hidden');
      incidentsList.querySelectorAll('.incident-item').forEach(el => el.remove());
      return;
    }
    incidentsEmpty.classList.add('hidden');
    incidentsList.querySelectorAll('.incident-item').forEach(el => el.remove());
    list.forEach(inc => {
      const div = document.createElement('div');
      div.className = 'incident-item';
      div.innerHTML = `
        <div>
          <span class="id">#${escapeHtml(inc.id)}</span>
          <span class="title">${escapeHtml(inc.title)}</span>
        </div>
        <button type="button" data-id="${escapeHtml(inc.id)}">Analyze</button>
      `;
      div.querySelector('button').addEventListener('click', () => {
        document.getElementById('title').value = inc.title;
        document.getElementById('description').value = inc.description || '';
        document.getElementById('service').value = inc.service || '';
        document.getElementById('source').value = inc.source || '';
        fetch(`${API_BASE}/api/incidents/${inc.id}/analyze`)
          .then(r => r.json())
          .then(analysis => {
            lastAnalysis = analysis;
            renderAnalysis(analysis);
            resultCard.classList.remove('hidden');
            resultCard.scrollIntoView({ behavior: 'smooth', block: 'start' });
          })
          .catch(console.error);
      });
      incidentsList.appendChild(div);
    });
  } catch (_) {}
}

loadIncidents();
