/* Browser dictation only: never submit automatically or upload audio to our API. */
window.setupVoiceInputs = function ({ isBusy, report }) {
  const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  const bindings = ['query', 'reply'].map(id => ({
    input: document.getElementById(id),
    button: document.getElementById(id + 'Mic'),
    status: document.getElementById(id + 'VoiceStatus')
  }));
  let active = null;
  function sync() {
    bindings.forEach(b => {
      b.button.disabled = !Recognition || isBusy() || b.input.disabled ||
        (b.input.id === 'reply' && document.getElementById('clarifyForm').hidden) ||
        (!!active && active.binding !== b);
      b.button.textContent = active?.binding === b ? '停止语音' : '语音输入';
      b.button.setAttribute('aria-pressed', String(active?.binding === b));
    });
  }
  function finish(session) {
    if (active !== session) return;
    clearTimeout(session.timer);
    clearTimeout(session.watchdog);
    session.binding.input.readOnly = session.wasReadOnly;
    active = null;
    sync();
  }
  function cancel() {
    if (!active) return;
    const session = active;
    finish(session);
    session.binding.status.textContent = '语音已结束，请检查已识别文字。';
    try { session.recognition.abort(); } catch (_) {}
  }
  function stop(session) {
    if (active !== session || session.stopping) return;
    session.stopping = true;
    clearTimeout(session.timer);
    clearTimeout(session.watchdog);
    session.binding.status.textContent = '正在完成识别…';
    try { session.recognition.stop(); } catch (_) { cancel(); return; }
    session.watchdog = setTimeout(() => {
      if (active === session) {
        const message = session.finals.size ? '识别文字已保留，请检查后提交。' :
          '麦克风已停止，但浏览器在线语音服务20秒内未返回最终文字。请检查代理或网络，或改用文字输入。';
        cancel();
        session.binding.status.textContent = message + (session.interim ? ' 临时识别：' + session.interim : '');
        report(message, !session.finals.size);
      }
    }, 20000);
  }
  bindings.forEach(binding => {
    if (!Recognition) binding.status.textContent = '当前浏览器不支持语音识别，请使用文字输入，或在支持此功能的浏览器中打开。';
    binding.button.addEventListener('click', () => {
      if (active?.binding === binding) { stop(active); return; }
      if (!Recognition || active || isBusy() || binding.input.disabled) return;
      let recognition;
      try { recognition = new Recognition(); }
      catch (_) { report('无法初始化语音服务，请使用文字输入。', true); return; }
      const session = { binding, recognition, original: binding.input.value.trim(),
        wasReadOnly: binding.input.readOnly, finals: new Map(), errored: false };
      active = session;
      binding.input.readOnly = true;
      recognition.lang = 'zh-CN';
      recognition.continuous = false;
      recognition.interimResults = true;
      recognition.maxAlternatives = 1;
      binding.status.textContent = '正在启动麦克风，请允许权限…';
      sync();
      recognition.onstart = () => {
        if (active === session) {
          clearTimeout(session.timer);
          session.timer = setTimeout(() => stop(session), 30000);
          binding.status.textContent = '正在听，请说出需求；说完可点击停止。';
        }
      };
      recognition.onresult = event => {
        if (active !== session) return;
        let interim = '';
        for (let i = event.resultIndex; i < event.results.length; i++) {
          const result = event.results[i];
          if (result.isFinal) session.finals.set(i, result[0].transcript);
          else interim += result[0].transcript;
        }
        session.interim = interim;
        const text = [...session.finals.entries()].sort((a,b) => a[0]-b[0]).map(v=>v[1]).join('');
        if (text) {
          const combined = [session.original, text].filter(Boolean).join(' ');
          binding.input.value = combined.slice(0, binding.input.maxLength > 0 ? binding.input.maxLength : 2000);
          binding.input.dispatchEvent(new Event('input', { bubbles: true }));
          binding.status.textContent = combined.length > binding.input.value.length ?
            '文字达到长度上限，已截断，请检查后提交。' : '已转为文字，请检查预算、品类和否定条件后提交。';
          // A final result is enough: some engines delay or omit the end event.
          // Single-utterance dictation does not need to keep the microphone open.
          finish(session);
          try { recognition.abort(); } catch (_) {}
        } else if (interim) binding.status.textContent = '识别中：' + interim;
      };
      recognition.onerror = event => {
        if (active !== session) return;
        session.errored = true;
        const errors = {
          'not-allowed': '麦克风权限被拒绝，请在浏览器设置中允许权限。',
          'service-not-allowed': '浏览器语音服务不可用，请改用文字输入。',
          'audio-capture': '没有可用麦克风，请检查设备连接。',
          'no-speech': '没有识别到语音，请重试或使用文字输入。',
          'network': 'Chrome或当前浏览器无法访问其在线语音识别服务。麦克风可用不代表服务可达，请检查代理或换网络后重试。',
          'language-not-supported': '语音服务不支持当前中文识别，请使用文字输入。'
        };
        binding.status.textContent = errors[event.error] || '语音识别未完成，请重试或使用文字输入。';
        report(binding.status.textContent, true);
        finish(session);
        try { recognition.abort(); } catch (_) {}
      };
      recognition.onend = () => {
        if (active !== session) return;
        if (!session.errored && !session.finals.size) binding.status.textContent = '没有获得可确认的文字，请重试或使用文字输入。';
        finish(session);
      };
      session.timer = setTimeout(() => stop(session), 30000);
      try { recognition.start(); }
      catch (_) {
        binding.status.textContent = '无法启动语音识别，请检查权限或使用文字输入。';
        report(binding.status.textContent, true);
        finish(session);
      }
    });
  });
  window.addEventListener('pagehide', cancel);
  sync();
  return { sync, cancel, get active() { return !!active; } };
};
