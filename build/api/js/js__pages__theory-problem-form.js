import { QUESTION_TYPE_LABELS, diffLabel, createAnswerInputHandlers, showConfirm } from './theory-constants.js';

export function buildProblemRows(list, { escapeHtml, archiveButtonHtml = '' }) {
  return (list || []).map(p => `<tr>
    <td>${escapeHtml(String(p.ID ?? p._id ?? '-'))}</td>
    <td>${escapeHtml(p.title)}</td>
    <td>${escapeHtml(QUESTION_TYPE_LABELS[p.question_type] || p.question_type)}</td>
    <td>${diffLabel(p.difficulty)}</td>
    <td>
      <button class="btn small" data-action="edit-problem" data-problem-id="${escapeHtml(String(p._id))}">编辑</button>
      <button class="btn small" data-action="delete-problem" data-problem-id="${escapeHtml(String(p._id))}" data-problem-title="${escapeHtml(p.title)}">删除</button>
      ${archiveButtonHtml ? archiveButtonHtml(p) : ''}
    </td>
  </tr>`).join('');
}

export function buildProblemFormHtml(idPrefix, catLevel1Options, typeOptions) {
  return `<form id="problem-bank-problem-form">
    <input type="hidden" name="problem_id" />
    <div class="form-group"><label class="form-label" for="${idPrefix}title">标题 <span class="is-required">*</span></label><input class="field" id="${idPrefix}title" name="title" required maxlength="200" /></div>
    <div class="form-group"><label class="form-label" for="${idPrefix}content">题干 (Markdown) <span class="is-required">*</span></label><textarea class="textarea" id="${idPrefix}content" name="content" rows="6" required maxlength="50000"></textarea></div>
    <fieldset class="form-group">
      <legend class="form-label">分类 <span class="is-required">*</span></legend>
      <select class="select is-mb-8" id="${idPrefix}cat-level1" aria-label="一级分类">
        <option value="">请选择一级</option>${catLevel1Options}
      </select>
      <select class="select" id="${idPrefix}category" name="category_id" required aria-label="二级分类">
        <option value="">请选择二级</option>
      </select>
    </fieldset>
    <div class="form-group">
      <label class="form-label" for="${idPrefix}type">题型 <span class="is-required">*</span></label>
      <select class="select" id="${idPrefix}type" name="question_type" required>
        ${typeOptions}
      </select>
    </div>
    <div class="form-group">
      <span class="form-label" data-role="answer-label">答案 <span class="is-required">*</span></span>
      <div data-role="answer-input"></div>
    </div>
    <div class="form-group" data-role="match-mode-group" style="display:none">
      <label class="form-label" for="${idPrefix}match-mode">匹配模式</label>
      <select class="select" id="${idPrefix}match-mode" name="match_mode">
        <option value="exact">精确匹配（大小写敏感）</option>
        <option value="insensitive">大小写不敏感</option>
      </select>
    </div>
    <div class="form-group"><label class="form-label" for="${idPrefix}explanation">解析 (Markdown, 可选)</label><textarea class="textarea" id="${idPrefix}explanation" name="explanation" rows="4" maxlength="20000"></textarea></div>
    <div class="form-group">
      <label class="form-label" for="${idPrefix}difficulty">难度 <span class="is-required">*</span></label>
      <select class="select" id="${idPrefix}difficulty" name="difficulty" required>
        <option value="1">1星</option><option value="2">2星</option><option value="3">3星</option><option value="4">4星</option><option value="5">5星</option>
      </select>
    </div>
  </form>`;
}

