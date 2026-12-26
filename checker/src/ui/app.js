'use strict';
// Explorer in plain JavaScript. Hash paths and the JSON API follow Stateright-TL's ui/app.js.
const byId = id => document.getElementById(id);
const cache = new Map();
let steps = [{ action: 'Pre-init', path: '', state: 'Choose an initial state to begin.' }];
let selection = 0;
let navigation = 0;

function element(tag, text, className = '') {
  const item = document.createElement(tag);
  item.textContent = text;
  item.className = className;
  return item;
}

function link(text, hash) {
  const a = element('a', text);
  a.href = '#/steps' + hash;
  return a;
}

function showProperties(id, properties) {
  const list = byId(id);
  list.replaceChildren();
  for (const { name, verdict, path, loopStart } of properties) {
    const li = element('li', name);
    li.append(element('strong', verdict, verdict));
    if (path != null) {
      li.append(link(verdict === 'Violated' ? 'Counterexample' : 'Example', '/' + path));
    }
    // Step 1 is Pre-init, step 2 is state 0.
    if (loopStart != null) li.append(element('small', 'Cycle starts at step ' + (loopStart + 2)));
    list.append(li);
  }
}

async function request(url) {
  const response = await fetch(url, { cache: 'no-store' });
  if (!response.ok) throw new Error((await response.text()) || 'Unavailable path');
  return response.json();
}

async function refresh() {
  try {
    const { model, check } = await request('/.status');
    byId('model').textContent = model.replace(/[0-9A-Za-z_]+::/g, '');
    if (!check) return;
    byId('check').hidden = false;
    byId('status').textContent = check.status;
    const counts = [check.states.toLocaleString() + ' states'];
    if (check.unique != null) counts.push(check.unique.toLocaleString() + ' unique');
    counts.push('depth ' + check.depth);
    byId('counts').textContent = counts.join(' · ');
    showProperties('discoveries', check.properties);
    if (!check.running) return;
  } catch {
    byId('model').textContent = 'Reconnecting…';
  }
  setTimeout(refresh, 1000);
}

async function choices(path) {
  if (!cache.has(path)) {
    const pending = request('/.states' + path).then(rows => rows.map(row => ({
      ...row, path: path + '/' + row.actionIndex, action: row.action ?? 'Init ' + row.actionIndex
    })));
    cache.set(path, pending);
    pending.catch(() => cache.delete(path));
  }
  return cache.get(path);
}

function renderState() {
  const step = steps[selection];
  byId('state').textContent = byId('complete').checked ? step.state : (step.outcome ?? step.state);
  byId('state').classList.toggle('compact', byId('compact').checked);
}

function render(next) {
  const step = steps[selection];
  const path = byId('path');
  path.replaceChildren();
  for (const [i, row] of steps.entries()) {
    const a = link(row.action, offsetPath(i));
    if (i === selection) a.setAttribute('aria-current', 'step');
    else if (row.state === step.state) a.classList.add('same');
    const item = document.createElement('li');
    item.append(a);
    path.append(item);
  }
  path.querySelector('[aria-current]').scrollIntoView({ block: 'nearest' });
  const choices = byId('choices');
  choices.replaceChildren();
  for (const row of next) {
    if (row.state === undefined) {
      choices.append(element('li', row.action + ' (ignored)', 'ignored'));
      continue;
    }
    const item = document.createElement('li');
    const a = link(row.action, row.path);
    if (row.state === step.state) a.classList.add('same');
    item.append(a);
    choices.append(item);
  }
  if (!next.length) choices.append(element('li', 'No actions available.', 'ignored'));
  byId('verdicts').hidden = !step.properties?.length;
  showProperties('local', step.properties || []);
  byId('diagram').hidden = !step.svg;
  // Display SVG in an image context, never as active markup inside this document.
  if (step.svg) byId('diagram').querySelector('img').src =
    'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(step.svg);
  renderState();
}

function offsetPath(index) {
  return steps[steps.length - 1].path + '?offset=' + (steps.length - 1 - index);
}

async function navigate() {
  const current = ++navigation;
  const error = byId('error');
  try {
    const [path, params] = (location.hash || '#/steps').split('?');
    if (!/^#\/steps(?:\/\d+)*$/.test(path)) throw new Error('Invalid action path.');
    const offset = Number(new URLSearchParams(params).get('offset'));
    const indices = path.split('/').slice(2);
    if (!Number.isInteger(offset) || offset < 0 || offset > indices.length) {
      throw new Error('Invalid step offset.');
    }
    const trail = [steps[0]];
    for (const index of indices) {
      const rows = await choices(trail[trail.length - 1].path);
      if (current !== navigation) return;
      const row = rows.find(r => r.actionIndex === Number(index));
      if (!row) throw new Error('No such action on this path.');
      // Simulation discoveries sometimes include an ignored action, which repeats the state.
      if (row.state === undefined) {
        trail.push({ ...trail[trail.length - 1], path: row.path,
          action: row.action + ' (ignored)', outcome: undefined });
      } else trail.push(row);
    }
    const selected = indices.length - offset;
    const next = await choices(trail[selected].path);
    if (current !== navigation) return;
    error.hidden = true;
    steps = trail;
    selection = selected;
    render(next);
  } catch (err) {
    if (current !== navigation) return;
    error.hidden = false;
    error.textContent = err.message;
  }
}

window.addEventListener('hashchange', navigate);
window.addEventListener('keydown', event => {
  if (event.target.tagName === 'INPUT' || event.altKey || event.ctrlKey || event.metaKey) return;
  const delta = { ArrowUp: -1, k: -1, ArrowDown: 1, j: 1 }[event.key];
  if (!delta) return;
  event.preventDefault();
  if (steps[selection + delta]) location.hash = '#/steps' + offsetPath(selection + delta);
});
byId('complete').addEventListener('change', renderState);
byId('compact').addEventListener('change', renderState);
byId('trace-file').addEventListener('change', async event => {
  const stem = byId('trace-prefix');
  const loop = byId('trace-cycle');
  loop.textContent = '';
  try {
    const trace = JSON.parse(await event.target.files[0].text());
    if (trace.schema !== 'stateright.trace/1' || !Array.isArray(trace.prefix) ||
        !Array.isArray(trace.cycle) || !Object.hasOwn(trace, 'start')) throw new Error();
    stem.textContent = ['Prefix', trace.start, ...trace.prefix].join('\n');
    loop.textContent = trace.cycle.length ? ['Repeat forever', ...trace.cycle].join('\n') : 'End';
  } catch {
    stem.textContent = 'Invalid temporal trace';
  }
});

refresh();
navigate();
