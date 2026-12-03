const el = id => document.getElementById(id);
const documentSelect = el('document');
const scenarioSelect = el('scenario');
const labels = {pass: 'Verified', fail: 'Failure', needs_review: 'Needs review', error: 'Error'};
let report;
let base;
let selected;
let expectedDocument;

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}

async function request(url, options) {
  const response = await fetch(url, options);
  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    throw new Error(typeof error.detail === 'string' ? error.detail : `Request failed (${response.status})`);
  }
  return response.json();
}

async function loadScenarios() {
  const id = documentSelect.value;
  expectedDocument = id;
  el('run').disabled = true;
  scenarioSelect.disabled = true;
  scenarioSelect.replaceChildren(new Option('Loading…', ''));
  const scenarios = await request(`/api/documents/${encodeURIComponent(id)}/scenarios`);
  if (id !== expectedDocument) return;
  scenarioSelect.replaceChildren(...scenarios.map(s => new Option(s.label, s.id)));
  scenarioSelect.disabled = false;
  el('run').disabled = false;
}

function displayPage() {
  const page = el('page').value;
  const file = report.pages[page];
  el('sheet').hidden = !file;
  el('no-page').hidden = Boolean(file);
  if (!file) return;
  const url = base + file;
  if (el('document-image').getAttribute('src') !== url) el('document-image').src = url;
  const boxes = report.citations.flatMap((finding, index) => {
    if (String(finding.page) !== page || !finding.bbox || !visible(finding)) return [];
    const [x0, y0, x1, y1] = finding.bbox;
    const button = element('button', '', `mark ${finding.status}${selected === index ? ' selected' : ''}`);
    Object.assign(button.style, {left: `${100*x0}%`, top: `${100*y0}%`,
      width: `${100*(x1-x0)}%`, height: `${100*(y1-y0)}%`});
    button.setAttribute('aria-label', `Show citation ${finding.subject}`);
    button.title = finding.subject;
    button.onclick = () => selectFinding(index);
    return [button];
  });
  el('highlights').replaceChildren(...boxes);
}

function visible(finding) {
  return el('filter').value === 'all' || el('filter').value === finding.status;
}

function displayCitations() {
  const list = report.citations.flatMap((finding, index) => {
    if (!visible(finding)) return [];
    const button = element('button', undefined, 'finding');
    button.type = 'button';
    button.setAttribute('aria-pressed', String(selected === index));
    button.append(element('strong', finding.subject.replaceAll('_', ' ')),
      element('code', finding.claimed ?? '—'), element('span', labels[finding.status], `badge ${finding.status}`));
    button.onclick = () => selectFinding(index);
    return [button];
  });
  el('findings').replaceChildren(...(list.length ? list : [element('p', 'No citations match this filter.')]));
}

function selectFinding(index) {
  selected = index;
  const finding = report.citations[index];
  const detail = el('evidence-detail');
  detail.hidden = false;
  detail.replaceChildren(element('strong', finding.subject),
    element('p', `Claimed ${finding.claimed ?? '—'} · Observed ${finding.observed ?? '—'}`),
    element('p', finding.detail),
    element('p', `Evidence: ${labels[finding.evidence_status]} · Context: ${labels[finding.context_status]}`));
  if (finding.crop) {
    const image = element('img');
    image.src = base + finding.crop;
    image.alt = 'Rendered crop around the claimed location';
    detail.append(image);
  }
  if (report.pages[finding.page]) el('page').value = String(finding.page);
  displayPage();
  displayCitations();
}

