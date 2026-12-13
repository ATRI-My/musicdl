'use strict';

/* ------------------------------------------------------------------ */
/* state + refs                                                        */
/* ------------------------------------------------------------------ */
const $ = (s) => document.querySelector(s);
const audio = $('#audio');
const tracks = new Map();          // token -> payload
let queue = [];                    // ordered tokens (play order)
let currentToken = null;
let searchES = null;
let allSources = [];               // full catalog from /api/sources
let sourceGroups = [];             // group metadata from /api/sources
let selected = new Set();          // enabled source ids
const SOURCE_STORAGE_KEY = 'musicdl.sources';
let favoritesByKey = new Map();    // favorite_key -> favorite payload

/* player preferences */
const PLAY_MODE_KEY = 'musicdl.playmode';
const VOLUME_KEY = 'musicdl.volume';
const MUTED_KEY = 'musicdl.muted';
const PLAY_MODES = ['order', 'single', 'shuffle'];
const MODE_META = {
  order: {
    title: '顺序播放',
    icon: `<svg viewBox="0 0 24 24" width="18" height="18"><path d="M4 6h11M4 12h11M4 18h7" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/><path d="M17 15l4 3-4 3z" fill="currentColor"/></svg>`,
  },
  single: {
    title: '单曲循环',
    icon: `<svg viewBox="0 0 24 24" width="18" height="18"><path d="M17 2l4 4-4 4M3 11V9a4 4 0 0 1 4-4h14M7 22l-4-4 4-4M21 13v2a4 4 0 0 1-4 4H3" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/><path d="M11 10l2-1v7" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>`,
  },
  shuffle: {
    title: '随机播放',
    icon: `<svg viewBox="0 0 24 24" width="18" height="18"><path d="M16 3h5v5M4 20L21 3M21 16v5h-5M15 15l6 6M4 4l5 5" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>`,
  },
};
let playMode = 'order';
let shuffleHistory = [];           // tokens played before, for shuffle "prev"
let savedVolume = 0.75;
let savedMuted = false;
try {
  const savedMode = localStorage.getItem(PLAY_MODE_KEY);
  if (PLAY_MODES.includes(savedMode)) playMode = savedMode;
  const v = parseFloat(localStorage.getItem(VOLUME_KEY));
  if (isFinite(v)) savedVolume = Math.min(1, Math.max(0, v));
  savedMuted = localStorage.getItem(MUTED_KEY) === '1';
} catch (_) {}

/* ------------------------------------------------------------------ */
/* sources: catalog panel + chips                                      */
/* ------------------------------------------------------------------ */
function sourceById(id) { return allSources.find(s => s.id === id); }
function labelOf(id) { const s = sourceById(id); return s ? s.label : id; }

async function loadSources() {
  let data;
  try {
    data = await fetch('/api/sources').then(r => r.json());
  } catch (_) {
    toast('音源列表加载失败，请刷新重试');
    return;
  }
  allSources = data.sources || [];
  sourceGroups = data.groups || [];
  const byId = new Map(allSources.map(s => [s.id, s]));
  const defaults = allSources.filter(s => s.default && s.selectable).map(s => s.id);
  let saved = [];
  try { saved = JSON.parse(localStorage.getItem(SOURCE_STORAGE_KEY) || '[]'); } catch (_) {}
  const validSaved = saved.filter(id => byId.get(id) && byId.get(id).selectable);
  selected = new Set(validSaved.length ? validSaved : defaults);
  renderSourcePanel();
  renderChips();
  const alertEl = $('#credAlert');
  if (alertEl) {
    const needsCredential = allSources.some(s =>
      s.auth === 'required' && s.has_credentials && s.playable && !s.configured);
    alertEl.hidden = !needsCredential;
  }
}

function persistSources() {
  try { localStorage.setItem(SOURCE_STORAGE_KEY, JSON.stringify([...selected])); } catch (_) {}
}

function renderChips() {
  const wrap = $('#chips');
  wrap.innerHTML = '';
  [...selected].forEach(id => {
    const s = sourceById(id);
    if (!s || !s.selectable) return;
    const chip = document.createElement('button');
    chip.type = 'button';
    chip.className = 'chip on';
    chip.dataset.id = id;
    chip.innerHTML = `<span class="dot"></span>${esc(s.label)}`;
    chip.title = '点击打开音源设置';
    chip.onclick = openSourcePanel;
    wrap.appendChild(chip);
  });
  const countEl = $('#srcCount');
  if (countEl) countEl.textContent = activeSources().length;
}

function renderSourcePanel() {
  const body = $('#srcBody');
  if (!body) return;
  body.innerHTML = '';
  sourceGroups.forEach(g => {
    const items = allSources.filter(s => s.group === g.id);
    if (!items.length) return;
    const details = document.createElement('details');
    details.className = 'src-group';
    if (g.default_open || items.some(s => selected.has(s.id))) details.open = true;
    const summary = document.createElement('summary');
    summary.innerHTML = `<span>${esc(g.label)}</span><span class="src-group-count">${items.length}</span>`;
    details.appendChild(summary);
    if (g.note) {
      const note = document.createElement('div');
      note.className = 'src-group-note';
      note.textContent = g.note;
      details.appendChild(note);
    }
    const list = document.createElement('div');
    list.className = 'src-list';
    items.forEach(s => {
      const row = document.createElement('label');
      row.className = 'src-item' + (s.selectable ? '' : ' disabled');
      const cb = document.createElement('input');
      cb.type = 'checkbox';
      cb.checked = selected.has(s.id);
      cb.disabled = !s.selectable;
      cb.onchange = () => {
        if (cb.checked) {
          selected.add(s.id);
        } else {
          if (activeSources().length <= 1) { cb.checked = true; toast('至少保留一个可用音源'); return; }
          selected.delete(s.id);
        }
        persistSources();
        renderChips();
      };
      const name = document.createElement('span');
      name.className = 'src-name';
      name.textContent = s.label;
      row.appendChild(cb);
      row.appendChild(name);
      const badges = [];
      if (s.kind === 'audiobook') badges.push('有声书');
      else if (!s.playable) badges.push('不可播放');
      if (s.auth === 'required' && !s.configured) badges.push(s.has_credentials ? '需登录' : '需外部服务');
      if (s.tools) badges.push('需工具');
      badges.forEach(b => {
        const el = document.createElement('span');
        el.className = 'src-badge';
        el.textContent = b;
        row.appendChild(el);
      });
      if (!s.selectable && s.note) {
        const why = document.createElement('span');
        why.className = 'src-why';
        why.textContent = s.note;
        row.appendChild(why);
      }
      row.title = s.note || s.label;
      list.appendChild(row);
    });
    details.appendChild(list);
    body.appendChild(details);
  });
}

