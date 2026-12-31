'use strict';
const $ = id => document.getElementById(id);
// 드라이브에서 온 글자는 모두 textContent 로만 넣는다.
function el(tag, props = {}, ...kids) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) k in n ? n[k] = v : n.setAttribute(k, v);
  n.append(...kids.filter(Boolean));
  return n;
}
const safe = u => /^https:\/\//.test(u) ? u : '#';
const ext = (label, url) => el('a', { href: safe(url), target: '_blank', rel: 'noopener', textContent: label });
const first = t => (t || '').split('\n')[0];
const who = x => x.doc ? [x.subject || '수업 웹앱', x.teacher && `${x.teacher} 선생님`].filter(Boolean).join(', ')
  : x.app ? (x.teacher ? `행정, ${x.teacher} 선생님 제작` : '행정') : `${x.grades.join('·')}학년 ${x.subject}, ${x.teacher} 선생님`;

// 교과마다 색 하나. 카드 바탕, 필터 점, 상세 머리에 같이 쓴다.
const COLORS = { '행정': '#c9d3e6', '국어': '#ff9079', '영어': '#7fb0ff', '수학': '#ffd452', '과학': '#62d2a8', '사회': '#c2a8ff',
  '정보': '#7edbf2', '예술·체육': '#ffa3cd', '특강·프로젝트': '#ffb866', '수업 웹앱': '#bfe070' };
const tint = (n, x) => { n.style.setProperty('--c', COLORS[x.group] || '#d9dce3'); return n; };
const go = x => { if (x.app) window.open(safe(x.links[0].url), '_blank', 'noopener'); else location.hash = x.id; };

let items = [], view = 'all', group = '';

function matches(x, ignoreGroup) {
  const q = $('q').value.trim().toLowerCase().split(/\s+/).filter(Boolean);
  const admin = x.group === '행정';
  return (ignoreGroup || !group || x.group === group)
    && (!$('fGrade').value || x.grades.includes($('fGrade').value))
    && (!$('fTool').value || x.tools.includes($('fTool').value))
    && (view !== 'web' || x.links.length) && (view !== 'prompt' || x.prompt)
    && (view !== 'class' || !admin) && (view !== 'admin' || admin)
    && q.every(w => x.text.includes(w));
}

function block(x) {
  const pic = tint(el('span', { className: 'block' }), x);
  const name = () => pic.replaceChildren(el('strong', { textContent: x.app ? x.title : x.subject }));
  if (x.cover) pic.append(el('img', { src: x.cover, alt: '', onerror: name })); else name();
  return pic;
}

function card(x) {
  const title = x.app ? ext(x.title, x.links[0].url)
    : el('button', { type: 'button', textContent: first(x.topic), onclick: () => go(x) });
  return el('article', { className: 'card' }, block(x),
    el('p', { className: 'meta', textContent: who(x) }), el('h3', {}, title),
    el('p', { className: 'sum', textContent: x.app ? x.summary : x.tools.join(', ') }),
    !x.app && x.links.length ? el('div', { className: 'open' }, ...x.links.map(l => ext(l.label, l.url))) : null);
}

function picks() {
  const pool = items.filter(x => x.cover && x.group !== '행정').sort(() => Math.random() - .5);
  const chosen = [];
  for (const x of pool) if (chosen.length < 3 && !chosen.some(c => c.group === x.group)) chosen.push(x);
  $('picks').replaceChildren(...chosen.map(x => tint(el('button', { type: 'button', className: 'pick', 'aria-label': x.title || first(x.topic), onclick: () => go(x) }, block(x)), x)));
}

function chips() {
  const seen = items.filter(x => matches(x, true));
  const names = Object.keys(COLORS).concat(items.map(x => x.group)).filter((g, i, a) => a.indexOf(g) === i && (g === group || seen.some(x => x.group === g)));
  $('chips').replaceChildren(...names.map(g => tint(el('button', { type: 'button', textContent: `${g} ${seen.filter(x => x.group === g).length}`,
    'aria-pressed': String(g === group), onclick: () => { group = g === group ? '' : g; render(); } }), { group: g })));
}

function copyBtn(text) {
  return el('button', { type: 'button', className: 'ghost', textContent: '프롬프트 복사', onclick: async e => {
    const b = e.currentTarget;
    try { await navigator.clipboard.writeText(text); b.textContent = '복사했습니다'; } catch { b.textContent = '복사하지 못했습니다'; }
    setTimeout(() => { b.textContent = '프롬프트 복사'; }, 1800);
  } });
}

function render() {
  chips();
  const found = items.filter(x => matches(x));
  $('status').textContent = view === 'prompt' ? `실제 수업에 쓴 프롬프트 ${found.length}건` : `${found.length}건`;
  for (const b of $('tabs').children) b.setAttribute('aria-pressed', b.dataset.view === view);
  if (!found.length) {
    $('list').replaceChildren(el('div', { className: 'empty' }, el('p', { textContent: '조건에 맞는 자료가 없습니다.' }),
      el('button', { type: 'button', className: 'ghost', textContent: '조건 지우기', onclick: reset })));
    return;
  }
  if (view === 'prompt') {
    $('list').replaceChildren(el('div', { className: 'prompts' }, ...found.map(x => tint(el('article', {},
      el('p', { className: 'meta', textContent: `${who(x)} · ${x.tools.join(', ')}` }),
      el('h3', { textContent: first(x.topic) }), el('p', { className: 'ptext', tabIndex: 0, textContent: x.prompt }),
      el('div', { className: 'row' }, copyBtn(x.prompt),
        el('button', { type: 'button', className: 'ghost', textContent: '수업 보기', onclick: () => go(x) }))), x))));
    return;
  }
  const part = (name, list) => list.length ? el('section', {}, el('h2', {}, name, el('small', { textContent: list.length })),
    el('div', { className: name === '행정' ? 'grid admin' : 'grid' }, ...list.map(card))) : null;
  $('list').replaceChildren(...[part('행정', found.filter(x => x.group === '행정')), part('수업', found.filter(x => x.group !== '행정'))].filter(Boolean));
}

