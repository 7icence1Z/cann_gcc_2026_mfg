const ESC_MAP = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
const escapeHtml = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ESC_MAP[c]);

export const QUESTION_TYPE_LABELS = {
  single_choice: '单选题',
  multiple_choice: '多选题',
  true_false: '判断题',
  fill_blank: '填空题',
};
export const QUESTION_TYPES = Object.keys(QUESTION_TYPE_LABELS);

export function diffLabel(d) {
  const n = Math.max(1, Math.min(5, d || 1));
  return `<span aria-label="难度${n}星">${'★'.repeat(n)}</span>`;
}

export function trapModalFocus(modal, e, closeCallback) {
  if (!modal.isConnected || getComputedStyle(modal).display === 'none') return;
  if (e.key === 'Escape') { e.preventDefault(); closeCallback(); return; }
  if (e.key !== 'Tab') return;
  const focusables = Array.from(modal.querySelectorAll(
    'button:not([disabled]), input:not([disabled]):not([type="hidden"]), a[href], select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"]):not([disabled])'
  )).filter(el => el.offsetParent !== null);
  if (focusables.length === 0) return;
  const first = focusables[0];
  const last = focusables[focusables.length - 1];
  if (e.shiftKey) {
    if (document.activeElement === first || !modal.contains(document.activeElement)) {
      e.preventDefault();
      try { last.focus({ preventScroll: true }); } catch { last.focus(); }
    }
  } else {
    if (document.activeElement === last || !modal.contains(document.activeElement)) {
      e.preventDefault();
      try { first.focus({ preventScroll: true }); } catch { first.focus(); }
    }
  }
}

export function createAnswerInputHandlers(form, answerInput, escapeHtml) {
  let choiceEditor = null;

  function renderAnswerInput(qType) {
    if (choiceEditor) { choiceEditor.destroy(); choiceEditor = null; }
    if (qType === 'single_choice' || qType === 'multiple_choice') {
      answerInput.innerHTML = '';
      choiceEditor = createChoiceEditor(answerInput, qType, escapeHtml);
    } else if (qType === 'true_false') {
      answerInput.innerHTML = '<select class="select" name="answer_tf" aria-label="答案"><option value="true">正确</option><option value="false">错误</option></select>';
    } else if (qType === 'fill_blank') {
      answerInput.innerHTML = '<textarea class="textarea" name="answer_fill" rows="3" placeholder="每行一个空格的答案" aria-label="答案"></textarea>';
    } else {
      answerInput.innerHTML = '';
    }
  }

  function getOptions() {
    return choiceEditor ? choiceEditor.getOptions() : [];
  }

  function getAnswer() {
    if (choiceEditor) return choiceEditor.getAnswer();
    const qType = form.question_type.value;
    if (qType === 'true_false') {
      const el = answerInput.querySelector('[name="answer_tf"]');
      return el ? [el.value] : [];
    }
    if (qType === 'fill_blank') {
      const el = answerInput.querySelector('[name="answer_fill"]');
      return el ? el.value.split('\n').map(s => s.trim()).filter(Boolean) : [];
    }
    return [];
  }

  function setOptions(opts) {
    if (choiceEditor) choiceEditor.setOptions(opts);
  }

  function setAnswer(ans) {
    if ((form.question_type.value === 'single_choice' || form.question_type.value === 'multiple_choice') && choiceEditor) {
      choiceEditor.setAnswer(ans || []);
    } else if (form.question_type.value === 'true_false') {
      const el = answerInput.querySelector('[name="answer_tf"]');
      if (el) el.value = (ans || [])[0] || 'true';
    } else if (form.question_type.value === 'fill_blank') {
      const el = answerInput.querySelector('[name="answer_fill"]');
      if (el) el.value = (ans || []).join('\n');
    }
  }

  return { renderAnswerInput, getOptions, getAnswer, setOptions, setAnswer };
}

const LETTERS = ['A','B','C','D','E','F','G','H','I','J'];
const MAX_OPTIONS = 10;