export function bindProblemForm(app, {
  escapeHtml, api, showToast, rerenderApp, navTo,
  scope, groupId, categories, idPrefix, basePath,
  selectedCat = null,
  onArchive = null,
}) {
  const drawerRoot = app.querySelector('.drawer-shell');
  const form = app.querySelector('#problem-bank-problem-form');
  const formTitle = app.querySelector('[data-role="drawer-form-title"]');
  const answerInput = app.querySelector('[data-role="answer-input"]');
  const answerLabel = app.querySelector('[data-role="answer-label"]');
  const submitBtn = app.querySelector('[data-role="drawer-submit"]');

  const { renderAnswerInput, getOptions, getAnswer, setOptions, setAnswer } = createAnswerInputHandlers(form, answerInput, escapeHtml);
  const matchModeGroup = app.querySelector('[data-role="match-mode-group"]');

  const updateAnswerLabel = (qType) => {
    if (qType === 'single_choice') answerLabel.innerHTML = '选项 (请选择一个正确答案) <span class="is-required">*</span>';
    else if (qType === 'multiple_choice') answerLabel.innerHTML = '选项 (请选择两个以上的正确答案) <span class="is-required">*</span>';
    else answerLabel.innerHTML = '答案 <span class="is-required">*</span>';
  };

  form.question_type.addEventListener('change', () => {
    const qType = form.question_type.value;
    renderAnswerInput(qType);
    updateAnswerLabel(qType);
    if (matchModeGroup) matchModeGroup.style.display = qType === 'fill_blank' ? '' : 'none';
  });

  const catLevel1Select = form.querySelector(`#${idPrefix}cat-level1`);
  const catLevel2Select = form.querySelector(`#${idPrefix}category`);
  const fillCatLevel2 = (parentId) => {
    const subs = categories.filter(c => c.level === 2 && String(c.parent_id) === String(parentId));
    catLevel2Select.innerHTML = '<option value="">请选择二级</option>' + subs.map(s => `<option value="${escapeHtml(String(s._id))}">${escapeHtml(s.name)}</option>`).join('');
  };
  catLevel1Select.addEventListener('change', () => fillCatLevel2(catLevel1Select.value));

  const closeForm = () => drawerRoot.classList.remove('drawer-open');

  const openForm = async (problemId = null) => {
    const problemContainer = app.querySelector('[data-role="problem-form-container"]');
    const categoryContainer = app.querySelector('[data-role="category-form-container"]');
    if (problemContainer) problemContainer.style.display = '';
    if (categoryContainer) categoryContainer.style.display = 'none';
    if (submitBtn) submitBtn.setAttribute('form', 'problem-bank-problem-form');
    form.reset();
    catLevel2Select.innerHTML = '<option value="">请选择二级</option>';
    renderAnswerInput(form.question_type.value);
    updateAnswerLabel(form.question_type.value);
    if (matchModeGroup) matchModeGroup.style.display = 'none';
    drawerRoot.classList.add('drawer-open');
    if (problemId) {
      formTitle.textContent = '加载中…';
      if (submitBtn) submitBtn.disabled = true;
      try {
        const resp = await api(`/api/bank-problems/${problemId}`);
        const p = resp?.data;
        if (!p) { showToast('题目加载失败', 'error'); closeForm(); return; }
        form.problem_id.value = problemId;
        form.title.value = p.title || '';
        form.content.value = p.content || '';
        const targetCat = categories.find(c => String(c._id) === String(p.category_id));
        if (targetCat && targetCat.parent_id) {
          catLevel1Select.value = String(targetCat.parent_id);
          fillCatLevel2(targetCat.parent_id);
          catLevel2Select.value = String(p.category_id);
        } else {
          showToast("原分类已删除，请重新选择分类");
        }
        form.question_type.value = p.question_type;
        renderAnswerInput(p.question_type);
        updateAnswerLabel(p.question_type);
        setOptions(p.options || []);
        setAnswer(p.answer || []);
        form.explanation.value = p.explanation || '';
        form.difficulty.value = String(p.difficulty);
        if (form.match_mode && p.match_mode) form.match_mode.value = p.match_mode;
        if (matchModeGroup) matchModeGroup.style.display = p.question_type === 'fill_blank' ? '' : 'none';
        formTitle.textContent = '编辑题目';
      } catch (e) {
        showToast(e.message || '加载题目失败', 'error', 10000);
        closeForm();
        return;
      } finally {
        if (submitBtn) submitBtn.disabled = false;
      }
    } else {
      formTitle.textContent = '添加题目';
      if (selectedCat) {
        const cat = categories.find(c => String(c._id) === selectedCat);
        if (cat) {
          if (cat.level === 1) {
            catLevel1Select.value = selectedCat;
            fillCatLevel2(selectedCat);
          } else if (cat.level === 2 && cat.parent_id) {
            catLevel1Select.value = String(cat.parent_id);
            fillCatLevel2(String(cat.parent_id));
            catLevel2Select.value = selectedCat;
          }
        }
      }
    }
  };

  app.querySelector('[data-action="add-problem"]')?.addEventListener('click', () => openForm());
  app.querySelector('[data-action="close-drawer-form"]')?.addEventListener('click', closeForm);
  app.querySelectorAll('[data-action="edit-problem"]').forEach(btn => {
    btn.addEventListener('click', () => openForm(btn.dataset.problemId));
  });

  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    if (submitBtn) submitBtn.disabled = true;
    const qType = form.question_type.value;
    const options = getOptions();
    const answer = getAnswer();
    if (qType === 'single_choice' && answer.length !== 1) { showToast('请选择一个正确答案', 'error'); if (submitBtn) submitBtn.disabled = false; return; }
    if (qType === 'multiple_choice' && answer.length < 2) { showToast('请至少选择两个正确答案', 'error'); if (submitBtn) submitBtn.disabled = false; return; }
    if (qType === 'fill_blank' && answer.length < 1) { showToast('请至少填写一个空的答案', 'error'); if (submitBtn) submitBtn.disabled = false; return; }
    const isEdit = Boolean(form.problem_id.value);
    const data = {
      title: form.title.value.trim(),
      content: form.content.value,
      category_id: form.category_id.value,
      question_type: qType,
      options: qType === 'single_choice' || qType === 'multiple_choice' ? options : [],
      answer,
      match_mode: qType === 'fill_blank' ? (form.match_mode?.value || 'exact') : undefined,
      explanation: form.explanation.value,
      difficulty: Number(form.difficulty.value),
    };
    try {
      if (isEdit) {
        await api(`/api/bank-problems/${form.problem_id.value}`, { method: 'PUT', data });
        showToast('题目已更新');
      } else {
        await api('/api/bank-problems', { method: 'POST', data: { ...data, scope, ...(groupId ? { group_id: groupId } : {}) } });
        showToast('题目已创建');
      }
      closeForm();
      rerenderApp();
    } catch (err) {
      showToast(err.message || '保存失败', 'error', 10000);
    } finally {
      if (submitBtn) submitBtn.disabled = false;
    }
  });

  app.querySelectorAll('[data-action="delete-problem"]').forEach(btn => {
    btn.addEventListener('click', async () => {
      if (!await showConfirm(`确认删除题目"${btn.dataset.problemTitle}"？`)) return;
      try {
        await api(`/api/bank-problems/${btn.dataset.problemId}`, { method: 'DELETE' });
        showToast('题目已删除');
        rerenderApp();
      } catch (err) {
        showToast(err.message || '删除失败', 'error', 10000);
      }
    });
  });

  if (onArchive) {
    app.querySelectorAll('[data-action="archive-problem"]').forEach(btn => {
      btn.addEventListener('click', () => onArchive(btn.dataset.problemId, btn.dataset.problemTitle));
    });
  }
};
