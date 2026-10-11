/* All personal requests share the current account binding and cancellation. */
(() => {
  const rawFetch = window.fetch.bind(window);
  const controllers = new Set();
  let user = null, csrf = null, ended = false;
  const $ = id => document.getElementById(id);
  const message = text => { $('accountMessage').textContent = text; };
  const make = (tag, text) => { const e = document.createElement(tag); e.textContent = text; return e; };
  function endAccount() {
    if (ended) return;
    ended = true;
    controllers.forEach(c => c.abort()); controllers.clear();
    window.dispatchEvent(new Event('account-ending'));
    localStorage.removeItem('agentTaskId');
    if (user) localStorage.removeItem('agentTaskId:' + user.id);
    $('app').hidden = true;
    location.replace('/login');
  }
  window.accountTaskStorage = {
    getItem: () => user ? localStorage.getItem('agentTaskId:' + user.id) : null,
    setItem: (key, value) => { if (user && !ended) localStorage.setItem('agentTaskId:' + user.id, value); },
    removeItem: () => { if (user) localStorage.removeItem('agentTaskId:' + user.id); }
  };
  window.accountReady = rawFetch('/auth/me', {cache:'no-store', credentials:'same-origin'}).then(async r => {
    if (!r.ok) throw new Error('请重新登录。');
    const d = await r.json(); user = d.user; csrf = d.csrf_token;
    $('accountName').textContent = user.username;
    $('accountId').textContent = 'User ID：' + user.id;
    $('user').value = user.id;
    $('app').hidden = false;
  }).catch(e => { endAccount(); throw e; });
  window.fetch = async (url, options = {}) => {
    await window.accountReady;
    if (ended) throw new Error('账户已退出。');
    const controller = new AbortController(); controllers.add(controller);
    const abort = () => controller.abort();
    if (options.signal?.aborted) controller.abort();
    options.signal?.addEventListener('abort', abort, {once:true});
    try {
      // Detect cookie changes from another tab before spending model API usage.
      const check = await rawFetch('/auth/me', {signal:controller.signal, cache:'no-store'});
      if (!check.ok || (await check.json()).user.id !== user.id) { endAccount(); throw new Error('登录状态已变化。'); }
      const headers = new Headers(options.headers);
      if (!['GET','HEAD','OPTIONS'].includes((options.method || 'GET').toUpperCase())) headers.set('X-CSRF-Token', csrf);
      const r = await rawFetch(url, {...options, headers, credentials:'same-origin', cache:'no-store', signal:controller.signal});
      if (r.status === 401) { endAccount(); throw new Error('会话已过期，请重新登录。'); }
      const after = await rawFetch('/auth/me', {signal:controller.signal, cache:'no-store'});
      if (ended || !after.ok || (await after.json()).user.id !== user.id) { endAccount(); throw new Error('登录状态已变化。'); }
      return r;
    } finally { controllers.delete(controller); options.signal?.removeEventListener('abort', abort); }
  };
  window.addEventListener('storage', e => { if (e.key === 'agentAccountChanged') endAccount(); });
  $('logout').addEventListener('click', async () => {
    $('logout').disabled = true;
    try {
      await window.accountReady;
      const r = await window.fetch('/auth/logout', {method:'POST'}).catch(e => { if (!ended) throw e; });
      if (r && !r.ok) throw new Error('退出失败，请重试。');
      localStorage.setItem('agentAccountChanged', crypto.randomUUID()); endAccount();
    } catch (e) { message(e.message); $('logout').disabled = false; }
  });
  async function json(url, options) {
    const r = await window.fetch(url, options); const d = await r.json();
    if (!r.ok) throw new Error(typeof d.detail === 'string' ? d.detail : '输入格式无效，请检查后重试。');
    return d;
  }
  const write = body => ({method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)});
  async function loadMemories() {
    const d = await json('/account/memories'); $('memoryList').replaceChildren();
    d.items.forEach(m => {
      const p = make('p', m.content + ' '), b = make('button', '删除'); b.type = 'button';
      b.addEventListener('click', async () => { if (window.accountBusy?.()) { message('请等待当前搜索完成后修改记忆。'); return; } b.disabled = true; try { await json('/account/memories/' + m.id, {method:'DELETE'}); await loadMemories(); } catch(e) { message(e.message); b.disabled = false; } });
      p.append(b); $('memoryList').append(p);
    });
    if (!d.items.length) $('memoryList').append(make('p', '尚未保存长期记忆。'));
  }
  async function loadChats() {
    const d = await json('/account/chats'); $('historyList').replaceChildren();
    d.items.forEach(chat => {
      const details = document.createElement('details'); details.append(make('summary', chat.query));
      chat.messages.forEach(m => details.append(make('p', (m.role === 'user' ? '你：' : 'Agent：') + m.content)));
      const b = make('button', '查看任务'); b.type = 'button';
      b.addEventListener('click', () => { $('taskLookup').value = chat.task_id; $('taskRefresh').click(); });
      details.append(b); $('historyList').append(details);
    });
    if (!d.items.length) $('historyList').append(make('p', '尚无聊天记录。'));
  }
  $('historyRefresh').addEventListener('click', () => loadChats().catch(e => message(e.message)));
  $('profileForm').addEventListener('submit', async e => {
    e.preventDefault();
    if (window.accountBusy?.()) { message('请等待当前搜索完成后修改偏好。'); return; }
    const split = id => $(id).value.split(/[,，、]/).map(x => x.trim()).filter(Boolean);
    const lo = $('priceMin').value, hi = $('priceMax').value;
    if ((lo === '') !== (hi === '')) { message('请同时填写偏好价格上下限，或同时留空。'); return; }
    const body = {preferred_price:lo === '' ? null : [Number(lo), Number(hi)], preferred_material:split('materials'), recent_categories:split('categories'), preferred_brands:split('brands')};
    try { await json('/account/profile', {...write(body), method:'PUT'}); message('偏好已保存，将用于后续搜索。'); } catch(e) { message(e.message); }
  });
  $('memoryForm').addEventListener('submit', async e => {
    e.preventDefault();
    if (window.accountBusy?.()) { message('请等待当前搜索完成后修改记忆。'); return; }
    try { await json('/account/memories', write({content:$('memoryText').value})); $('memoryText').value = ''; await loadMemories(); message('长期记忆已保存。'); } catch(e) { message(e.message); }
  });
  window.accountReady.then(async () => {
    const p = await json('/account/profile'); $('priceMin').value = p.preferred_price?.[0] ?? ''; $('priceMax').value = p.preferred_price?.[1] ?? '';
    $('materials').value = p.preferred_material.join('、'); $('categories').value = p.recent_categories.join('、'); $('brands').value = (p.preferred_brands || []).join('、');
    await Promise.all([loadMemories(), loadChats(), loadInferred()]);
  }).catch(e => { if (!ended) message(e.message); });

  const kindNames = {recent:'近期兴趣',stable:'稳定推断',explicit:'明确表达',manual:'已确认'};
  const stateNames = {active:'有效',expired:'已过期',deleted:'已删除',superseded:'已替代'};
  let learning = true;
  async function loadInferred() {
    const [settings, memories] = await Promise.all([json('/account/memory-settings'),json('/account/inferred-memories')]);
    learning = settings.enabled;
    $('learningToggle').textContent = learning ? '暂停自动学习' : '恢复自动学习';
    $('learningState').textContent = learning ? '自动学习已开启，仅处理开启后的新聊天。' : '自动学习已暂停，已有偏好仍可用于搜索；恢复后不补处理暂停期间的消息。';
    $('inferredList').replaceChildren();
    memories.items.forEach(m => {
      const box = document.createElement('details');
      box.append(make('summary',m.category+' · '+(m.polarity>0?'偏好':'不喜欢')+' '+(Array.isArray(m.value)?m.value.join('–')+'元':m.value)+' · '+kindNames[m.kind]+' · '+stateNames[m.status]));
      box.append(make('p','最近证据：'+new Date(m.last_seen*1000).toLocaleString()+' · 时间权重：'+m.time_weight.toFixed(3)+(m.expires?' · 到期：'+new Date(m.expires*1000).toLocaleString():'')));
      if(m.conflict)box.append(make('p','与手动设置的维度冲突，当前手动设置优先。确认此偏好将建立品类专属设置。'));
      m.evidence.forEach(e=>box.append(make('p','原文证据：'+e.quote+'（'+new Date(e.created*1000).toLocaleString()+'）')));
      const action = (label,method,suffix='') => {
        const b=make('button',label);b.type='button';
        b.addEventListener('click',async()=>{if(window.accountBusy?.()){message('请等待当前搜索完成。');return;}b.disabled=true;try{await json('/account/inferred-memories/'+m.id+suffix,{method});await loadInferred();message('记忆已更新，将用于下一次搜索。');}catch(e){message(e.message);b.disabled=false;}});
        box.append(b);
      };
      if(m.status==='active'&&m.kind!=='manual')action('确认并长期保留','POST','/confirm');
      if(m.status!=='deleted')action('删除并撤销现有证据','DELETE');
      $('inferredList').append(box);
    });
    if(!memories.items.length)$('inferredList').append(make('p','尚无系统推断的偏好。聊天保存后由后台分析，处理完成后点击刷新。'));
  }
  $('inferredRefresh').addEventListener('click',()=>loadInferred().catch(e=>message(e.message)));
  $('learningToggle').addEventListener('click',async()=>{const b=$('learningToggle');b.disabled=true;try{await json('/account/memory-settings',{...write({enabled:!learning}),method:'PUT'});await loadInferred();}catch(e){message(e.message);}finally{b.disabled=false;}});
  window.renderMemoryExplanation = explanation => {
    $('usedMemories').replaceChildren();
    if(!explanation?.preferences?.length)return;
    $('usedMemories').append(make('strong','本次使用的历史偏好（当前需求优先）'));
    explanation.preferences.forEach(m=>$('usedMemories').append(make('p',m.category+' · '+(m.polarity>0?'偏好':'不喜欢')+' '+JSON.stringify(m.value)+' · '+kindNames[m.kind]+' · 时间权重 '+m.time_weight.toFixed(3)+' · 证据 '+new Date(m.last_seen*1000).toLocaleString())));
  };
})();
