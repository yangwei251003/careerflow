/* JobPilot 前端逻辑 · 暖炭纸墨视觉系统 */
document.documentElement.classList.add('js');

const $ = (s) => document.querySelector(s);
const $$ = (s) => Array.from(document.querySelectorAll(s));

let STATE = {
  hasResume: false,
  resumeId: 0,
  profile: null,
  recommendations: [],
  jobs: [],
  jobOffset: 0,
  jobTotal: 0,
  categories: {},
  targets: [],
  currentGap: null,
};

/* ---------- 工具 ---------- */
function esc(s) {
  return String(s == null ? '' : s)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
}
function toast(msg) {
  const t = $('#toast');
  t.textContent = msg; t.classList.add('show');
  clearTimeout(t._t); t._t = setTimeout(() => t.classList.remove('show'), 2600);
}
async function api(url, opt) {
  const r = await fetch(url, opt);
  if (!r.ok) {
    let d = {}; try { d = await r.json(); } catch (e) {}
    throw new Error(d.detail || ('请求失败 ' + r.status));
  }
  return r.json();
}

/* 线性小图标（stroke: currentColor） */
const ICONS = {
  doc: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5"/><path d="M9 13h6M9 17h4"/></svg>',
  target: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"><circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="4.5"/><circle cx="12" cy="12" r="1" fill="currentColor" stroke="none"/></svg>',
  search: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.8-3.8"/></svg>'
};
function emptyState(icon, title, desc) {
  return `<div class="empty">
    <div class="empty-icon">${icon}</div>
    <div class="empty-title">${title}</div>
    <div class="empty-desc">${desc}</div>
  </div>`;
}

/* 语义色：优(绿) / 良(琥珀) / 弱(暖灰) */
function scoreColor(s) {
  s = Number(s) || 0;
  if (s >= 75) return '#9cbc7e';
  if (s >= 55) return '#d3a05c';
  return '#8a8175';
}

function ring(score, size = 60) {
  const r = size / 2 - 5, c = 2 * Math.PI * r;
  const off = c * (1 - Math.max(0, Math.min(100, score)) / 100);
  const col = scoreColor(score);
  return `<svg width="${size}" height="${size}" viewBox="0 0 ${size} ${size}" role="img" aria-label="匹配度 ${Math.round(score)}">
    <circle cx="${size/2}" cy="${size/2}" r="${r}" fill="none" stroke="var(--border)" stroke-width="5"/>
    <circle class="ring-arc" cx="${size/2}" cy="${size/2}" r="${r}" fill="none" stroke="${col}" stroke-width="5"
      stroke-linecap="round" stroke-dasharray="${c.toFixed(1)}" stroke-dashoffset="${off.toFixed(1)}"
      style="--c:${c.toFixed(1)}" transform="rotate(-90 ${size/2} ${size/2})"/>
    <text x="50%" y="50%" text-anchor="middle" dy="0.36em" fill="${col}"
      font-size="${size*0.28}" font-weight="600">${Math.round(score)}</text>
  </svg>`;
}

/* 无评分上下文（如岗位库列表）：空环 + 破折号 */
function ringEmpty(size = 60) {
  const r = size / 2 - 5, c = 2 * Math.PI * r;
  return `<svg width="${size}" height="${size}" viewBox="0 0 ${size} ${size}" role="img" aria-label="未评分">
    <circle cx="${size/2}" cy="${size/2}" r="${r}" fill="none" stroke="var(--border)" stroke-width="5"/>
    <text x="50%" y="50%" text-anchor="middle" dy="0.36em" fill="var(--text-3)"
      font-size="${size*0.24}" font-weight="600">—</text>
  </svg>`;
}

function fmtTime(ts) {
  if (!ts) return '从未';
  const d = new Date(Number(ts) * 1000);
  return d.toLocaleString('zh-CN', { hour12: false });
}