function reset() {
  for (const i of ['q', 'fGrade', 'fTool']) $(i).value = '';
  view = 'all'; group = ''; render();
}

function openDetail(x) {
  const sec = (h, t) => t ? [el('h3', { textContent: h }), el('p', { className: 'txt', textContent: t })] : [];
  $('dBody').replaceChildren(
    el('button', { className: 'close', type: 'button', 'aria-label': '닫기', textContent: '×', onclick: () => $('detail').close() }),
    tint(el('div', { className: 'head' },
      el('p', { textContent: who(x) }), el('h2', { id: 'dTitle', textContent: x.topic }),
      el('p', { textContent: [x.tools.join(', '), x.date, x.periods].filter(Boolean).map(s => s.replace(/\s+/g, ' ')).join(' · ') })), x),
    el('div', { className: 'pad' },
    x.links.length ? el('div', { className: 'open' }, ...x.links.map(l => ext(l.label, l.url))) : null,
    ...sec('수업 목표', x.goal), ...sec('AI를 쓴 이유', x.why),
    ...(x.flow.length ? [el('h3', { textContent: '수업 흐름' }), el('ul', { className: 'flow' }, ...x.flow.map(f => el('li', {},
      el('b', {}, f.step, el('small', { textContent: f.time })), el('p', { textContent: f.act }), el('p', { textContent: f.ai }))))] : []),
    ...(x.prompt ? [el('h3', { textContent: '대표 프롬프트' }), el('div', { className: 'box' },
      el('p', { className: 'txt', style: 'margin-bottom:14px', textContent: x.prompt }), copyBtn(x.prompt))] : []),
    ...(x.files.length ? [el('h3', { textContent: '수업자료' }), el('ul', { className: 'files' }, ...x.files.map(f => {
      const a = ext('', f.url); a.append(el('span', { textContent: f.kind }), f.title); return el('li', {}, a);
    }))] : []),
    ...sec('교사의 활용', x.teacherUse), ...sec('학생의 활용', x.studentUse), ...sec('결과물', x.result),
    ...sec('수업 효과', x.effect), ...sec('어려웠던 점', x.hard), ...sec('다른 선생님께 권하는 방법', x.tips), ...sec('성취기준', x.standard)));
  if (!$('detail').open) $('detail').showModal();
  $('detail').scrollTop = 0;
}

function route() {
  const x = items.find(i => !i.app && i.id === location.hash.slice(1));
  if (x) openDetail(x); else if ($('detail').open) $('detail').close();
}

async function start() {
  const get = async f => { const r = await fetch(f, { cache: 'no-cache' }); if (!r.ok) throw new Error(f); return r.json(); };
  const [data, apps] = await Promise.all([get('data/archive.json'), get('data/apps.json')]);
  items = [
    ...apps.map(a => ({ ...a, app: true, grades: [], tools: a.tools || [], links: [{ label: a.title, url: a.url }], files: [] })),
    ...(data.links || []).map(l => ({ ...l, title: l.title || '수업 웹페이지', app: true, doc: true, grades: [], tools: [], files: [],
      links: [{ label: l.title, url: l.url }] })),
    ...data.lessons];
  for (const x of items) x.text = [x.title, x.summary, x.subject, x.group, x.teacher, x.topic, x.goal, x.prompt, x.teacherUse, x.tips,
    x.tools.join(' '), ...x.links.map(l => l.label), ...x.files.map(f => f.title)].join(' ').toLowerCase();
  const fill = (id, vals) => $(id).append(...[...new Set(vals)].sort((a, b) => a.localeCompare(b, 'ko')).map(v => el('option', { value: v, textContent: v })));
  fill('fTool', items.flatMap(x => x.tools));
  const teachers = new Set(items.map(x => x.teacher).filter(Boolean)).size;
  $('count').textContent = `선생님 ${teachers}분이 만든 자료 ${items.length}건을 한곳에 모았습니다.`;
  $('checked').textContent = `드라이브 확인 ${data.checked}`;
  if (data.submitUrl) { $('submit').href = safe(data.submitUrl); $('submit').hidden = false; }
  picks(); render(); route();
}

$('searchForm').onsubmit = e => e.preventDefault();
$('q').oninput = render;
for (const i of ['fGrade', 'fTool']) $(i).onchange = render;
$('tabs').onclick = e => { const v = e.target.dataset.view; if (v) { view = v; group = ''; render(); } };
$('howBtn').onclick = () => $('how').showModal();
document.querySelector('[data-close]').onclick = () => $('how').close();
for (const d of document.querySelectorAll('dialog')) d.onclick = e => { if (e.target === d) d.close(); };
$('detail').onclose = () => { if (location.hash) history.replaceState(null, '', location.pathname + location.search); };
addEventListener('hashchange', route);
start().catch(e => { console.error(e); $('status').textContent = '자료를 불러오지 못했습니다. 잠시 뒤 새로 고쳐 주세요.'; });