function openSourcePanel() {
  $('#srcPanel').classList.add('open');
  $('#credPanel').classList.remove('open');
  $('#lyricsPanel').classList.remove('open');
  $('#dlDrawer').classList.remove('open');
  $('#favDrawer').classList.remove('open');
}

function activeSources() {
  return [...selected].filter(id => { const s = sourceById(id); return s && s.selectable; });
}

/* ------------------------------------------------------------------ */
/* credentials / login                                                 */
/* ------------------------------------------------------------------ */
let credentials = [];

async function loadCredentials() {
  try {
    credentials = await fetch('/api/credentials').then(r => r.json());
  } catch (_) {
    toast('凭据列表加载失败');
    return;
  }
  renderCredentialPanel();
}

function openCredPanel() {
  $('#credPanel').classList.add('open');
  $('#srcPanel').classList.remove('open');
  $('#lyricsPanel').classList.remove('open');
  $('#dlDrawer').classList.remove('open');
  $('#favDrawer').classList.remove('open');
  loadCredentials();
}

function credentialGroups() {
  const order = sourceGroups.length
    ? sourceGroups.map(g => g.id)
    : [...new Set(credentials.map(c => c.group))];
  return order.map(id => {
    const meta = sourceGroups.find(g => g.id === id) || { id, label: id };
    return { id, label: meta.label, items: credentials.filter(c => c.group === id) };
  }).filter(g => g.items.length);
}

function renderCredentialPanel() {
  const body = $('#credBody');
  if (!body) return;
  body.innerHTML = '';
  if (!credentials.length) {
    body.innerHTML = '<div class="cred-empty">暂无可配置凭据的音源</div>';
    return;
  }
  credentialGroups().forEach(g => {
    const section = document.createElement('details');
    section.className = 'src-group';
    section.open = true;
    const summary = document.createElement('summary');
    summary.innerHTML = `<span>${esc(g.label)}</span><span class="src-group-count">${g.items.length}</span>`;
    section.appendChild(summary);
    const list = document.createElement('div');
    list.className = 'src-list';
    g.items.forEach(item => list.appendChild(credentialRow(item)));
    section.appendChild(list);
    body.appendChild(section);
  });
}

function credentialRow(item) {
  const wrap = document.createElement('div');
  wrap.className = 'cred-item';

  const row = document.createElement('div');
  row.className = 'cred-row';
  const name = document.createElement('span');
  name.className = 'cred-name';
  name.textContent = item.label;
  row.appendChild(name);
  if (item.required) {
    const req = document.createElement('span');
    req.className = 'cred-req';
    req.textContent = '必需';
    row.appendChild(req);
  }
  if (!item.playable) {
    const warn = document.createElement('span');
    warn.className = 'cred-warn';
    warn.textContent = '不可播放';
    row.appendChild(warn);
  }
  const status = document.createElement('span');
  status.className = 'cred-status ' + (item.configured ? 'on' : 'off');
  status.textContent = item.configured ? '已配置' : '未配置';
  row.appendChild(status);
  const edit = document.createElement('button');
  edit.type = 'button';
  edit.className = 'cred-edit';
  edit.textContent = '编辑';
  row.appendChild(edit);
  wrap.appendChild(row);

  const editor = document.createElement('div');
  editor.className = 'cred-editor';
  editor.hidden = true;
  const hint = document.createElement('div');
  hint.className = 'cred-hint';
  hint.textContent = item.hint;
  const docLink = document.createElement('a');
  docLink.className = 'cred-link';
  docLink.target = '_blank';
  docLink.rel = 'noopener noreferrer';
  docLink.textContent = '文档 / 获取方法';
  if (item.doc) docLink.href = item.doc; else docLink.hidden = true;
  const ta = document.createElement('textarea');
  ta.rows = 3;
  ta.spellcheck = false;
  ta.placeholder = '粘贴 Cookie 字符串或 JSON；留空保存不会修改';
  const actions = document.createElement('div');
  actions.className = 'cred-actions';
  const save = document.createElement('button');
  save.type = 'button'; save.className = 'cred-save'; save.textContent = '保存';
  const clear = document.createElement('button');
  clear.type = 'button'; clear.className = 'cred-clear'; clear.textContent = '清除';
  const test = document.createElement('button');
  test.type = 'button'; test.className = 'cred-test'; test.textContent = '测试';
  const result = document.createElement('span');
  result.className = 'cred-result';
  actions.append(save, clear, test, result);
  editor.append(hint, docLink, ta, actions);
  wrap.appendChild(editor);

  edit.onclick = () => {
    editor.hidden = !editor.hidden;
    edit.textContent = editor.hidden ? '编辑' : '收起';
    if (!editor.hidden) ta.focus();
  };

  const post = async (body) => {
    const res = await fetch('/api/credentials', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
    return res.json();
  };

  save.onclick = async () => {
    if (!ta.value.trim()) { toast('请输入 Cookie 或 JSON'); return; }
    save.disabled = true;
    result.textContent = '保存中…';
    try {
      const d = await post({ source: item.id, value: ta.value.trim() });
      if (!d.ok) throw new Error(d.error || '保存失败');
      ta.value = '';
      toast(`${item.label} 凭据已保存并重载`);
      await loadSources();
      await loadCredentials();
    } catch (err) {
      result.textContent = err.message || '保存失败';
      save.disabled = false;
    }
  };

  clear.onclick = async () => {
    clear.disabled = true;
    result.textContent = '清除中…';
    try {
      const d = await post({ source: item.id, clear: true });
      if (!d.ok) throw new Error(d.error || '清除失败');
      toast(`${item.label} 凭据已清除`);
      await loadSources();
      await loadCredentials();
    } catch (err) {
      result.textContent = err.message || '清除失败';
      clear.disabled = false;
    }
  };

  test.onclick = async () => {
    test.disabled = true;
    result.textContent = '测试中…';
    try {
      const res = await fetch('/api/credentials/test', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ source: item.id }),
      });
      const d = await res.json();
      if (!d.ok) throw new Error(d.error || '测试失败');
      result.textContent = d.count > 0
        ? `连接成功，测试关键词返回 ${d.count} 条`
        : `连接成功，但“${d.keyword}”未返回结果（可忽略关键词因素）`;
    } catch (err) {
      result.textContent = err.message || '测试失败';
    } finally {
      test.disabled = false;
    }
  };
  return wrap;
}