/* ---------- 滚动渐入 ---------- */
let revealIO = null;
function watchReveals() {
  const cards = $$('.job-card:not(.in)');
  if (!cards.length) return;
  if (!('IntersectionObserver' in window)) { cards.forEach(el => el.classList.add('in')); return; }
  if (!revealIO) {
    revealIO = new IntersectionObserver(entries => {
      entries.forEach(en => {
        if (en.isIntersecting) { en.target.classList.add('in'); revealIO.unobserve(en.target); }
      });
    }, { rootMargin: '0px 0px -36px 0px', threshold: 0.05 });
  }
  cards.forEach(el => revealIO.observe(el));
}

/* ---------- 状态栏 ---------- */
async function loadStatus() {
  try {
    const s = await api('/api/status');
    const running = s.crawl && s.crawl.running;
    let line = `岗位库 ${s.job_count} 个在招岗位 · ${s.schedule} · 服务器时间 ${s.server_time}`;
    if (s.last_crawl_at) line += ` · 上次更新 ${fmtTime(s.last_crawl_at)}（${s.last_crawl_count || 0} 条）`;
    if (running) line = `抓取中 · ${s.crawl.message}`;
    $('#statusLine').textContent = line;
    if (!s.crawl_enabled) $('#statusLine').textContent = `本地演示 · 岗位库 ${s.job_count} 条 · 可手动添加岗位`;
    $('#btnCrawl').disabled = !!running || !s.crawl_enabled;
    $('#btnCrawl').textContent = !s.crawl_enabled ? '在线采集未启用' : running ? '抓取中…' : '立即更新岗位';
    if (running) setTimeout(loadStatus, 1200);
  } catch (e) { $('#statusLine').textContent = '无法连接服务：' + e.message; }
}

/* ---------- 简历 ---------- */
const dz = $('#dropzone');
dz.onclick = () => $('#fileInput').click();
dz.addEventListener('keydown', e => {
  if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); $('#fileInput').click(); }
});
['dragenter', 'dragover'].forEach(ev => dz.addEventListener(ev, e => { e.preventDefault(); dz.classList.add('over'); }));
['dragleave', 'drop'].forEach(ev => dz.addEventListener(ev, e => { e.preventDefault(); dz.classList.remove('over'); }));
dz.addEventListener('drop', e => { if (e.dataTransfer.files[0]) upload(e.dataTransfer.files[0]); });
$('#fileInput').onchange = e => { if (e.target.files[0]) upload(e.target.files[0]); };

async function reviewedResume(path, body) {
  const fields = await api(path + '?preview=true', { method: 'POST', body });
  const dialog = $('#review');
  if (dialog.open) throw new Error('请先核对当前简历');
  const form = $('#reviewForm');
  for (const input of form.querySelectorAll('input')) input.value = fields[input.name] || '';
  form.querySelectorAll('.origin').forEach(el=>el.remove());
  const hint=document.createElement('p');
  hint.setAttribute('role','status');
  hint.className='origin';
  form.querySelector('div').before(hint);
  const inputs=[...form.querySelectorAll('input')];
  for (const field of inputs) {
    const source=document.createElement('details');
    source.className='origin';
    const summary=document.createElement('summary');
    summary.textContent='对照原文 · '+(fields[field.name]||'未识别');
    source.append(summary);
    const matches=fields.sources[field.name]||[];
    for(const m of matches){
      const line=document.createElement('p');
      line.textContent='第 '+m.line+' 行　'+m.quote;
      source.append(line);
    }
    if(!matches.length)source.append('没有找到直接出处，请手动核对。');
    field.closest('label').after(source);
    field.onfocus=()=>{source.open=true};
    field.oninput=()=>{
      const dirty=inputs.filter(x=>x.value.trim()!==fields[x.name]).map(x=>x.name);
      hint.textContent=dirty.includes('major')?'专业会影响标题与全文相似度，须重评候选集。':
        dirty.includes('education')?'学历变动仅影响有对应门槛的岗位。':
        dirty.length?'姓名和学校不参与评分。':'';
    };
  }
  dialog.returnValue = '';
  dialog.showModal();
  await new Promise(resolve => dialog.addEventListener('close', resolve, { once: true }));
  form.querySelectorAll('.origin').forEach(el=>el.remove());
  inputs.forEach(x=>{x.onfocus=x.oninput=null});
  if (dialog.returnValue !== 'save') {
    $('#uploadMsg').textContent = '已取消，未保存简历';
    return null;
  }
  body.append('corrections', JSON.stringify(Object.fromEntries(new FormData(form))));
  return api(path, { method: 'POST', body });
}

