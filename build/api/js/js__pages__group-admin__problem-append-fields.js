const phases = { created: '等待开始', resuming: '等待恢复', draining: '等待已有评测完成', syncing: '同步评测机',
  publishing: '发布测试点', rebuilding: '重算成绩', completed: '已发布', rejected: '追加被拒绝',
  needs_attention: '需要处理', cancelled: '已取消' };
const machineStates = { pending: '待同步', sending: '同步中', succeeded: '已同步', rejected: '被拒绝', unknown: '结果未知' };

export function mountProblemAppendFields(container, problemId, { api, escapeHtml }) {
  container.innerHTML = `<div class="form-group"><div class="form-label">新增测试点</div></div>
    <div class="form-group"><label class="form-label" for="append-json">附件：测试数据(.json)</label>
      <input class="field" id="append-json" name="appendJsonFile" type="file" accept=".json,application/json" /></div>
    <div data-progress role="status" aria-live="polite"></div>
    <div class="toolbar is-mt-12" data-controls style="display:none"><button class="btn" type="button" data-resume style="display:none">继续任务</button>
      <button class="btn" type="button" data-cancel style="display:none">取消追加</button></div>
    <p data-error role="alert" style="overflow-wrap:anywhere"></p>`;
  const fileInput = container.querySelector('input[type=file]');
  const resume = container.querySelector('[data-resume]');
  const cancel = container.querySelector('[data-cancel]');
  const errorNode = container.querySelector('[data-error]');
  const endpoint = `/api/problems/${encodeURIComponent(problemId)}/case-append`;
  let closed = false, busy = false, saving = false;
  let timer, status, pendingKey;
  function dispose() {
    closed = true;
    clearTimeout(timer);
    window.removeEventListener('hashchange', dispose);
  }
  window.addEventListener('hashchange', dispose, { once: true });
  function render() {
    if (closed) return;
    const job = status?.job;
    const progress = container.querySelector('[data-progress]');
    const progressHtml = `${job
      ? `<p>${escapeHtml(phases[job.phase] || job.phase)} · 新增 ${Number(job.added_count)} 个测试点</p>
         <ul>${job.machines.map((machine, index) => `<li>评测机 ${index + 1}：${escapeHtml(machineStates[machine.state] || machine.state)}</li>`).join('')}</ul>
         ${job.error ? `<p>${escapeHtml(job.error)}</p>` : ''}` : ''}
         ${status?.unavailable ? `<p>${escapeHtml(status.unavailable)}</p>` : ''}
         ${status?.warning ? `<p>${escapeHtml(status.warning)}</p>` : ''}`;
    if (progress.dataset.content !== progressHtml) {
      progress.innerHTML = progressHtml;
      progress.dataset.content = progressHtml;
    }
    fileInput.disabled = busy || saving || !status || status.active || Boolean(status.unavailable);
    const canSync = job?.phase === 'completed' && status.pending_machines > 0;
    const canResume = canSync || job?.phase === 'needs_attention';
    const canCancel = ['draining', 'needs_attention'].includes(job?.phase) && !job.machines.some(item => ['sending', 'succeeded', 'unknown'].includes(item.state));
    resume.style.display = canResume ? '' : 'none';
    resume.textContent = canSync ? '同步剩余评测机' : '继续任务';
    const alreadyPublished = job?.machines.some(item => item.state === 'succeeded');
    resume.disabled = busy || saving || (Boolean(status?.unavailable) && !alreadyPublished);
    cancel.style.display = canCancel ? '' : 'none';
    cancel.disabled = busy || saving;
    container.querySelector('[data-controls]').style.display = canResume || canCancel ? '' : 'none';
  }
  async function poll() {
    clearTimeout(timer);
    if (closed || !container.isConnected) { dispose(); return; }
    try {
      status = await api(endpoint);
      if (pendingKey && status.job?.request_key === pendingKey && !['cancelled', 'rejected'].includes(status.job.phase)) {
        fileInput.value = '';
        pendingKey = null;
        errorNode.textContent = '';
      }
      render();
    } catch (error) { if (!closed) errorNode.textContent = error.message || '查询失败'; }
    finally { if (!closed) timer = setTimeout(poll, 5000); }
  }
  async function submit() {
    const file = fileInput.files?.[0];
    if (!file) return false;
    if (busy || closed) throw new Error('新增测试点任务正在处理');
    await poll();
    if (!status || status.active || status.unavailable) throw new Error(status?.unavailable || '测试点状态暂不可用，请稍后重试');
    if (status.warning && !window.confirm(`${status.warning}\n\n仍要追加测试点吗？`)) return false;
    busy = true;
    render();
    errorNode.textContent = '';
    const revision = status.revision;
    let failure;
    try {
      const bytes = await file.arrayBuffer();
      const hash = Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', bytes)), byte => byte.toString(16).padStart(2, '0')).join('');
      const storageKey = `cannjudge:append:${problemId}:${revision}:${hash}`;
      const prefix = `cannjudge:append:${problemId}:`;
      for (const oldKey of Object.keys(localStorage)) {
        if (oldKey.startsWith(prefix) && oldKey !== storageKey) localStorage.removeItem(oldKey);
      }
      let key = localStorage.getItem(storageKey);
      if (key === status.job?.request_key && ['cancelled', 'rejected'].includes(status.job.phase)) key = null;
      if (!key) { key = crypto.randomUUID(); localStorage.setItem(storageKey, key); }
      pendingKey = key;
      const data = new FormData();
      data.set('request_key', key);
      data.set('revision', String(revision));
      data.set('jsonFile', file);
      await api(endpoint, { method: 'POST', formData: data });
      fileInput.value = '';
    } catch (error) { failure = error; }
    finally { busy = false; if (!closed) await poll(); }
    // A status receipt also confirms acceptance when the POST response was lost.
    if (failure && (pendingKey || fileInput.files?.length)) {
      errorNode.textContent = failure.message || '请求未确认，请查询任务状态';
      throw failure;
    }
    return true;
  }
  async function control(action) {
    if (busy || saving || !status?.job) return;
    busy = true;
    render();
    errorNode.textContent = '';
    try { await api(`${endpoint}/${status.job._id}`, { method: 'POST', data: { action } }); }
    catch (error) { if (!closed) errorNode.textContent = error.message || '操作失败'; }
    finally { busy = false; if (!closed) await poll(); }
  }
  resume.addEventListener('click', () => control('resume'));
  cancel.addEventListener('click', () => control('cancel'));
  render();
  void poll();
  return { submit, dispose, hasFile: () => Boolean(fileInput.files?.length),
    setSaving(value) { saving = value; render(); } };
}