/* ------------------------------------------------------------------ */
/* search (real-time SSE stream)                                       */
/* ------------------------------------------------------------------ */
$('#searchForm').addEventListener('submit', (e) => { e.preventDefault(); runSearch(); });

function runSearch() {
  const q = $('#searchInput').value.trim();
  if (!q) return;
  const srcs = activeSources();
  if (!srcs.length) { toast('请先在“音源”里选择至少一个可用音源'); openSourcePanel(); return; }
  if (searchES) { searchES.close(); searchES = null; }

  tracks.clear(); queue = []; shuffleHistory = [];
  $('#results').innerHTML = '';
  $('#placeholder').hidden = true;
  $('#resultsHead').hidden = false;
  $('#searchBtn').disabled = true;

  const pending = new Set(srcs);
  const failures = new Map();   // source id -> error message
  const timeouts = new Set();    // source ids that hit the watchdog
  let count = 0;
  let finished = false;
  setStatus(true, '搜索中…');

  const url = `/api/search?q=${encodeURIComponent(q)}&sources=${srcs.join(',')}`;
  const es = new EventSource(url);
  searchES = es;

  es.addEventListener('result', (ev) => {
    const t = JSON.parse(ev.data);
    tracks.set(t.token, t);
    queue.push(t.token);
    addRow(t);
    count++;
    setStatus(true, `已找到 ${count} 首…`);
  });
  es.addEventListener('source_start', () => {});
  es.addEventListener('source_done', (ev) => {
    const d = JSON.parse(ev.data);
    pending.delete(d.source);
    if (d.timed_out) timeouts.add(d.source);
  });
  es.addEventListener('source_error', (ev) => {
    const d = JSON.parse(ev.data);
    pending.delete(d.source);
    failures.set(d.source, d.message || '搜索失败');
    toast(`${labelOf(d.source)}：${d.message || '搜索失败'}`);
  });
  es.addEventListener('done', (ev) => {
    let d = {};
    try { d = JSON.parse(ev.data) || {}; } catch (_) {}
    finished = true;
    es.close(); searchES = null;
    $('#searchBtn').disabled = false;
    const total = typeof d.count === 'number' ? d.count : count;
    const problems = [];
    if (d.sources && typeof d.sources === 'object') {
      Object.entries(d.sources).forEach(([id, r]) => {
        if (!r) return;
        if (r.error) problems.push(`${labelOf(id)}失败`);
        else if (r.timed_out) problems.push(`${labelOf(id)}超时`);
      });
    }
    failures.forEach((_, id) => {
      if (!problems.some(p => p.startsWith(labelOf(id)))) problems.push(`${labelOf(id)}失败`);
    });
    timeouts.forEach((id) => {
      if (!problems.some(p => p.startsWith(labelOf(id)))) problems.push(`${labelOf(id)}超时`);
    });
    if (total === 0) {
      $('#resultsHead').hidden = true;
      $('#placeholder').hidden = false;
      $('#placeholder').querySelector('h2').textContent = '没有找到结果';
      $('#placeholder').querySelector('p').textContent = problems.length
        ? `没有拿到结果：${problems.join('、')}。请检查网络或换个关键词。`
        : '换个关键词，或在上方启用更多音乐源。';
      setStatus(false, problems.length ? '部分音源失败' : '');
      if (problems.length) toast(`部分音源无结果：${problems.join('、')}`);
    } else {
      $('#placeholder').hidden = true;
      $('#resultsHead').hidden = false;
      setStatus(false, problems.length ? `共 ${total} 首 · ${problems.join('、')}` : `共 ${total} 首`);
    }
  });
  es.onerror = () => {
    if (finished) return;
    es.close(); searchES = null;
    $('#searchBtn').disabled = false;
    setStatus(false, count ? `共 ${count} 首` : '');
    if (count === 0) {
      $('#resultsHead').hidden = true;
      $('#placeholder').hidden = false;
      $('#placeholder').querySelector('h2').textContent = '搜索中断';
      $('#placeholder').querySelector('p').textContent = '连接已断开，请重试。';
      toast('搜索连接中断，请重试');
    }
  };
}