async function upload(file) {
  const msg = $('#uploadMsg');
  msg.className = 'msg'; msg.textContent = `正在解析 ${file.name} …`;
  const fd = new FormData(); fd.append('file', file);
  try {
    const d = await reviewedResume('/api/resume/upload', fd);
    if (!d) return;
    afterResume(d, `解析成功，已为你生成 ${d.recommendations.length} 条推荐`);
  } catch (e) {
    msg.className = 'msg err'; msg.textContent = e.message; toast(e.message);
  }
}

$('#btnPaste').onclick = async () => {
  const txt = $('#resumeText').value.trim();
  if (txt.length < 30) { toast('请先粘贴简历内容'); return; }
  $('#uploadMsg').className = 'msg'; $('#uploadMsg').textContent = '解析中…';
  try {
    const fd = new FormData(); fd.append('text', txt);
    const d = await reviewedResume('/api/resume/text', fd);
    if (!d) return;
    afterResume(d, `解析成功，已生成 ${d.recommendations.length} 条推荐`);
  } catch (e) {
    $('#uploadMsg').className = 'msg err'; $('#uploadMsg').textContent = e.message;
  }
};

function afterResume(d, okMsg) {
  STATE.hasResume = true; STATE.resumeId = d.resume_id;
  STATE.profile = d.profile; STATE.recommendations = d.recommendations || [];
  $('#uploadMsg').className = 'msg ok'; $('#uploadMsg').textContent = okMsg;
  renderProfile(); renderRec(); loadTargets(); toast(okMsg);
}

function renderProfile() {
  const p = STATE.profile; if (!p) return;
  $('#profileCard').hidden = false;
  const rows = [
    ['姓名', p.name || '未识别'], ['邮箱', p.email || '未识别'],
    ['电话', p.phone || '未识别'], ['学历', p.education || '未识别'],
    ['学校', p.school || '未识别'], ['专业', p.major || '未识别'],
    ['简历字数', p.text_length || 0],
  ];
  $('#profileBox').innerHTML = rows.map(([k, v]) =>
    `<div class="profile-row"><span>${k}</span><span>${esc(v)}</span></div>`).join('')
    + `<div class="profile-row"><span>识别技能</span><span>${(p.skills || []).length} 项</span></div>`
    + `<div class="tags">${(p.skills || []).map(s => `<span class="tag">${esc(s)}</span>`).join('') || '<span class="muted">未识别到技能关键词</span>'}</div>`;
}

/* ---------- 推荐 ---------- */
function jobCard(j) {
  const bd = j.breakdown || {};
  const hit = (bd.hit_skills || []).slice(0, 6);
  const miss = (bd.miss_skills || []).slice(0, 5);
  const hasScore = j.score != null && j.score > 0;
  const score = j.score || 0;
  return `<div class="job-card" data-key="${esc(j.job_key)}">
    <div class="ring-wrap">${hasScore ? ring(score) : ringEmpty()}<div class="ring-txt">匹配度</div></div>
    <div class="job-info">
      <div class="job-title">${esc(j.title)}</div>
      <div class="job-meta">
        <span>${esc(j.company)}</span><span>${esc(j.city || '-')}</span>
        ${j.dept ? `<span>${esc(j.dept)}</span>` : ''}${j.category ? `<span>${esc(j.category)}</span>` : ''}
      </div>
      <div class="jd">${esc(j.jd_excerpt || '')}</div>
      <div class="tags">
        ${hit.map(s => `<span class="tag hit">✓ ${esc(s)}</span>`).join('')}
        ${miss.map(s => `<span class="tag miss">缺 ${esc(s)}</span>`).join('')}
      </div>
      ${bd.skill != null ? `<div class="score-bar"><i style="width:${bd.skill}%;background:${scoreColor(bd.skill)}"></i></div>` : ''}
    </div>
    <div class="job-actions">
      <button class="btn primary small" onclick="openJob('${esc(j.job_key)}')">差距分析</button>
      <button class="btn small" onclick="setTarget('${esc(j.job_key)}')">设为目标</button>
      <a class="btn ghost small" href="${esc(j.url)}" target="_blank" rel="noopener">去投递 ↗</a>
    </div>
  </div>`;
}