export function createChoiceEditor(container, qType, escapeHtml) {
  const inputType = qType === 'single_choice' ? 'radio' : 'checkbox';
  const radioName = 'choice_answer_' + Math.random().toString(36).slice(2, 8);
  let options = ['', ''];
  let checked = new Set();

  function render() {
    container.innerHTML = '';
    const wrap = document.createElement('div');
    wrap.className = 'is-flex-col-gap6';

    options.forEach((val, i) => {
      const row = document.createElement('div');
      row.className = 'is-flex-center-gap8 is-mb-0';

      const checkLabel = document.createElement('label');
      checkLabel.className = 'is-flex-center-gap6 is-cursor-pointer is-flex-shrink-0';
      const check = document.createElement('input');
      check.type = inputType;
      if (inputType === 'radio') check.name = radioName;
      check.checked = checked.has(i);
      check.setAttribute('aria-label', `选项${LETTERS[i]}是否为正确答案`);
      check.addEventListener('change', () => {
        if (inputType === 'radio') { checked = new Set([i]); }
        else { if (check.checked) checked.add(i); else checked.delete(i); }
      });
      checkLabel.appendChild(check);
      const letterSpan = document.createElement('span');
      letterSpan.className = 'is-font-weight-600 is-min-w-12';
      letterSpan.textContent = LETTERS[i];
      checkLabel.appendChild(letterSpan);
      row.appendChild(checkLabel);

      const input = document.createElement('input');
      input.className = 'field';
      input.value = val;
      input.placeholder = '选项' + LETTERS[i] + '内容';
      input.maxLength = 500;
      input.addEventListener('input', () => { options[i] = input.value; });
      row.appendChild(input);

      if (options.length > 1) {
        const delBtn = document.createElement('button');
        delBtn.type = 'button';
        delBtn.className = 'btn small is-flex-shrink-0';
        delBtn.textContent = '删除';
        delBtn.addEventListener('click', () => {
          options.splice(i, 1);
          const newChecked = new Set();
          checked.forEach(idx => { if (idx < i) newChecked.add(idx); else if (idx > i) newChecked.add(idx - 1); });
          checked = newChecked;
          render();
        });
        row.appendChild(delBtn);
      }

      wrap.appendChild(row);
    });

    if (options.length < MAX_OPTIONS) {
      const addBtn = document.createElement('button');
      addBtn.type = 'button';
      addBtn.className = 'btn small';
      addBtn.textContent = '添加选项';
      addBtn.addEventListener('click', () => { options.push(''); render(); });
      wrap.appendChild(addBtn);
    }

    container.appendChild(wrap);
  }

  render();

  return {
    getOptions() { return options.map(s => s.trim()).filter(Boolean); },
    getAnswer() { return Array.from(checked).filter(i => options[i] && options[i].trim()).map(i => options[i].trim()); },
    setOptions(opts) { options = (opts && opts.length) ? [...opts] : ['', '']; checked = new Set(); render(); },
    setAnswer(ans) {
      const ansSet = new Set(ans || []);
      checked = new Set();
      options.forEach((opt, i) => { if (ansSet.has(opt)) checked.add(i); });
      render();
    },
    destroy() { container.innerHTML = ''; },
  };
}

/**
 * 通用确认弹窗。
 * @param {string} message 确认文案（内部会 escapeHtml）
 * @param {AbortSignal} [sig] 可选。传入时：若已 abort 立即关闭并 resolve(false)；
 *   之后 abort 会触发清理并 resolve(false)，用于弹窗/组件卸载、路由切换时自动取消，
 *   避免确认框残留或 Promise 悬挂。普通页面无需外部取消，只传 message 即可。
 * @returns {Promise<boolean>} 用户点“确认”为 true，点“取消”/Esc/遮罩/hash 变化/abort 为 false
 */