function setStatus(busy, text) {
  const el = $('#searchStatus');
  el.innerHTML = (busy ? '<span class="spin"></span>' : '') + (text || '');
}

/* ------------------------------------------------------------------ */
/* favorites                                                           */
/* ------------------------------------------------------------------ */
const ICON_HEART = `<svg viewBox="0 0 24 24" width="16" height="16"><path d="M12 21s-7-4.5-9.5-9A5.5 5.5 0 0 1 12 6a5.5 5.5 0 0 1 9.5 6C19 16.5 12 21 12 21z"/></svg>`;

async function loadFavorites() {
  try {
    const list = await fetch('/api/favorites').then(r => r.json());
    favoritesByKey = new Map((list || []).map(f => [f.key, f]));
  } catch (_) {
    return;
  }
  updateFavoriteCount();
  syncFavoriteRows();
  if ($('#favDrawer').classList.contains('open')) renderFavorites();
}

function updateFavoriteCount() {
  const count = favoritesByKey.size;
  const el = $('#favCount');
  if (el) el.textContent = count;
  const btn = $('#favBtn');
  if (btn) btn.classList.toggle('has', count > 0);
}

function syncFavoriteRows() {
  document.querySelectorAll('.row[data-key]').forEach(li => {
    const fav = favoritesByKey.get(li.dataset.key);
    const hasSource = !!(fav && (fav.sources || []).some(s => s.id === li.dataset.source));
    li.classList.toggle('faved', !!fav);
    const btn = li.querySelector('.a-fav');
    if (btn) btn.title = hasSource ? '取消收藏' : (fav ? '收藏到现有条目' : '收藏');
  });
}

async function toggleFavorite(t, btn) {
  const key = t.favorite_key;
  if (!key) return;
  const existing = favoritesByKey.get(key);
  const hasSource = !!(existing && (existing.sources || []).some(s => s.id === t.source_id));
  if (btn) btn.disabled = true;
  try {
    if (existing && hasSource) {
      const res = await fetch(`/api/favorites/${existing.id}`, { method: 'DELETE' }).then(r => r.json());
      if (!res.ok) throw new Error(res.error || '取消收藏失败');
      favoritesByKey.delete(key);
      toast('已取消收藏');
    } else {
      const res = await fetch('/api/favorites', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ token: t.token }),
      }).then(r => r.json());
      if (!res.ok) throw new Error(res.error || '收藏失败');
      favoritesByKey.set(res.favorite.key, res.favorite);
      toast(res.created ? '已收藏' : '已合并到现有收藏');
    }
    updateFavoriteCount();
    syncFavoriteRows();
    if ($('#favDrawer').classList.contains('open')) renderFavorites();
  } catch (err) {
    toast(err.message || '收藏失败');
  } finally {
    if (btn) btn.disabled = false;
  }
}

function openFavPanel() {
  loadFavorites();
  $('#favDrawer').classList.add('open');
  $('#srcPanel').classList.remove('open');
  $('#credPanel').classList.remove('open');
  $('#lyricsPanel').classList.remove('open');
  $('#dlDrawer').classList.remove('open');
  renderFavorites();
}

function renderFavorites() {
  const list = $('#favList');
  const items = [...favoritesByKey.values()].sort((a, b) => (b.created_at || 0) - (a.created_at || 0));
  if (!items.length) {
    list.innerHTML = '<li class="fav-empty">还没有收藏。把鼠标移到搜索结果上，点 ♥ 即可收藏。</li>';
    return;
  }
  list.innerHTML = '';
  items.forEach(fav => {
    const li = document.createElement('li');
    li.className = 'fav-item';
    li.dataset.id = fav.id;
    const sources = (fav.sources || [])
      .map(s => `<span class="tag">${esc(s.short)}</span>`).join('');
    li.innerHTML = `
      <div class="fav-main">
        <div class="fav-cover">
          <img src="/api/favorites/${fav.id}/cover" loading="lazy" onerror="this.style.display='none';this.nextElementSibling.style.display='grid'">
          <span class="ph" style="display:none">♪</span>
        </div>
        <div class="fav-info">
          <div class="fav-name">${esc(fav.song_name)}</div>
          <div class="fav-artist">${esc(fav.singers)}${fav.duration ? ' · ' + esc(fav.duration) : ''}</div>
          <div class="fav-srcs">${sources}</div>
        </div>
        <div class="fav-acts">
          <button class="fav-play" title="播放">${ICON_PLAY}</button>
          <button class="fav-dl" title="下载">${ICON_DL}</button>
          <button class="fav-del" title="取消收藏">✕</button>
        </div>
      </div>
      <div class="fav-keyword">
        <span class="fav-key-label">解析关键词</span>
        <span class="fav-key-value">${fav.effective_keyword ? esc(fav.effective_keyword) : '（自动）'}</span>
        <button class="fav-key-edit" title="编辑解析关键词">编辑</button>
        <button class="fav-research" title="用解析关键词/歌名重新搜索">重搜</button>
      </div>`;
    li.querySelector('.fav-play').onclick = () => resolveFavorite(fav, 'play', li);
    li.querySelector('.fav-dl').onclick = () => resolveFavorite(fav, 'download', li);
    li.querySelector('.fav-key-edit').onclick = () => editFavoriteKeyword(fav, li);
    li.querySelector('.fav-research').onclick = () => researchFavorite(fav);
    li.querySelector('.fav-del').onclick = async () => {
      const res = await fetch(`/api/favorites/${fav.id}`, { method: 'DELETE' })
        .then(r => r.json()).catch(() => ({}));
      if (res.ok) {
        favoritesByKey.delete(fav.key);
        updateFavoriteCount();
        syncFavoriteRows();
        renderFavorites();
        toast('已取消收藏');
      } else {
        toast(res.error || '取消收藏失败');
      }
    };
    list.appendChild(li);
  });
}