function renderRec() {
  const box = $('#recList');
  if (!STATE.hasResume) {
    box.innerHTML = emptyState(ICONS.doc, '先上传一份简历',
      '上传或粘贴简历后，系统会解析你的技能画像，并在岗位库中为你匹配在招岗位。');
    return;
  }
  if (!STATE.recommendations.length) {
    box.innerHTML = emptyState(ICONS.target, '暂未生成推荐',
      '点击右上角「重新计算」立即生成，或等待每日自动刷新。');
    return;
  }
  const top = STATE.recommendations[0] || {};
  let hint = '';
  if (top && top.score < 55) {
    hint = `<div class="notice"><b>对口岗位偏少</b> · 当前岗位库中与你高度匹配的岗位不多（最高 ${top.score} 分）。
      自动采集源为腾讯官方招聘站，以互联网与产品类岗位为主。建议在 Boss直聘、拉勾等平台看到对口岗位后，
      用「岗位库 → 手动添加岗位」把 JD 粘贴进来，同样可以完成匹配与差距分析。</div>`;
  }
  box.innerHTML = hint + STATE.recommendations.map(j => jobCard(j)).join('');
  $('#recMeta').textContent = `共 ${STATE.recommendations.length} 条 · 按匹配度排序 · 每日自动刷新`;
  watchReveals();
}

$('#btnRefresh').onclick = async () => {
  if (!STATE.hasResume) { toast('请先上传简历'); return; }
  toast('正在重新计算…');
  try {
    const d = await api(`/api/recommend?resume_id=${STATE.resumeId}&force=true`);
    STATE.recommendations = d.items; renderRec(); toast('已更新');
  } catch (e) { toast(e.message); }
};

/* ---------- 岗位库 ---------- */
async function loadJobs(reset = true) {
  if (reset) { STATE.jobOffset = 0; STATE.jobs = []; }
  const kw = $('#kw').value.trim(); const cat = $('#cat').value;
  const d = await api(`/api/jobs?limit=40&offset=${STATE.jobOffset}&keyword=${encodeURIComponent(kw)}&category=${encodeURIComponent(cat)}`);
  STATE.jobs = STATE.jobs.concat(d.items); STATE.jobTotal = d.total;
  STATE.categories = d.categories || {};
  STATE.jobOffset += d.items.length;
  $('#jobList').innerHTML = STATE.jobs.map(j => jobCard(j)).join('') ||
    emptyState(ICONS.search, '没有找到匹配的岗位', '换个关键词，或清空筛选条件再试。');
  $('#jobsMeta').textContent = `共 ${d.total} 个岗位，已显示 ${STATE.jobs.length} 个`;
  $('#btnMore').style.display = STATE.jobs.length < d.total ? '' : 'none';
  if (reset) {
    const sel = $('#cat'); const cur = sel.value;
    sel.innerHTML = '<option value="">全部分类</option>' +
      Object.entries(STATE.categories).sort((a, b) => b[1] - a[1])
        .map(([k, v]) => `<option value="${esc(k)}">${esc(k)} (${v})</option>`).join('');
    sel.value = cur;
  }
  watchReveals();
}
let kwTimer;
$('#kw').oninput = () => { clearTimeout(kwTimer); kwTimer = setTimeout(() => loadJobs(true), 320); };
$('#cat').onchange = () => loadJobs(true);
$('#btnMore').onclick = () => loadJobs(false);