export function showConfirm(message, sig) {
  return new Promise((resolve) => {
    const prevFocus = document.activeElement;
    const overlay = document.createElement('div');
    overlay.className = 'modal-mask is-confirm-overlay';
    const safeMsg = escapeHtml(message);
    overlay.innerHTML = `<div class="card is-confirm-dialog" role="alertdialog" aria-modal="true" aria-labelledby="tc-confirm-title" aria-describedby="tc-confirm-desc">
      <h3 id="tc-confirm-title" class="is-confirm-dialog-title">确认</h3>
      <p id="tc-confirm-desc" class="is-confirm-dialog-desc">${safeMsg}</p>
      <div class="is-confirm-actions">
        <button class="btn small" type="button" data-role="cancel">取消</button>
        <button class="btn primary small" type="button" data-role="ok">确认</button>
      </div>
    </div>`;
    document.body.appendChild(overlay);
    const okBtn = overlay.querySelector('[data-role="ok"]');
    const cancelBtn = overlay.querySelector('[data-role="cancel"]');
    const cleanup = () => { overlay.remove(); document.removeEventListener('keydown', trapHandler); window.removeEventListener('hashchange', hashHandler); if (prevFocus && prevFocus.isConnected) try { prevFocus.focus(); } catch {} };
    const trapHandler = (e) => trapModalFocus(overlay, e, () => { cleanup(); resolve(false); });
    const hashHandler = () => { cleanup(); resolve(false); };
    document.addEventListener('keydown', trapHandler, sig ? { signal: sig } : undefined);
    window.addEventListener('hashchange', hashHandler, { once: true });
    if (sig) {
      if (sig.aborted) { cleanup(); resolve(false); return; }
      sig.addEventListener('abort', () => { cleanup(); resolve(false); }, { once: true });
    }
    okBtn.addEventListener('click', () => { cleanup(); resolve(true); });
    cancelBtn.addEventListener('click', () => { cleanup(); resolve(false); });
    cancelBtn.focus();
  });
}

export function buildTheoryDetailsHtml(items, opts) {
  const {
    idPrefix,
    noCorrectAnswerHint = '(暂无)',
    noExplanationHint = '暂无解析',
    gateByHasAnswer = false,
    escapeHtml: esc,
    renderMarkdown,
  } = opts;
  if (!Array.isArray(items) || items.length === 0) return '';

  const qnavDots = items.map((d, i) => {
    const cls = d.is_correct ? 'correct' : (d.user_answer && d.user_answer.length > 0 ? 'incorrect' : 'not-answered');
    const label = cls === 'correct' ? '正确' : cls === 'incorrect' ? '错误' : '未答';
    return `<button type="button" class="open-qnav-dot ${cls}" aria-label="第${i + 1}题, ${label}" data-qnav-index="${i}">${i + 1}</button>`;
  }).join('');

  const cards = items.map((d, i) => {
    const mark = d.is_correct ? '✓' : (d.user_answer && d.user_answer.length > 0 ? '✗' : '未答');
    const scoreText = d.is_correct ? `+${Number(d.score) || 0}分` : '0分';
    const cls = d.is_correct ? 'correct' : (d.user_answer && d.user_answer.length > 0 ? 'incorrect' : 'not-answered');
    const userAns = Array.isArray(d.user_answer) && d.user_answer.length > 0 ? d.user_answer.join(', ') : '(未答)';
    const hasAnswer = Array.isArray(d.correct_answer) && d.correct_answer.length > 0;
    const correctAns = hasAnswer ? d.correct_answer.join(', ') : noCorrectAnswerHint;
    const explanation = (gateByHasAnswer && !hasAnswer) ? noExplanationHint : (d.explanation || noExplanationHint);
    return `
    <div class="open-theory-result-item ${cls}" id="${idPrefix}${i}" tabindex="-1">
      <div class="open-theory-result-header">
        <span>第${i + 1}题 (${Number(d.max_score) || 0}分)</span>
        <span class="open-theory-result-mark">${mark}</span>
        <span class="open-theory-result-item-score">${scoreText}</span>
      </div>
      <div class="open-theory-result-answers">
        <div>你的答案: ${esc(userAns)}</div>
        <div>正确答案: ${esc(correctAns)}</div>
      </div>
      <div class="open-theory-result-explanation open-problem-markdown">${renderMarkdown(explanation, noExplanationHint)}</div>
    </div>`;
  }).join('');

  return `
    <div class="open-theory-result-qnav" role="group" aria-label="题号导航">
      ${qnavDots}
    </div>
    <div class="open-theory-result-details">${cards}</div>`;
}