function findingEntry(finding) {
  const entry = element('div', undefined, 'entry');
  entry.append(element('strong', finding.subject), element('span', ` · ${labels[finding.status]}`, finding.status));
  if (finding.expression) {
    const values = Object.values(finding.operands);
    let substituted;
    if (finding.expected !== null) {
      if (finding.expression.includes('unit price')) {
        substituted = `${values[0]} × ${values[1]} − ${values[2]}`;
      } else if (finding.expression.includes('invoice discount') || finding.expression.includes('credits − debits')) {
        const operator = finding.expression.includes('invoice discount') ? ['−', '+'] : ['+', '−'];
        substituted = `${values[0]} ${operator[0]} ${values[1]} ${operator[1]} ${values[2]}`;
      } else if (finding.subject === 'total credits' || finding.subject === 'total debits') {
        substituted = values.filter(value => finding.subject === 'total credits' ? !value.startsWith('-') && /[1-9]/.test(value) : value.startsWith('-'))
          .map(value => value.replace(/^-/, '')).join(' + ') || '0';
      } else {
        substituted = values.map(value => value.startsWith('-') ? `(${value})` : value).join(' + ');
      }
    }
    entry.append(element('p', finding.expression),
      element('p', substituted ? `${substituted} = ${finding.expected}` : 'Required operands are missing or unverified.'),
      element('p', `Reported ${finding.reported ?? '—'} · Difference ${finding.difference ?? '—'}`));
  }
  entry.append(element('p', finding.detail));
  return entry;
}

function show(result, job) {
  report = result;
  base = `/api/jobs/${job}/`;
  selected = undefined;
  el('results').hidden = false;
  el('result-name').textContent = report.document_id || 'Verification report';
  el('verdict').className = `badge ${report.status}`;
  el('verdict').textContent = labels[report.status];
  el('download-json').href = base + 'report.json';
  el('download-html').href = base + 'report.html';
  el('page').replaceChildren(...Object.keys(report.pages).map(p => new Option(p, p)));
  el('filter').value = 'all';
  el('evidence-detail').hidden = true;
  el('equations').replaceChildren(...(report.arithmetic.length ? report.arithmetic.map(findingEntry) : [element('p','No equations were evaluated.')]));
  el('completeness').replaceChildren(...[...report.input_findings, ...report.completeness].map(findingEntry));
  displayPage();
  displayCitations();
}

async function run(event) {
  event.preventDefault();
  const data = new FormData(event.currentTarget);
  const buttons = [...document.querySelectorAll('button[type=submit]')];
  buttons.forEach(btn => btn.disabled = true);
  const sampleWasReady = !scenarioSelect.disabled;
  documentSelect.disabled = true;
  scenarioSelect.disabled = true;
  el('results').hidden = true;
  el('progress').textContent = 'Submitting check…';
  try {
    let job = await request('/api/jobs', {method: 'POST', body: data});
    while (job.state === 'queued' || job.state === 'running') {
      el('progress').textContent = job.stage;
      await new Promise(resolve => setTimeout(resolve, 350));
      job = await request(`/api/jobs/${job.id}`);
    }
    el('progress').textContent = job.stage;
    if (job.has_report) show(await request(`/api/jobs/${job.id}/report.json`), job.id);
  } catch (error) {
    el('progress').textContent = error.message;
  } finally {
    buttons.forEach(btn => btn.disabled = false);
    documentSelect.disabled = false;
    scenarioSelect.disabled = !sampleWasReady;
    el('run').disabled = !sampleWasReady;
  }
}

el('check-form').onsubmit = run;
el('upload-form').onsubmit = run;
el('page').onchange = displayPage;
el('filter').onchange = () => {
  if (selected !== undefined && !visible(report.citations[selected])) {
    selected = undefined;
    el('evidence-detail').hidden = true;
  }
  displayPage();
  displayCitations();
};
documentSelect.onchange = () => loadScenarios().catch(error => el('progress').textContent = error.message);
request('/api/documents').then(docs => {
  documentSelect.replaceChildren(...docs.map(doc => new Option(
    `${doc.document_id} · ${doc.quality.replaceAll('_', ' ')}`, doc.document_id)));
  documentSelect.value = 'invoice-001';
  return loadScenarios();
}).catch(error => el('progress').textContent = error.message);