/* ---------- 目标岗位 ---------- */
async function loadTargets() {
  try {
    const d = await api('/api/targets');
    STATE.targets = d.items || [];
    $('#targetCard').hidden = !STATE.targets.length;
    $('#targetList').innerHTML = STATE.targets.map(t =>
      `<div class="target-item" onclick="openJob('${esc(t.job_key)}')">
         <div class="t">${esc(t.title)}</div>
         <div class="m">${esc(t.company)} · ${esc(t.city || '')}</div>
       </div>`).join('');
  } catch (e) {}
}
async function setTarget(key) {
  try {
    await api('/api/target', {
      method: 'POST', headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
      body: 'job_key=' + encodeURIComponent(key)
    });
    toast('已设为目标岗位，正在生成提升计划…');
    await loadTargets();
    await openJob(key);
    $$('.tab').forEach(t => t.classList.remove('active'));
    $$('.pane').forEach(p => p.classList.remove('active'));
    $('[data-tab="plan"]').classList.add('active');
    $('#pane-plan').classList.add('active');
  } catch (e) { toast(e.message); }
}

/* ---------- 差距分析抽屉 ---------- */
async function openJob(key) {
  openDrawer('#drawer', '#drawerMask');
  $('#drawerTitle').textContent = '岗位详情与差距分析';
  $('#drawerBody').innerHTML = `<div class="empty" style="padding:32px 20px">加载中…</div>`;
  $('#drawerBody').scrollTop = 0;
  try {
    const jd = await api('/api/job/' + encodeURIComponent(key));
    let html = `<div class="sec">
      <h4>${esc(jd.title)}</h4>
      <div class="muted">${esc(jd.company)} · ${esc(jd.city)} · ${esc(jd.dept)} · ${esc(jd.category)}</div>
      <div style="margin-top:10px"><a class="text-link" href="${esc(jd.url)}" target="_blank" rel="noopener">在官方招聘页打开 ↗</a></div>
      <div class="tags" style="margin-top:12px">${(jd.skills || []).map(s => `<span class="tag">${esc(s)}</span>`).join('')}</div>
      <div class="sec" style="margin-top:20px"><h4>岗位职责</h4>
        <div class="jd-text">${esc(jd.responsibility || '无')}</div></div>
      <div class="sec" style="margin-bottom:0"><h4>任职要求</h4>
        <div class="jd-text">${esc(jd.requirement || '无')}</div></div>
    </div>`;
    $('#drawerBody').innerHTML = html;

    if (!STATE.hasResume) {
      $('#drawerBody').innerHTML += emptyState(ICONS.doc, '上传简历后查看差距分析',
        '上传或粘贴简历，系统会对比岗位要求，给出能力差距与补充建议。');
      return;
    }
    const g = await api('/api/gap/' + encodeURIComponent(key));
    STATE.currentGap = g;
    $('#drawerBody').innerHTML += renderGap(g);
    renderPlan(g);
  } catch (e) {
    $('#drawerBody').innerHTML = emptyState(ICONS.search, '加载失败', esc(e.message));
  }
}

