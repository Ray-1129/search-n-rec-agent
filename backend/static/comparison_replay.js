/* Explicit benchmark replay entry. Ordinary Agent behavior remains the existing default. */
(() => {
  const params = new URLSearchParams(window.location.search);
  if (params.get('benchmark_replay') !== '1') return;
  window.setupBenchmarkReplay = () => {
    const notice = document.createElement('p');
    notice.className = 'notice';
    notice.id = 'benchmarkReplayNotice';
    notice.textContent = 'UI重放，非冻结批次原始输出 · 固定规则规划、智能意图理解、Top K=10、无用户画像。重放会产生额外API用量。';
    document.getElementById('form').before(notice);
    const model = params.get('model');
    if (['default', 'qwen_plus'].includes(model)) document.getElementById('llmModel').value = model;
    const query = params.get('query');
    if (query) document.getElementById('query').value = query.slice(0, 2000);
    document.getElementById('user').value = '';
  };
  window.applyBenchmarkReplay = body => {
    body.planner_mode = 'rules';
    body.user_id = null;
    body.top_k = 10;
  };
})();