function editFavoriteKeyword(fav, li) {
  const row = li.querySelector('.fav-keyword');
  if (!row || row.dataset.editing) return;
  row.dataset.editing = '1';
  row.innerHTML = `
    <input class="fav-key-input" type="text" value="${esc(fav.effective_keyword || '')}" placeholder="留空则使用各源记录的关键词">
    <button class="fav-key-save">保存</button>
    <button class="fav-key-clear">清除</button>`;
  const input = row.querySelector('.fav-key-input');
  input.focus();
  input.onkeydown = (e) => { if (e.key === 'Enter') row.querySelector('.fav-key-save').click(); };
  row.querySelector('.fav-key-save').onclick = () => updateFavoriteKeyword(fav, input.value);
  row.querySelector('.fav-key-clear').onclick = () => updateFavoriteKeyword(fav, '');
}

async function updateFavoriteKeyword(fav, value) {
  try {
    const res = await fetch(`/api/favorites/${fav.id}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ resolve_keyword: value }),
    }).then(r => r.json());
    if (!res.ok) throw new Error(res.error || '保存失败');
    favoritesByKey.set(res.favorite.key, res.favorite);
    toast(value ? '解析关键词已更新' : '已清除关键词，将使用自动回退');
    if ($('#favDrawer').classList.contains('open')) renderFavorites();
  } catch (err) {
    toast(err.message || '保存失败');
  }
}

function researchFavorite(fav) {
  const keyword = (fav.effective_keyword || fav.song_name || '').trim();
  if (!keyword) return;
  $('#favDrawer').classList.remove('open');
  $('#searchInput').value = keyword;
  $('#searchForm').requestSubmit();
}

async function resolveFavorite(fav, action, item) {
  const buttons = item.querySelectorAll('button');
  buttons.forEach(b => b.disabled = true);
  item.classList.add('resolving');
  try {
    const res = await fetch(`/api/favorites/${fav.id}/resolve`, { method: 'POST' })
      .then(r => r.json());
    if (!res.ok) throw new Error(res.error || '解析失败');
    tracks.set(res.token, res.track);
    if (!queue.includes(res.token)) queue.push(res.token);
    if (action === 'download') {
      startDownload(res.token);
    } else {
      play(res.token);
      toast(`已通过 ${res.source_label || res.source} 播放`);
    }
    loadFavorites();
  } catch (err) {
    toast(err.message || '解析失败');
  } finally {
    buttons.forEach(b => b.disabled = false);
    item.classList.remove('resolving');
  }
}

/* ------------------------------------------------------------------ */
/* result rows                                                         */
/* ------------------------------------------------------------------ */
function addRow(t) {
  const li = document.createElement('li');
  li.className = 'row';
  li.dataset.token = t.token;
  li.dataset.key = t.favorite_key || '';
  li.dataset.source = t.source_id || '';
  if (t.favorite_key && favoritesByKey.has(t.favorite_key)) li.classList.add('faved');
  const cover = t.cover_url
    ? `<img src="/api/cover/${t.token}" loading="lazy" onerror="this.style.display='none';this.nextElementSibling.style.display='grid'"><span class="ph" style="display:none">♪</span>`
    : `<span class="ph">♪</span>`;
  li.innerHTML = `
    <div class="r-cover">
      ${cover}
      <span class="eq"><i></i><i></i><i></i></span>
    </div>
    <div class="r-title">
      <div class="name">${esc(t.song_name)}</div>
      <div class="artist">${esc(t.singers)}</div>
    </div>
    <div class="r-album">${esc(t.album) || '—'}</div>
    <div class="r-dur">${esc(t.duration) || '—'}</div>
    <div class="r-size ${t.lossless ? 'lossless' : ''}">${esc(t.file_size) || '—'}</div>
    <div class="r-src"><span class="tag">${esc(t.source)}</span></div>
    <div class="r-act">
      <button class="a-fav" title="收藏">${ICON_HEART}</button>
      <button class="a-play" title="播放">${ICON_PLAY}</button>
      <button class="a-dl" title="下载">${ICON_DL}</button>
    </div>`;
  li.querySelector('.a-fav').onclick = (e) => { e.stopPropagation(); toggleFavorite(t, e.currentTarget); };
  li.querySelector('.a-play').onclick = (e) => { e.stopPropagation(); play(t.token); };
  li.querySelector('.a-dl').onclick = (e) => { e.stopPropagation(); startDownload(t.token, e.currentTarget); };
  li.ondblclick = () => play(t.token);
  $('#results').appendChild(li);
}

const ICON_PLAY = `<svg viewBox="0 0 24 24" width="16" height="16"><path d="M8 5v14l11-7z" fill="currentColor"/></svg>`;
const ICON_DL = `<svg viewBox="0 0 24 24" width="16" height="16"><path d="M12 3v10m0 0l-4-4m4 4l4-4M5 19h14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>`;
const esc = (s) => String(s == null ? '' : s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

/* ------------------------------------------------------------------ */
/* playback + Web Audio visualizer                                     */
/* ------------------------------------------------------------------ */
let audioCtx = null, analyser = null, srcNode = null, vizData = null, vizRAF = null;

function ensureAudioGraph() {
  if (audioCtx) return;
  const AC = window.AudioContext || window.webkitAudioContext;
  audioCtx = new AC();
  srcNode = audioCtx.createMediaElementSource(audio);
  analyser = audioCtx.createAnalyser();
  analyser.fftSize = 128;
  analyser.smoothingTimeConstant = 0.8;
  srcNode.connect(analyser);
  analyser.connect(audioCtx.destination);
  vizData = new Uint8Array(analyser.frequencyBinCount);
  drawViz();
}

function play(token, opts = {}) {
  const t = tracks.get(token);
  if (!t) return;
  if (opts.record !== false && currentToken && currentToken !== token) {
    shuffleHistory.push(currentToken);
    if (shuffleHistory.length > 50) shuffleHistory.shift();
  }
  currentToken = token;
  ensureAudioGraph();
  if (audioCtx.state === 'suspended') audioCtx.resume();

  audio.src = `/api/stream/${token}`;
  audio.play().catch(() => toast('无法播放该曲目'));

  // now-playing meta
  $('#player').dataset.empty = 'false';
  $('#npTitle').textContent = t.song_name;
  $('#npArtist').textContent = t.singers;
  const cv = $('#npCover');
  cv.innerHTML = `<div class="np-cover-fallback">♪</div>`;
  if (t.cover_url) {
    const img = new Image();
    img.onload = () => { cv.innerHTML = ''; cv.appendChild(img); };
    img.src = `/api/cover/${token}`;
  }

  document.querySelectorAll('.row.playing').forEach(r => r.classList.remove('playing'));
  const row = document.querySelector(`.row[data-token="${token}"]`);
  if (row) row.classList.add('playing');

  loadLyrics(token);
}

function playRandom() {
  const pool = queue.filter(t => t !== currentToken && tracks.has(t));
  if (!pool.length) {
    if (currentToken && tracks.has(currentToken)) {
      audio.currentTime = 0;
      audio.play().catch(() => {});
    } else if (queue.length) {
      play(queue[0]);
    }
    return;
  }
  play(pool[Math.floor(Math.random() * pool.length)]);
}

function playShufflePrev() {
  while (shuffleHistory.length) {
    const t = shuffleHistory.pop();
    if (t !== currentToken && tracks.has(t) && queue.includes(t)) {
      play(t, { record: false });
      return;
    }
  }
}

function step(dir) {
  if (!currentToken) return false;
  if (playMode === 'shuffle') {
    if (dir > 0) playRandom();
    else playShufflePrev();
    return true;
  }
  const i = queue.indexOf(currentToken);
  const next = queue[i + dir];
  if (next) { play(next); return true; }
  return false;
}

function updateModeButton() {
  const meta = MODE_META[playMode];
  const btn = $('#modeBtn');
  if (!btn) return;
  btn.innerHTML = meta.icon;
  btn.title = meta.title;
  btn.setAttribute('aria-label', meta.title);
  audio.loop = playMode === 'single';
}

function cyclePlayMode() {
  const idx = PLAY_MODES.indexOf(playMode);
  playMode = PLAY_MODES[(idx + 1) % PLAY_MODES.length];
  try { localStorage.setItem(PLAY_MODE_KEY, playMode); } catch (_) {}
  updateModeButton();
  toast(MODE_META[playMode].title);
}

$('#modeBtn').onclick = cyclePlayMode;
updateModeButton();

$('#playBtn').onclick = () => {
  if (!currentToken) { if (queue.length) play(queue[0]); return; }
  if (audio.paused) {
    if (audio.ended) audio.currentTime = 0;
    if (audioCtx?.state === 'suspended') audioCtx.resume();
    audio.play();
  } else audio.pause();
};
$('#prevBtn').onclick = () => step(-1);
$('#nextBtn').onclick = () => step(1);
audio.addEventListener('ended', () => {
  if (playMode === 'single') {
    audio.currentTime = 0;
    audio.play().catch(() => {});
    return;
  }
  if (playMode === 'shuffle') { playRandom(); return; }
  if (!step(1)) syncPlayIcon(false);
});
audio.addEventListener('play', () => syncPlayIcon(true));
audio.addEventListener('pause', () => syncPlayIcon(false));

function syncPlayIcon(playing) {
  $('.ic-play').style.display = playing ? 'none' : 'block';
  $('.ic-pause').style.display = playing ? 'block' : 'none';
}

/* time + seek */
audio.addEventListener('loadedmetadata', () => { $('#durTime').textContent = fmt(audio.duration); });
audio.addEventListener('timeupdate', () => {
  const d = audio.duration || 0, c = audio.currentTime || 0;
  $('#curTime').textContent = fmt(c);
  const p = d ? (c / d) * 100 : 0;
  $('#seekFill').style.width = p + '%';
  $('#seekKnob').style.left = p + '%';
  syncLyric(c);
});
function fmt(s) { if (!isFinite(s)) return '0:00'; s = Math.floor(s); return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`; }

dragControl($('#seekTrack'), (ratio) => { if (audio.duration) audio.currentTime = ratio * audio.duration; });
const volFill = $('#volFill');
audio.volume = savedVolume;
audio.muted = savedMuted;
volFill.style.width = (savedVolume * 100) + '%';

function updateMuteIcon() {
  const off = audio.muted || audio.volume === 0;
  $('.ic-vol-on').style.display = off ? 'none' : 'block';
  $('.ic-vol-off').style.display = off ? 'block' : 'none';
  const btn = $('#muteBtn');
  if (btn) {
    btn.title = off ? '取消静音' : '静音';
    btn.setAttribute('aria-label', off ? '取消静音' : '静音');
  }
}

function toggleMute() {
  audio.muted = !audio.muted;
  if (!audio.muted && audio.volume === 0) {
    audio.volume = savedVolume > 0 ? savedVolume : 0.75;
    savedVolume = audio.volume;
    volFill.style.width = (audio.volume * 100) + '%';
    try { localStorage.setItem(VOLUME_KEY, String(audio.volume)); } catch (_) {}
  }
  try { localStorage.setItem(MUTED_KEY, audio.muted ? '1' : '0'); } catch (_) {}
  updateMuteIcon();
}

$('#muteBtn').onclick = toggleMute;
updateMuteIcon();

dragControl($('#volTrack'), (ratio) => {
  audio.volume = ratio;
  audio.muted = false;
  savedVolume = ratio;
  volFill.style.width = (ratio * 100) + '%';
  try {
    localStorage.setItem(VOLUME_KEY, String(ratio));
    localStorage.setItem(MUTED_KEY, '0');
  } catch (_) {}
  updateMuteIcon();
});
audio.addEventListener('volumechange', () => {
  volFill.style.width = (audio.volume * 100) + '%';
  updateMuteIcon();
});

function dragControl(track, onSet) {
  const handle = (e) => {
    const rect = track.getBoundingClientRect();
    const x = (e.touches ? e.touches[0].clientX : e.clientX) - rect.left;
    onSet(Math.min(1, Math.max(0, x / rect.width)));
  };
  let dragging = false;
  const down = (e) => { dragging = true; handle(e); e.preventDefault(); };
  track.addEventListener('mousedown', down);
  track.addEventListener('touchstart', down, { passive: false });
  window.addEventListener('mousemove', (e) => dragging && handle(e));
  window.addEventListener('touchmove', (e) => dragging && handle(e), { passive: false });
  window.addEventListener('mouseup', () => dragging = false);
  window.addEventListener('touchend', () => dragging = false);
}

/* visualizer */
function drawViz() {
  const canvas = $('#viz'), ctx = canvas.getContext('2d');
  const dpr = window.devicePixelRatio || 1;
  const W = canvas.width = 220 * dpr, H = canvas.height = 44 * dpr;
  const render = () => {
    vizRAF = requestAnimationFrame(render);
    ctx.clearRect(0, 0, W, H);
    const bars = 40;
    let data;
    if (analyser && !audio.paused) { analyser.getByteFrequencyData(vizData); data = vizData; }
    const grad = ctx.createLinearGradient(0, 0, W, 0);
    grad.addColorStop(0, '#FFB46B'); grad.addColorStop(1, '#FF6B9D');
    ctx.fillStyle = grad;
    const gap = 2 * dpr, bw = (W - gap * (bars - 1)) / bars;
    for (let i = 0; i < bars; i++) {
      let v;
      if (data) { v = (data[Math.floor(i * data.length / bars)] / 255); }
      else { v = 0.06 + 0.04 * Math.abs(Math.sin(Date.now() / 600 + i)); }
      const bh = Math.max(2 * dpr, v * H);
      const x = i * (bw + gap), y = (H - bh) / 2;
      const r = Math.min(bw / 2, 2 * dpr);
      roundRect(ctx, x, y, bw, bh, r); ctx.fill();
    }
  };
  render();
}
function roundRect(ctx, x, y, w, h, r) {
  ctx.beginPath();
  ctx.moveTo(x + r, y);
  ctx.arcTo(x + w, y, x + w, y + h, r);
  ctx.arcTo(x + w, y + h, x, y + h, r);
  ctx.arcTo(x, y + h, x, y, r);
  ctx.arcTo(x, y, x + w, y, r);
  ctx.closePath();
}

/* ------------------------------------------------------------------ */
/* lyrics (synced LRC)                                                 */
/* ------------------------------------------------------------------ */
let lyricLines = [];   // {t, text}
let lyricActive = -1;

async function loadLyrics(token) {
  lyricLines = []; lyricActive = -1;
  const scroll = $('#lyricsScroll');
  scroll.innerHTML = '<div class="empty">加载歌词…</div>';
  try {
    const { lyric } = await fetch(`/api/lyric/${token}`).then(r => r.json());
    lyricLines = parseLRC(lyric);
    if (!lyricLines.length) { scroll.innerHTML = '<div class="empty">暂无歌词</div>'; return; }
    scroll.innerHTML = '';
    lyricLines.forEach((l, i) => {
      const d = document.createElement('div');
      d.className = 'lr'; d.dataset.i = i; d.textContent = l.text;
      d.onclick = () => { if (audio.duration) audio.currentTime = l.t; };
      scroll.appendChild(d);
    });
  } catch { scroll.innerHTML = '<div class="empty">暂无歌词</div>'; }
}
function parseLRC(text) {
  if (!text) return [];
  const out = [];
  for (const line of text.split('\n')) {
    const times = [...line.matchAll(/\[(\d{1,2}):(\d{2})(?:[.:](\d{1,3}))?\]/g)];
    const content = line.replace(/\[[^\]]*\]/g, '').trim();
    if (!content) continue;
    for (const m of times) {
      const t = (+m[1]) * 60 + (+m[2]) + (m[3] ? (+('0.' + m[3])) : 0);
      out.push({ t, text: content });
    }
  }
  return out.sort((a, b) => a.t - b.t);
}
function syncLyric(c) {
  if (!lyricLines.length) return;
  let idx = -1;
  for (let i = 0; i < lyricLines.length; i++) { if (lyricLines[i].t <= c + 0.2) idx = i; else break; }
  if (idx === lyricActive) return;
  lyricActive = idx;
  const scroll = $('#lyricsScroll');
  scroll.querySelectorAll('.lr.active').forEach(e => e.classList.remove('active'));
  const el = scroll.querySelector(`.lr[data-i="${idx}"]`);
  if (el) {
    el.classList.add('active');
    if ($('#lyricsPanel').classList.contains('open')) {
      const top = el.offsetTop - scroll.clientHeight / 2 + el.clientHeight / 2;
      scroll.scrollTo({ top, behavior: 'smooth' });
    }
  }
}
$('#lyricsToggle').onclick = () => {
  const p = $('#lyricsPanel');
  p.classList.toggle('open');
  $('#lyricsToggle').classList.toggle('on', p.classList.contains('open'));
  if (p.classList.contains('open')) {
    $('#dlDrawer').classList.remove('open');
    $('#favDrawer').classList.remove('open');
  }
};
$('#lyricsClose').onclick = () => { $('#lyricsPanel').classList.remove('open'); $('#lyricsToggle').classList.remove('on'); };

/* ------------------------------------------------------------------ */
/* downloads                                                           */
/* ------------------------------------------------------------------ */
let dlCount = 0;
const fab = document.createElement('button');
fab.className = 'dl-fab'; fab.title = '下载列表';
fab.innerHTML = `${ICON_DL}<span class="badge">0</span>`;
fab.onclick = () => {
  const open = $('#dlDrawer').classList.toggle('open');
  if (open) {
    $('#lyricsPanel').classList.remove('open');
    $('#favDrawer').classList.remove('open');
  }
};
document.body.appendChild(fab);
$('#dlClose').onclick = () => $('#dlDrawer').classList.remove('open');

async function startDownload(token, btn) {
  const t = tracks.get(token);
  if (!t) return;
  if (btn) btn.classList.add('busy');
  try {
    const res = await fetch('/api/download', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ token })
    }).then(r => r.json());
    if (res.error) { toast(res.error); if (btn) btn.classList.remove('busy'); return; }
    const item = addDlItem(t);
    trackDownload(res.download_id, item, btn);
  } catch {
    toast('下载启动失败'); if (btn) btn.classList.remove('busy');
  }
}

function addDlItem(t) {
  const list = $('#dlList');
  const empty = list.querySelector('.dl-empty'); if (empty) empty.remove();
  const li = document.createElement('li');
  li.className = 'dl-item';
  li.innerHTML = `
    <div class="dl-name">${esc(t.song_name)} · ${esc(t.singers)}</div>
    <div class="dl-bar"><i></i></div>
    <div class="dl-stat"><span class="prog">准备中…</span><span class="s"></span></div>`;
  list.prepend(li);
  dlCount++; fab.classList.add('has'); fab.querySelector('.badge').textContent = dlCount;
  return li;
}

function trackDownload(id, item, btn) {
  const es = new EventSource(`/api/download/${id}/progress`);
  es.addEventListener('progress', (ev) => {
    const d = JSON.parse(ev.data);
    const bar = item.querySelector('.dl-bar i');
    const prog = item.querySelector('.prog');
    const s = item.querySelector('.s');
    if (d.status === 'error') {
      item.classList.add('error'); prog.textContent = '失败';
      s.textContent = (d.message || '').slice(0, 24);
      es.close(); if (btn) btn.classList.remove('busy'); return;
    }
    const total = d.total || 0, done = d.downloaded || 0;
    const pct = total ? Math.min(100, done / total * 100) : 0;
    bar.style.width = (total ? pct : 8) + '%';
    prog.textContent = mb(done) + (total ? ' / ' + mb(total) : '');
    if (d.status === 'downloading' && d.speed) s.textContent = mb(d.speed) + '/s';
    if (d.status === 'done') {
      item.classList.add('done');
      bar.style.width = '100%';
      prog.textContent = mb(d.total || done);
      s.textContent = '完成';
      const a = document.createElement('a');
      a.className = 'dl-save'; a.href = `/api/file/${id}`; a.textContent = '↓ 保存到本地';
      a.setAttribute('download', '');
      item.appendChild(a);
      es.close(); if (btn) btn.classList.remove('busy');
      toast('下载完成：' + (d.name || ''));
    }
  });
  es.onerror = () => { es.close(); if (btn) btn.classList.remove('busy'); };
}
function mb(b) { return (b / 1048576).toFixed(1) + 'MB'; }

/* ------------------------------------------------------------------ */
/* misc                                                                */
/* ------------------------------------------------------------------ */
let toastTimer = null;
function toast(msg) {
  const el = $('#toast'); el.textContent = msg; el.classList.add('show');
  clearTimeout(toastTimer); toastTimer = setTimeout(() => el.classList.remove('show'), 2600);
}
document.addEventListener('keydown', (e) => {
  if (e.target.tagName === 'INPUT' || e.target.tagName === 'TEXTAREA' || e.target.isContentEditable) return;
  if (e.code === 'Space') { e.preventDefault(); $('#playBtn').click(); }
  if (e.code === 'KeyM') { e.preventDefault(); toggleMute(); }
  if (e.code === 'ArrowRight' && e.altKey) step(1);
  if (e.code === 'ArrowLeft' && e.altKey) step(-1);
});

$('#srcManage').onclick = openSourcePanel;
$('#srcClose').onclick = () => $('#srcPanel').classList.remove('open');
$('#srcCred').onclick = openCredPanel;
$('#credClose').onclick = () => {
  $('#credPanel').classList.remove('open');
  if (location.hash === '#credentials') history.replaceState(null, '', location.pathname);
};
$('#srcReload').onclick = async () => {
  try {
    await fetch('/api/reload-cookies', { method: 'POST' });
    await loadSources();
    toast('已重新读取 cookies.json，并刷新音源状态');
  } catch (_) {
    toast('重新加载失败');
  }
};

$('#favBtn').onclick = openFavPanel;
$('#favClose').onclick = () => {
  $('#favDrawer').classList.remove('open');
  if (location.hash === '#favorites') history.replaceState(null, '', location.pathname);
};

loadSources().then(() => {
  if (location.hash === '#credentials') openCredPanel();
  else if (location.hash === '#favorites') openFavPanel();
});
loadFavorites();