function renderGap(g) {
  const bd = g.breakdown || {};
  const dims = [['岗位要求覆盖', bd.skill], ['核心技能命中', bd.core], ['文本相似度', bd.text],
                ['标题匹配', bd.title], ['领域匹配', bd.domain], ['学历匹配', bd.edu]];
  return `<div class="gap-hero">
      <div class="gap-score">
        <div class="num" style="color:${scoreColor(g.score)}">${g.score}</div>
        <div class="lbl">${esc(g.summary.level)}</div>
      </div>
      <div>
        <div class="gap-sum">${esc(g.summary.text)}</div>
        <div class="dims">${dims.map(([n, v]) => `
          <div class="dim"><div class="n">${n}</div><div class="v" style="color:${scoreColor(v || 0)}">${v ?? 0}</div>
          <div class="bar"><i style="width:${Math.min(100, v || 0)}%;background:${scoreColor(v || 0)}"></i></div></div>`).join('')}
        </div>
      </div>
    </div>
    <div class="sec"><h4>已具备的能力（${g.have_skills.length}）</h4>
      <div class="tags">${g.have_skills.map(s => `<span class="tag hit">✓ ${esc(s)}</span>`).join('') || '<span class="muted">暂无</span>'}</div></div>
    <div class="sec"><h4>缺失的核心能力（${g.core_missing.length}）· 优先补齐</h4>
      <div class="tags">${g.core_missing.map(s => `<span class="tag miss">${esc(s)}</span>`).join('') || '<span class="muted">核心能力已齐备</span>'}</div>
      ${g.plus_missing.length ? `<div class="muted" style="margin-top:12px">加分项待补充（${g.plus_missing.length}）：</div>
      <div class="tags">${g.plus_missing.map(s => `<span class="tag plus">${esc(s)}</span>`).join('')}</div>` : ''}
    </div>
    <div class="sec"><h4>简历补充建议</h4>
      ${g.resume_advice.map(a => {
        const pill = a.level === '必须补' ? 'pill-must' : (a.level === '高优先' ? 'pill-high' : 'pill-ok');
        return `<div class="advice">
          <div class="advice-head">
            <span class="pill ${pill}">${esc(a.level)}</span>
            <span class="advice-skill">${esc(a.skill)}</span>
            <span class="advice-type">${esc(a.type)}</span>
          </div>
          <div>${esc(a.text)}</div></div>`;
      }).join('')}
    </div>
    <div class="sec" style="margin-bottom:0"><h4>JD 高频关键词 · 写进简历可提高初筛通过率</h4>
      <div class="tags">${g.jd_keywords.map(k => `<span class="tag">${esc(k)}</span>`).join('')}</div></div>`;
}

function renderPlan(g) {
  if (!g || !g.plan) return;
  const p = g.plan;
  const html = `<div class="sec" style="margin-bottom:0"><h4>分阶段学习规划 · 预计 ${p.total_weeks} 周（待补 ${p.missing_count} 项 · 核心 ${p.core_count} 项）</h4>
    <div class="timeline">${p.stages.map(s => `
      <div class="stage">
        <h5>${esc(s.name)}<span class="muted"> · 约 ${s.weeks} 周</span></h5>
        <div class="goal">${esc(s.goal)}</div>
        ${s.skills.map(k => `<div class="skill-item">
            <div class="sh"><span class="nm">${esc(k.name)}</span><span class="wk">${k.weeks} 周 · ${esc(k.domain)}</span></div>
            <div class="how">${esc(k.how)}</div></div>`).join('')}
        <div class="deliver"><span class="deliver-label">阶段产出</span>${esc(s.deliverable)}</div>
      </div>`).join('')}
    </div></div>`;
  $('#planBox').innerHTML =
    `<div class="card" style="margin-bottom:16px">
      <h3 style="margin-bottom:6px">${esc(g.job.title)}</h3>
      <div class="muted">${esc(g.job.company)} · ${esc(g.job.city)} · 当前匹配度 <b style="color:${scoreColor(g.score)}">${g.score}</b></div>
      <div style="margin-top:10px"><a class="text-link" href="${esc(g.job.url)}" target="_blank" rel="noopener">打开官方投递页 ↗</a></div>
    </div>` + html;
}

/* ---------- 抽屉控制 ---------- */
function openDrawer(sel, mask) { $(sel).classList.add('open'); $(mask).classList.add('open'); }
function closeDrawer(sel, mask) { $(sel).classList.remove('open'); $(mask).classList.remove('open'); }
$('#drawerClose').onclick = () => closeDrawer('#drawer', '#drawerMask');
$('#drawerMask').onclick = () => closeDrawer('#drawer', '#drawerMask');
$('#logClose').onclick = () => closeDrawer('#logDrawer', '#logMask');
$('#logMask').onclick = () => closeDrawer('#logDrawer', '#logMask');
document.addEventListener('keydown', e => {
  if (e.key === 'Escape') {
    closeDrawer('#drawer', '#drawerMask');
    closeDrawer('#addDrawer', '#addMask');
    closeDrawer('#logDrawer', '#logMask');
  }
});

/* ---------- 手动添加岗位 ---------- */
$('#btnAddJob').onclick = () => { $('#addMsg').textContent = ''; openDrawer('#addDrawer', '#addMask'); };
$('#addClose').onclick = () => closeDrawer('#addDrawer', '#addMask');
$('#addMask').onclick = () => closeDrawer('#addDrawer', '#addMask');
$('#btnSaveJob').onclick = async () => {
  const title = $('#mTitle').value.trim(), jd = $('#mJd').value.trim();
  if (!title || jd.length < 15) { $('#addMsg').className = 'msg err'; $('#addMsg').textContent = '请填写岗位名称，并粘贴至少 15 字的岗位描述'; return; }
  $('#addMsg').className = 'msg'; $('#addMsg').textContent = '保存中…';
  try {
    const body = new URLSearchParams({
      title, jd, company: $('#mCompany').value.trim(),
      city: $('#mCity').value.trim(), url: $('#mUrl').value.trim()
    });
    const d = await api('/api/job/manual', { method: 'POST', body });
    $('#addMsg').className = 'msg ok';
    $('#addMsg').textContent = `已添加「${d.title}」，识别到 ${d.skills.length} 项技能`;
    ['#mTitle', '#mCompany', '#mCity', '#mUrl', '#mJd'].forEach(s => $(s).value = '');
    toast('岗位已添加');
    setTimeout(() => { closeDrawer('#addDrawer', '#addMask'); loadJobs(true); }, 900);
  } catch (e) { $('#addMsg').className = 'msg err'; $('#addMsg').textContent = e.message; }
};

$('#btnLogs').onclick = async () => {
  openDrawer('#logDrawer', '#logMask');
  $('#logBody').innerHTML = '<div class="empty" style="padding:24px">加载中…</div>';
  try {
    const d = await api('/api/logs');
    $('#logBody').innerHTML = d.items.length ? d.items.map(l => `
      <div class="log-item"><div>${esc(l.source)} · 抓取 ${l.fetched} 条 · 状态 ${esc(l.status)}</div>
      <div class="lg-t">${fmtTime(l.finished_at)}</div></div>`).join('') : '<div class="empty" style="padding:24px">暂无日志</div>';
  } catch (e) { $('#logBody').innerHTML = esc(e.message); }
};

/* ---------- 抓取 ---------- */
$('#btnCrawl').onclick = async () => {
  try {
    const d = await api('/api/crawl', { method: 'POST' });
    toast(d.message || '已启动');
    loadStatus(); setTimeout(() => { loadStatus(); if (STATE.jobs.length) loadJobs(true); }, 4000);
  } catch (e) { toast(e.message); }
};

/* ---------- Tabs ---------- */
$$('.tab').forEach(t => t.onclick = () => {
  $$('.tab').forEach(x => x.classList.remove('active'));
  $$('.pane').forEach(x => x.classList.remove('active'));
  t.classList.add('active');
  $('#pane-' + t.dataset.tab).classList.add('active');
  if (t.dataset.tab === 'jobs' && !STATE.jobs.length) loadJobs(true);
});

/* ---------- 初始化 ---------- */
(async function init() {
  loadStatus();
  setInterval(loadStatus, 60000);
  try {
    const d = await api('/api/resume/current');
    if (d.has_resume) {
      STATE.hasResume = true; STATE.resumeId = d.resume_id; STATE.profile = d.profile;
      STATE.recommendations = d.recommendations || [];
      renderProfile(); renderRec(); loadTargets();
    }
  } catch (e) {}
  loadJobs(true);
})();
