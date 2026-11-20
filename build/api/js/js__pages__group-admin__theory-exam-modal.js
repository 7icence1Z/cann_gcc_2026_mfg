// [可维护性] 本文件约1133行，包含组卷弹窗的全部逻辑（固定选题/随机规则/分类级联/预览）。
// 不拆分原因：四块逻辑共享弹窗 DOM 状态和事件处理函数，拆分后需传大量闭包引用，
// 前端无 TypeScript 类型约束，拆分反而增加运行时错误风险。当前功能正确。
// 若后续新增组卷功能导致超 1500 行，再拆为 theory-exam-rules.js + theory-exam-preview.js。
import { QUESTION_TYPE_LABELS, QUESTION_TYPES, diffLabel, trapModalFocus, showConfirm } from '../theory-constants.js';

const DEFAULT_SCORES = {
  single_choice: 5,
  multiple_choice: 10,
  true_false: 5,
  fill_blank: 10,
};

export function createTheoryExamModal(deps) {
  const {
    api, showToast, rerenderApp, escapeHtml,
    openOverlayModal, closeOverlayModal,
  } = deps;

  function renderTheoryExamModalHTML(existingExam, scope) {
    const isEdit = !!existingExam;
    const e = existingExam || {};
    const mode = e.theory_selection_mode || 'fixed';
    const hasSubmissions = e._hasSubmissions || false;
    const bankScope = scope || 'group';
    const bankScopeLabel = bankScope === 'global' ? '全局题库' : '仅本组题库';

    return `<div class="modal-mask is-hidden" id="theory-exam-modal" role="dialog" aria-modal="true" aria-labelledby="theory-exam-modal-title">
      <section class="card section is-theory-exam-modal-card">
        <div class="toolbar is-mb-12">
          <h3 class="section-title" id="theory-exam-modal-title">${isEdit ? '编辑理论试卷' : '创建理论试卷'}</h3>
          <button class="btn small" type="button" data-action="close-theory-exam-modal">关闭</button>
        </div>
        <div class="is-theory-exam-modal-body">
          <div class="form-group">
            <label class="form-label" for="te-title">试卷标题 <span class="is-required">*</span></label>
            <input class="field" id="te-title" value="${escapeHtml(e.title || '')}" placeholder="请输入试卷标题" maxlength="500" aria-required="true" />
          </div>
          <div class="form-group">
            <label class="form-label" for="te-name">试卷链接 <span class="is-required">*</span></label>
            <input class="field" id="te-name" value="${escapeHtml(e.name || '')}" placeholder="小写英文/数字/_/-" maxlength="32" pattern="[a-z0-9][a-z0-9_-]{0,31}" aria-required="true" />
          </div>
          <div class="form-group">
            <label class="form-label" for="te-desc">试卷简介 <span class="is-required">*</span></label>
            <textarea class="textarea" id="te-desc" placeholder="请输入试卷简介" maxlength="5000" aria-required="true">${escapeHtml(e.desc || '')}</textarea>
          </div>
          <div class="is-flex-center-gap16">
            <div class="form-group is-flex-basis-120">
              <label class="form-label" for="te-difficulty">难度</label>
              <select class="select" id="te-difficulty">
                ${[1,2,3,4,5].map(d => `<option value="${d}" ${Number(e.difficulty||1)===d?'selected':''}>${d}星</option>`).join('')}
              </select>
            </div>
            <div class="form-group is-flex-1">
              <label class="form-label" for="te-tags">标签</label>
              <input class="field" id="te-tags" value="${escapeHtml(Array.isArray(e.tags)?e.tags.join(','):'')}" placeholder="tag1,tag2" />
            </div>
          </div>

          <div class="is-theory-exam-section" role="region" aria-labelledby="te-section-config">
            <h4 class="is-theory-exam-section-title" id="te-section-config">考试配置</h4>
            <div class="is-flex-center-gap16 is-flex-wrap">
              <label class="is-inline-flex-center-gap6"><input type="checkbox" id="te-show-answer" ${e.theory_show_answer?'checked':''} /> 提交后展示答案</label>
              <div class="form-group is-flex-basis-160">
                <label class="form-label" for="te-pass-score">通过分数线</label>
                <input class="field" type="number" id="te-pass-score" value="${Number(e.theory_pass_score)||60}" min="1" max="100" />
              </div>
            </div>
            <div class="form-group">
              <label class="form-label" for="te-ranking-mode">排行榜取分 ${isEdit ? '<span class="is-muted">（创建后不可改）</span>' : ''}</label>
              <select class="select" id="te-ranking-mode" ${isEdit?'disabled':''}>
                <option value="latest" ${(e.ranking_submission_mode||'latest')==='latest'?'selected':''}>取最新提交</option>
                <option value="best" ${e.ranking_submission_mode==='best'?'selected':''}>取最高分</option>
              </select>
            </div>
            <fieldset class="is-theory-exam-quota">
              <legend class="form-label">提交配额</legend>
              <div class="is-flex-center-gap16 is-flex-wrap">
                <div class="form-group is-flex-basis-200">
                  <label class="form-label" for="te-max-attempts">总次数上限</label>
                  <input class="field" type="number" id="te-max-attempts" value="${e.theory_max_attempts!=null?(Number(e.theory_max_attempts)||''):''}" placeholder="空=不限总量" min="1" max="10000" />
                </div>
                <div class="form-group is-flex-basis-100">
                  <label class="form-label" for="te-quota-days">周期(天)</label>
                  <input class="field" type="number" id="te-quota-days" value="${Number(e.theory_quota_days)||1}" min="1" max="365" />
                </div>
                <div class="form-group is-flex-basis-120">
                  <label class="form-label" for="te-quota-limit">周期内次数</label>
                  <input class="field" type="number" id="te-quota-limit" value="${Number(e.theory_quota_limit)||50}" min="1" max="10000" />
                </div>
              </div>
              <p class="is-muted is-small">修改周期天数将清零重新计算，修改次数上限不影响已有记录</p>
            </fieldset>
          </div>

          <div class="is-theory-exam-section" role="region" aria-labelledby="te-section-mode">
            <h4 class="is-theory-exam-section-title" id="te-section-mode">组题模式</h4>
            <div class="is-flex-center-gap20 is-flex-wrap" role="radiogroup" aria-labelledby="te-section-mode">
              <label class="is-inline-flex-center-gap6"><input type="radio" name="te-mode" value="fixed" ${mode==='fixed'?'checked':''} ${hasSubmissions?'disabled':''} /> 固定组题 <span class="is-muted is-small">(手动选题, 每位学生相同)</span></label>
              <label class="is-inline-flex-center-gap6"><input type="radio" name="te-mode" value="random" ${mode==='random'?'checked':''} ${hasSubmissions?'disabled':''} /> 随机组题 <span class="is-muted is-small">(按规则抽题, 每位学生不同)</span></label>
            </div>
          </div>

          <div class="is-theory-exam-section" role="region" aria-labelledby="te-section-shuffle">
            <h4 class="is-theory-exam-section-title" id="te-section-shuffle">乱序设置</h4>
            <div class="is-flex-center-gap20 is-flex-wrap">
              <label class="is-inline-flex-center-gap6"><input type="checkbox" id="te-shuffle-questions" ${e.theory_shuffle_questions?'checked':''} ${hasSubmissions?'disabled':''} /> 题目乱序</label>
              <label class="is-inline-flex-center-gap6"><input type="checkbox" id="te-shuffle-options" ${e.theory_shuffle_options?'checked':''} ${hasSubmissions?'disabled':''} /> 选项乱序</label>
            </div>
          </div>

          ${hasSubmissions ? '<div class="is-theory-exam-notice" role="status">已有提交记录, 试卷题目和组题模式不可修改, 其他信息仍可编辑</div>' : ''}

          <div class="is-theory-exam-fixed-area${mode==='fixed'?'':' is-hidden'}"${mode!=='fixed'?' aria-hidden="true"':''}>
            <div class="is-theory-exam-section" role="region" aria-labelledby="te-section-select">
              <h4 class="is-theory-exam-section-title" id="te-section-select">选题 (${bankScopeLabel})</h4>
              <span class="is-muted is-small" id="te-selected-count" aria-live="polite">已选 0/50 道</span>
              <div class="is-flex-center-gap10 is-mb-8 is-flex-wrap">
                <select class="select" id="te-filter-cat" aria-label="分类筛选"><option value="">全部分类</option></select>
                <select class="select" id="te-filter-subcat" aria-label="小类筛选"><option value="">全部小类</option></select>
                <select class="select" id="te-filter-type" aria-label="题型筛选">
                  <option value="">全部题型</option>
                  ${QUESTION_TYPES.map(t => `<option value="${t}">${QUESTION_TYPE_LABELS[t]}</option>`).join('')}
                </select>
                <input class="field is-flex-1" id="te-search" placeholder="搜索题目" aria-label="搜索题目" maxlength="100" />
                <button class="btn small" type="button" id="te-search-btn">搜索</button>
              </div>
              <div class="is-theory-exam-bank-list" id="te-bank-list">
                <p class="is-muted">点击搜索加载题库题目</p>
              </div>
              <span class="is-muted is-small" id="te-bank-status" role="status" aria-live="polite"></span>
            </div>
            <div class="is-theory-exam-section" role="region" aria-labelledby="te-section-score">
              <h4 class="is-theory-exam-section-title" id="te-section-score">分值设置</h4>
              <div id="te-score-batch-area"></div>
              <div class="is-mt-8">
                <button class="btn small" type="button" data-action="te-toggle-individual" aria-expanded="false" aria-controls="te-score-individual-area" ${hasSubmissions?'disabled':''}>逐题微调</button>
              </div>
              <div id="te-score-individual-area" class="is-hidden"></div>
            </div>
            <div class="is-theory-exam-section" role="region" aria-label="固定组题总分">
              <div class="is-flex-center-gap10">
                ${hasSubmissions ? '<strong>总分已锁定</strong>' : '<strong>当前总分: <span id="te-fixed-total" aria-live="polite">0</span> / 100</strong>'}
                ${hasSubmissions ? '' : '<button class="btn small" type="button" data-action="te-autofill-100">自动凑满100</button>'}
              </div>
            </div>
          </div>

          <div class="is-theory-exam-random-area${mode==='random'?'':' is-hidden'}"${mode!=='random'?' aria-hidden="true"':''}>
            <div class="is-theory-exam-section" role="region" aria-labelledby="te-section-rules">
              <h4 class="is-theory-exam-section-title" id="te-section-rules">抽题规则</h4>
              <div id="te-rules-list"></div>
              <button class="btn small" type="button" data-action="te-add-rule" ${hasSubmissions?'disabled':''}>+ 添加规则</button>
            </div>
            <div class="is-theory-exam-section" role="region" aria-label="随机组题总览">
              ${hasSubmissions ? '<strong>组题规则已锁定，不可修改</strong>' : '<strong>总题数: <span id="te-random-count">0</span> 题　当前总分: <span id="te-random-total">0</span> / 100</strong>'}
              <div id="te-pool-cross-hint" role="status" aria-live="polite"></div>
            </div>
          </div>
        </div>

        <div class="toolbar is-mt-12 is-theory-exam-modal-footer">
          <span id="te-save-hint" class="is-error-text is-hidden" role="alert"></span>
          <button class="btn small" type="button" data-action="close-theory-exam-modal">取消</button>
          <button class="btn primary small" type="button" data-action="te-save" id="te-save-btn">保存试卷</button>
        </div>
      </section>
    </div>`;
  }

  let activeBindAbort = null;
  let activeBindCleanup = null;

  function bindTheoryExamModal({ app, groupId, contestId, scope, existingExam, onSuccess }) {
    const bankScope = scope || 'group';
    const modal = app.querySelector('#theory-exam-modal');
    if (!modal) return null;

    if (activeBindCleanup) { activeBindCleanup(); activeBindCleanup = null; }
    if (activeBindAbort) { activeBindAbort.abort(); activeBindAbort = null; }
    const listenerAbort = new AbortController();
    activeBindAbort = listenerAbort;
    const sig = listenerAbort.signal;
    let prevFocus = null;

    const isEdit = !!existingExam;
    const e = existingExam || {};
    const hasSubmissions = e._hasSubmissions || false;

    let categories = [];
    let bankProblems = [];
    let bankPage = 1;
    let bankTotal = 0;
    let selectedQuestions = [];
    let rules = [];
    let stashedFixed = null;
    let stashedRandom = null;
    let stashedBankState = null;
    let bankListLoaded = false;
    let currentMode = e.theory_selection_mode || 'fixed';
    let individualOpen = false;
    let debounceTimers = new Map();
    let debounceAborts = new Map();
    let searchAbort = null;
    let saveAbort = null;
    let isSaving = false;
    let isDirty = false;
    let poolCheckInFlight = 0;

    function createRule(src) {
      return {
        category_id: src ? String(src.category_id || '') : '',
        question_type: src ? (src.question_type || 'single_choice') : 'single_choice',
        count: src ? (src.count || 1) : 1,
        score_per_question: src ? (src.score_per_question || 5) : 5,
        difficulty_min: src ? (src.difficulty_min || 1) : 1,
        difficulty_max: src ? (src.difficulty_max || 5) : 5,
        _poolStatus: null,
      };
    }

    function cleanupResources() {
      debounceTimers.forEach(t => clearTimeout(t));
      debounceTimers.clear();
      debounceAborts.forEach(a => a.abort());
      debounceAborts.clear();
      if (searchAbort) { searchAbort.abort(); searchAbort = null; }
      if (saveAbort) { saveAbort.abort(); saveAbort = null; }
      if (selectedCountTimer) { clearTimeout(selectedCountTimer); selectedCountTimer = null; }
    }

    function close() {
      isSaving = false;
      cleanupResources();
      closeOverlayModal(modal, 'theory-exam');
      if (listenerAbort) listenerAbort.abort();
      if (prevFocus && typeof prevFocus.focus === 'function') {
        try { prevFocus.focus({ preventScroll: true }); } catch { prevFocus.focus(); }
      }
    }

    activeBindCleanup = cleanupResources;

    let isConfirming = false;
    async function confirmClose() {
      if (isConfirming) return;
      isConfirming = true;
      try {
        if (isDirty && !await showConfirm('有未保存的更改，确认关闭？', sig)) return;
        close();
      } finally { isConfirming = false; }
    }

    modal.querySelectorAll('[data-action="close-theory-exam-modal"]').forEach(btn => {
      btn.addEventListener('click', confirmClose, { signal: sig });
    });
    modal.addEventListener('click', (ev) => {
      if (ev.target === modal) {
        confirmClose();
      }
    }, { signal: sig });

    const focusTrapHandler = (ev) => { if (isConfirming) return; trapModalFocus(modal, ev, confirmClose); };
    document.addEventListener('keydown', focusTrapHandler, { signal: sig });

    ['te-title', 'te-name', 'te-desc'].forEach(id => {
      const el = modal.querySelector('#' + id);
      if (el) el.addEventListener('input', () => { isDirty = true; updateSaveButton(); }, { signal: sig });
    });

    ['te-show-answer', 'te-shuffle-questions', 'te-shuffle-options', 'te-ranking-mode'].forEach(id => {
      const el = modal.querySelector('#' + id);
      if (el) el.addEventListener('change', () => { isDirty = true; }, { signal: sig });
    });
    ['te-pass-score', 'te-difficulty', 'te-tags', 'te-max-attempts', 'te-quota-days', 'te-quota-limit'].forEach(id => {
      const el = modal.querySelector('#' + id);
      if (el) el.addEventListener('input', () => { isDirty = true; }, { signal: sig });
      if (el && el.tagName === 'SELECT') {
        el.addEventListener('change', () => { isDirty = true; }, { signal: sig });
      }
    });

    async function loadCategories(signal) {
      try {
        const catQuery = bankScope === 'global' ? { scope: 'global' } : { scope: 'group', group_id: groupId };
        const resp = await api('/api/problem-bank-categories', { query: catQuery, signal });
        categories = resp?.data || [];
      } catch (err) { if (err.name === 'AbortError') return; categories = []; showToast(err.message || '分类加载失败，请检查网络', 'error'); }
      const catSelect = modal.querySelector('#te-filter-cat');
      if (catSelect) {
        const level1 = categories.filter(c => c.level === 1);
        catSelect.innerHTML = '<option value="">全部分类</option>' +
          level1.map(c => `<option value="${escapeHtml(String(c._id))}">${escapeHtml(c.name)}</option>`).join('');
      }
      renderRulesList();
    }

    function populateSubcatDropdown(parentId, selectEl) {
      if (!selectEl) return;
      const subs = categories.filter(c => c.level === 2 && String(c.parent_id) === String(parentId));
      selectEl.innerHTML = '<option value="">全部小类</option>' +
        subs.map(c => `<option value="${escapeHtml(String(c._id))}">${escapeHtml(c.name)}</option>`).join('');
    }

    const filterCat = modal.querySelector('#te-filter-cat');
    const filterSubcat = modal.querySelector('#te-filter-subcat');
    if (filterCat) {
      filterCat.addEventListener('change', () => {
        populateSubcatDropdown(filterCat.value, filterSubcat);
      }, { signal: sig });
    }

    async function loadBankProblems(page, signal) {
      if (page != null) bankPage = page;
      const listEl = modal.querySelector('#te-bank-list');
      if (!listEl) return;
      listEl.innerHTML = '<p class="is-muted">加载中…</p>';
      const searchBtnEl = modal.querySelector('#te-search-btn');
      const searchBtnOriginalText = searchBtnEl ? searchBtnEl.textContent : '';
      if (searchBtnEl) { searchBtnEl.disabled = true; searchBtnEl.textContent = '搜索中…'; }
      try {
        const query = {
          ...(bankScope === 'global' ? { scope: 'global' } : { scope: 'group', group_id: groupId }),
          page: bankPage, size: 100,
          ...(filterSubcat?.value
            ? { category_id: filterSubcat.value }
            : filterCat?.value
              ? { parent_category_id: filterCat.value }
              : {}),
          question_type: modal.querySelector('#te-filter-type')?.value || undefined,
          q: modal.querySelector('#te-search')?.value?.trim() || undefined,
        };
        const resp = await api('/api/bank-problems', { query, signal });
        bankProblems = resp?.data?.list || [];
        bankTotal = Number(resp?.data?.total) || 0;
        bankListLoaded = true;
        renderBankList();
      } catch (err) {
        if (err.name === 'AbortError') return;
        listEl.innerHTML = `<p class="is-error-text" role="alert">加载失败: ${escapeHtml(err.message||'')}</p>`;
      } finally {
        if (searchBtnEl && !signal?.aborted) { searchBtnEl.disabled = false; searchBtnEl.textContent = searchBtnOriginalText; }
      }
    }

    function renderBankList() {
      const listEl = modal.querySelector('#te-bank-list');
      if (!listEl) return;
      const statusEl = modal.querySelector('#te-bank-status');
      if (!bankProblems.length) {
        listEl.innerHTML = '<p class="is-muted">暂无题目, 请先在题库管理页添加</p>';
        if (statusEl) statusEl.textContent = '';
        return;
      }
      const selectedIds = new Set(selectedQuestions.map(q => String(q.bank_question_id)));
      const totalPages = Math.ceil(bankTotal / 100) || 1;
      const paginationHtml = bankTotal > 100 ? `
        <div class="is-flex-center-gap10 is-mt-8">
          <button class="btn small" type="button" id="te-bank-prev" ${bankPage <= 1 ? 'disabled' : ''}>上一页</button>
          <span class="is-muted is-small">第${bankPage}/${totalPages}页 (共${bankTotal}题)</span>
          <button class="btn small" type="button" id="te-bank-next" ${bankPage >= totalPages ? 'disabled' : ''}>下一页</button>
        </div>` : '';
      listEl.innerHTML = `<div class="is-theory-exam-bank-items is-bank-scroll-list">
        ${bankProblems.map(p => {
          const id = String(p._id);
          const checked = selectedIds.has(id) ? 'checked' : '';
          const qtype = QUESTION_TYPE_LABELS[p.question_type] || p.question_type || '-';
          return `<label class="is-theory-exam-bank-item${checked ? ' is-checked' : ''}${hasSubmissions ? ' is-input-disabled' : ''}">
            <input type="checkbox" data-bank-id="${escapeHtml(id)}" data-bank-type="${escapeHtml(p.question_type||'')}" data-bank-title="${escapeHtml(p.title||'')}" data-bank-diff="${Number(p.difficulty)||1}" data-bank-id-num="${escapeHtml(p.ID||'')}" ${checked} ${hasSubmissions?'disabled':''} />
            <span class="is-bank-id">${escapeHtml(p.ID||'-')}</span>
            <span class="is-bank-title">${escapeHtml(p.title||'-')}</span>
            <span class="pill ghost">${escapeHtml(qtype)}</span>
            <span class="is-muted is-small">${diffLabel(p.difficulty)}</span>
          </label>`;
        }).join('')}
      </div>${paginationHtml}`;

      if (statusEl) statusEl.textContent = `共${bankTotal}题，当前显示第${(bankPage-1)*100+1}-${Math.min(bankPage*100, bankTotal)}题`;

      listEl.querySelectorAll('input[type="checkbox"][data-bank-id]').forEach(cb => {
        cb.addEventListener('change', () => {
          const id = cb.dataset.bankId;
          const label = cb.closest('.is-theory-exam-bank-item');
          if (label) label.classList.toggle('is-checked', cb.checked);
          if (cb.checked) {
            if (selectedQuestions.length >= 50) {
              showToast('最多选择50道题', 'error');
              cb.checked = false;
              if (label) label.classList.remove('is-checked');
              return;
            }
            selectedQuestions.push({
              bank_question_id: id,
              score: DEFAULT_SCORES[cb.dataset.bankType] || 5,
              question_type: cb.dataset.bankType,
              title: cb.dataset.bankTitle,
              difficulty: Number(cb.dataset.bankDiff) || 1,
              ID: cb.dataset.bankIdNum,
            });
          } else {
            selectedQuestions = selectedQuestions.filter(q => String(q.bank_question_id) !== id);
          }
          isDirty = true;
          renderScoreArea();
          updateFixedTotal();
        }, { signal: sig });
      });

      const prevBtn = modal.querySelector('#te-bank-prev');
      if (prevBtn) prevBtn.addEventListener('click', () => { if (bankPage > 1) loadBankProblems(bankPage - 1); }, { signal: sig });
      const nextBtn = modal.querySelector('#te-bank-next');
      if (nextBtn) nextBtn.addEventListener('click', () => { if (bankPage < totalPages) loadBankProblems(bankPage + 1); }, { signal: sig });
    }

    const searchBtn = modal.querySelector('#te-search-btn');
    if (searchBtn) searchBtn.addEventListener('click', () => {
      if (searchAbort) searchAbort.abort();
      searchAbort = new AbortController();
      loadBankProblems(1, searchAbort.signal);
    }, { signal: sig });
    const searchInput = modal.querySelector('#te-search');
    if (searchInput) {
      searchInput.addEventListener('keydown', (ev) => {
        if (ev.key === 'Enter') {
          ev.preventDefault();
          if (searchAbort) searchAbort.abort();
          searchAbort = new AbortController();
          loadBankProblems(1, searchAbort.signal);
        }
      }, { signal: sig });
    }

    function renderScoreArea() {
      renderBatchArea();
      renderIndividualArea();
    }

    function renderBatchArea() {
      const el = modal.querySelector('#te-score-batch-area');
      if (!el) return;
      const byType = {};
      for (const q of selectedQuestions) {
        if (!byType[q.question_type]) byType[q.question_type] = [];
        byType[q.question_type].push(q);
      }
      el.innerHTML = Object.keys(byType).length ? `
        <p class="is-muted is-small is-mb-4">按题型批量设置:</p>
        ${Object.entries(byType).map(([type, qs]) => {
          const label = QUESTION_TYPE_LABELS[type] || type;
          const allSame = qs.every(q => q.score === qs[0].score);
          const perScore = allSame ? String(Number(qs[0].score) || 0) : '';
          return `<div class="is-flex-center-gap10 is-mb-4">
            <span class="is-w-60">${escapeHtml(label)}</span>
            <span>每题</span>
            <input class="field is-w-60" type="number" data-batch-type="${escapeHtml(type)}" value="${perScore}" min="1" max="50" aria-label="${escapeHtml(label)}批量分值" ${hasSubmissions?'disabled':''} />
            <span data-role="batch-total">分 × ${qs.length}题 = ${qs.reduce((s, q) => s + (q.score || 0), 0)}分</span>
          </div>`;
        }).join('')}
      ` : (hasSubmissions ? '<p class="is-muted">试卷题目已锁定，不可修改</p>' : '<p class="is-muted">请先选题</p>');

      el.querySelectorAll('input[data-batch-type]').forEach(input => {
        input.addEventListener('input', () => {
          const type = input.dataset.batchType;
          const score = Math.max(1, Math.min(50, Number(input.value) || 1));
          if (String(score) !== input.value) input.value = String(score);
          for (const q of selectedQuestions) {
            if (q.question_type === type) q.score = score;
          }
          isDirty = true;
          const qs = selectedQuestions.filter(q => q.question_type === type);
          const span = input.parentElement.querySelector('[data-role="batch-total"]');
          if (span) span.textContent = `分 × ${qs.length}题 = ${qs.reduce((s, q) => s + (q.score || 0), 0)}分`;
          renderIndividualArea();
          updateFixedTotal();
        }, { signal: sig });
      });
    }

    function renderIndividualArea() {
      const el = modal.querySelector('#te-score-individual-area');
      if (!el) return;
      const shouldHide = !individualOpen || !selectedQuestions.length;
      el.classList.toggle('is-hidden', shouldHide);
      if (shouldHide) {
        el.innerHTML = '';
        return;
      }
      el.innerHTML = `<div class="is-theory-exam-individual-list is-individual-scroll-list">
        ${selectedQuestions.map((q, i) => {
          const label = QUESTION_TYPE_LABELS[q.question_type] || q.question_type;
          return `<div class="is-flex-center-gap10 is-mb-4">
            <span class="is-muted is-small is-w-24">ID:${escapeHtml(q.ID||'-')}</span>
            <span class="is-flex-1-ellipsis">${escapeHtml(q.title||'')}</span>
            <span class="pill ghost is-small">${escapeHtml(label)}</span>
            <span>分值</span>
            <input class="field is-w-60" type="number" data-individual-idx="${i}" value="${Number(q.score)||0}" min="1" max="50" aria-label="第${i+1}题分值" ${hasSubmissions?'disabled':''} />
          </div>`;
        }).join('')}
      </div>`;

      el.querySelectorAll('input[data-individual-idx]').forEach(input => {
        input.addEventListener('input', () => {
          const idx = Number(input.dataset.individualIdx);
          const score = Math.max(1, Math.min(50, Number(input.value) || 1));
          if (String(score) !== input.value) input.value = String(score);
          if (selectedQuestions[idx]) selectedQuestions[idx].score = score;
          isDirty = true;
          const batchArea = modal.querySelector('#te-score-batch-area');
          if (batchArea) {
            batchArea.querySelectorAll('input[data-batch-type]').forEach(bInput => {
              const type = bInput.dataset.batchType;
              const qs = selectedQuestions.filter(q => q.question_type === type);
              if (!qs.length) return;
              const allSame = qs.every(q => q.score === qs[0].score);
              bInput.value = allSame ? String(qs[0].score || 0) : '';
              const span = bInput.parentElement.querySelector('[data-role="batch-total"]');
              if (span) span.textContent = `分 × ${qs.length}题 = ${qs.reduce((s, q) => s + (q.score || 0), 0)}分`;
            });
          }
          updateFixedTotal();
        }, { signal: sig });
      });
    }

    const toggleIndividualBtn = modal.querySelector('[data-action="te-toggle-individual"]');
    if (toggleIndividualBtn) {
      toggleIndividualBtn.addEventListener('click', () => {
        individualOpen = !individualOpen;
        toggleIndividualBtn.setAttribute('aria-expanded', String(individualOpen));
        toggleIndividualBtn.textContent = individualOpen ? '收起逐题微调' : '逐题微调';
        renderIndividualArea();
      }, { signal: sig });
    }

    let selectedCountTimer = null;
    function updateFixedTotal() {
      const total = selectedQuestions.reduce((s, q) => s + (q.score || 0), 0);
      const el = modal.querySelector('#te-fixed-total');
      if (el) el.textContent = String(total);
      const countEl = modal.querySelector('#te-selected-count');
      if (countEl) {
        const newText = `已选 ${selectedQuestions.length}/50 道`;
        if (selectedCountTimer) clearTimeout(selectedCountTimer);
        selectedCountTimer = setTimeout(() => { countEl.textContent = newText; selectedCountTimer = null; }, 300);
      }
      updateSaveButton();
    }

    const autofillBtn = modal.querySelector('[data-action="te-autofill-100"]');
    if (autofillBtn) {
      autofillBtn.addEventListener('click', () => {
        if (!selectedQuestions.length) { showToast('请先选题', 'error'); return; }
        isDirty = true;
        let diff = 100 - selectedQuestions.reduce((s, q) => s + (q.score || 0), 0);
        let iter = 0;
        while (diff !== 0 && iter < 100) {
          let changed = false;
          for (let i = selectedQuestions.length - 1; i >= 0 && diff !== 0; i--) {
            if (diff > 0) {
              const add = Math.min(diff, 5, 50 - selectedQuestions[i].score);
              if (add > 0) { selectedQuestions[i].score += add; diff -= add; changed = true; }
            } else {
              const sub = Math.min(-diff, 5, selectedQuestions[i].score - 1);
              if (sub > 0) { selectedQuestions[i].score -= sub; diff += sub; changed = true; }
            }
          }
          if (!changed) break;
          iter++;
        }
        if (diff !== 0) showToast(`无法精确凑满100, 当前差${diff}分`, 'error');
        renderScoreArea();
        updateFixedTotal();
      }, { signal: sig });
    }

    function renderRulesList() {
      const el = modal.querySelector('#te-rules-list');
      if (!el) return;
      if (hasSubmissions && rules.length === 0) {
        el.innerHTML = '<p class="is-muted">组题规则已锁定，不可修改</p>';
        updateRandomSummary();
        updateCrossRuleHint();
        return;
      }
      el.innerHTML = rules.map((rule, i) => renderRuleItem(rule, i)).join('');
      rules.forEach((rule, i) => bindRuleItem(i));
      updateRandomSummary();
      updateCrossRuleHint();
    }

    function renderRuleItem(rule, i) {
      const ruleCat = categories.find(c => String(c._id) === String(rule.category_id));
      const parentId = ruleCat ? String(ruleCat.parent_id) : '';
      const catOptions = categories.filter(c => c.level === 1)
        .map(c => `<option value="${escapeHtml(String(c._id))}" ${parentId===String(c._id)?'selected':''}>${escapeHtml(c.name)}</option>`).join('');
      const subs = categories.filter(c => c.level === 2 && String(c.parent_id) === parentId);
      const subOptions = '<option value="">选择小类</option>' +
        subs.map(c => `<option value="${escapeHtml(String(c._id))}" ${String(rule.category_id)===String(c._id)?'selected':''}>${escapeHtml(c.name)}</option>`).join('');
      const typeOptions = QUESTION_TYPES.map(t =>
        `<option value="${t}" ${rule.question_type===t?'selected':''}>${QUESTION_TYPE_LABELS[t]}</option>`).join('');
      const subTotal = (rule.count||0) * (rule.score_per_question||0);
      let poolStatusHtml = '';
      if (rule._poolStatus && typeof rule._poolStatus === 'object') {
        const ps = rule._poolStatus;
        if (ps.ok) {
          poolStatusHtml = `<span class="is-pool-ok"><span aria-hidden="true">✓</span><span class="sr-only">成功: </span>${Number(ps.total)||0}道可用 (≥${Number(ps.needed)||0})</span>`;
        } else {
          poolStatusHtml = `<span class="is-pool-warn"><span aria-hidden="true">⚠</span><span class="sr-only">警告: </span>仅${Number(ps.total)||0}道可用 (<${Number(ps.needed)||0}!)</span>`;
        }
      }

      return `<div class="is-theory-exam-rule-item" data-rule-idx="${i}">
        <div class="is-flex-center-gap10 is-mb-4 is-flex-wrap">
          <strong>规则${i+1}</strong>
          <span class="is-muted is-small is-rule-subtotal">小计 ${subTotal}分</span>
          <span class="is-rule-pool-status" role="status" aria-live="polite">${poolStatusHtml}</span>
          <button class="btn small" type="button" data-action="te-delete-rule" data-rule-idx="${i}" ${hasSubmissions?'disabled':''}>删除规则</button>
        </div>
        <div class="is-flex-center-gap10 is-mb-4 is-flex-wrap">
          <select class="select" data-rule-field="parent_category_id" data-rule-idx="${i}" aria-label="规则${i+1} 分类" ${hasSubmissions?'disabled':''}>
            <option value="">选择分类</option>${catOptions}
          </select>
          <select class="select" data-rule-field="category_id" data-rule-idx="${i}" aria-label="规则${i+1} 小类" ${hasSubmissions?'disabled':''}>${subOptions}</select>
          <select class="select" data-rule-field="question_type" data-rule-idx="${i}" aria-label="规则${i+1} 题型" ${hasSubmissions?'disabled':''}>${typeOptions}</select>
        </div>
        <div class="is-flex-center-gap10 is-flex-wrap">
          <span>数量</span>
          <input class="field is-w-60" type="number" data-rule-field="count" data-rule-idx="${i}" value="${Number(rule.count)||1}" min="1" max="50" aria-label="规则${i+1} 数量" ${hasSubmissions?'disabled':''} />
          <span>每题</span>
          <input class="field is-w-60" type="number" data-rule-field="score_per_question" data-rule-idx="${i}" value="${Number(rule.score_per_question)||5}" min="1" max="50" aria-label="规则${i+1} 每题分值" ${hasSubmissions?'disabled':''} />
          <span>分</span>
          <span>难度</span>
          <select class="select is-w-60" data-rule-field="difficulty_min" data-rule-idx="${i}" aria-label="规则${i+1} 难度下限" ${hasSubmissions?'disabled':''}>
            ${[1,2,3,4,5].map(d=>`<option value="${d}" ${rule.difficulty_min===d?'selected':''}>${d}</option>`).join('')}
          </select>
          <span>～</span>
          <select class="select is-w-60" data-rule-field="difficulty_max" data-rule-idx="${i}" aria-label="规则${i+1} 难度上限" ${hasSubmissions?'disabled':''}>
            ${[1,2,3,4,5].map(d=>`<option value="${d}" ${rule.difficulty_max===d?'selected':''}>${d}</option>`).join('')}
          </select>
          <span class="is-diff-warn${(rule.difficulty_min||1)<=(rule.difficulty_max||5)?' is-hidden':''}" role="alert">难度范围无效</span>
        </div>
      </div>`;
    }

    function bindRuleItem(i) {
      const item = modal.querySelector(`.is-theory-exam-rule-item[data-rule-idx="${i}"]`);
      if (!item) return;

      item.querySelectorAll('[data-rule-field]').forEach(el => {
        const field = el.dataset.ruleField;
        const handler = () => {
          isDirty = true;
          if (field === 'parent_category_id') {
            rules[i].category_id = '';
            rules[i]._poolStatus = null;
            const catSelect = item.querySelector('[data-rule-field="category_id"]');
            if (catSelect) {
              const subs = categories.filter(c => c.level === 2 && String(c.parent_id) === String(el.value));
              catSelect.innerHTML = '<option value="">选择小类</option>' +
                subs.map(c => `<option value="${escapeHtml(String(c._id))}">${escapeHtml(c.name)}</option>`).join('');
            }
            const poolStatusEl = item.querySelector('.is-rule-pool-status');
            if (poolStatusEl) poolStatusEl.innerHTML = '';
            updateCrossRuleHint();
            updateSaveButton();
          } else if (field === 'category_id') {
            rules[i].category_id = el.value || '';
            rules[i]._poolStatus = null;
            const poolStatusEl = item.querySelector('.is-rule-pool-status');
            if (poolStatusEl) poolStatusEl.innerHTML = '';
            updateCrossRuleHint();
            debouncePoolCheck(i);
          } else if (field === 'question_type') {
            rules[i].question_type = el.value;
            rules[i]._poolStatus = null;
            const poolStatusEl = item.querySelector('.is-rule-pool-status');
            if (poolStatusEl) poolStatusEl.innerHTML = '';
            updateCrossRuleHint();
            debouncePoolCheck(i);
          } else if (field === 'count') {
            rules[i].count = Math.max(1, Math.min(50, Number(el.value) || 1));
            if (String(rules[i].count) !== el.value) el.value = String(rules[i].count);
            rules[i]._poolStatus = null;
          } else if (field === 'score_per_question') {
            rules[i].score_per_question = Math.max(1, Math.min(50, Number(el.value) || 1));
            if (String(rules[i].score_per_question) !== el.value) el.value = String(rules[i].score_per_question);
          } else if (field === 'difficulty_min') {
            rules[i].difficulty_min = Math.max(1, Math.min(5, Number(el.value) || 1));
            rules[i]._poolStatus = null;
          } else if (field === 'difficulty_max') {
            rules[i].difficulty_max = Math.max(1, Math.min(5, Number(el.value) || 5));
            rules[i]._poolStatus = null;
          }
          if (field === 'difficulty_min' || field === 'difficulty_max') {
            const warnEl = item.querySelector('.is-diff-warn');
            if (warnEl) warnEl.classList.toggle('is-hidden', (rules[i].difficulty_min || 1) <= (rules[i].difficulty_max || 5));
          }
          if (field === 'count' || field === 'score_per_question') {
            const subTotalEl = item.querySelector('.is-rule-subtotal');
            if (subTotalEl) subTotalEl.textContent = `小计 ${(rules[i].count||0) * (rules[i].score_per_question||0)}分`;
            updateRandomSummary();
          }
          if (field !== 'parent_category_id' && field !== 'category_id' && field !== 'question_type') debouncePoolCheck(i);
        };
        if (el.tagName === 'SELECT') {
          el.addEventListener('change', handler, { signal: sig });
        } else {
          el.addEventListener('input', handler, { signal: sig });
        }
      });

      const deleteBtn = item.querySelector('[data-action="te-delete-rule"]');
      if (deleteBtn) {
        deleteBtn.addEventListener('click', () => {
          const t = debounceTimers.get(i);
          if (t) clearTimeout(t);
          debounceTimers.delete(i);
          const a = debounceAborts.get(i);
          if (a) a.abort();
          debounceAborts.delete(i);
          rules.splice(i, 1);
          isDirty = true;
          debounceTimers.forEach(t => clearTimeout(t));
          debounceTimers.clear();
          debounceAborts.forEach(a => a.abort());
          debounceAborts.clear();
          renderRulesList();
          rules.forEach((_, idx) => debouncePoolCheck(idx));
        }, { signal: sig });
      }
    }

    function updateRandomSummary() {
      const totalCount = rules.reduce((s, r) => s + (r.count || 0), 0);
      const totalScore = rules.reduce((s, r) => s + (r.count || 0) * (r.score_per_question || 0), 0);
      const countEl = modal.querySelector('#te-random-count');
      const totalEl = modal.querySelector('#te-random-total');
      if (countEl) countEl.textContent = String(totalCount);
      if (totalEl) totalEl.textContent = String(totalScore);
      updateSaveButton();
    }

    function updateCrossRuleHint() {
      const hintEl = modal.querySelector('#te-pool-cross-hint');
      if (!hintEl) return;
      if (rules.length === 0) { hintEl.innerHTML = ''; return; }
      const allOk = rules.every(r => r._poolStatus && r._poolStatus.ok);
      hintEl.innerHTML = allOk ? '<p class="is-muted is-small is-mt-4">跨规则去重校验将在保存时执行</p>' : '';
    }

    function buildPoolQuery(rule, opts) {
      const query = {
        ...(bankScope === 'global' ? { scope: 'global' } : { scope: 'group', group_id: groupId }),
        page: opts?.page ?? 1, size: opts?.size ?? 1,
        category_id: rule.category_id,
        question_type: rule.question_type,
        difficulty_min: rule.difficulty_min || 1,
        difficulty_max: rule.difficulty_max || 5,
      };
      return query;
    }

    function debouncePoolCheck(i) {
      const oldTimer = debounceTimers.get(i);
      if (oldTimer) clearTimeout(oldTimer);
      const oldAbort = debounceAborts.get(i);
      if (oldAbort) oldAbort.abort();
      const timer = setTimeout(async () => {
        const rule = rules[i];
        if (!rule || !rule.category_id || !rule.question_type) return;
        const statusEl = modal.querySelector(`.is-theory-exam-rule-item[data-rule-idx="${i}"] .is-rule-pool-status`);
        if (statusEl) statusEl.textContent = '查询中…';
        const abort = new AbortController();
        debounceAborts.set(i, abort);
        poolCheckInFlight++;
        try {
          const query = buildPoolQuery(rule);
          const resp = await api('/api/bank-problems', { query, signal: abort.signal });
          const total = Number(resp?.data?.total) || 0;
          const needCnt = Number(rule.count) || 0;
          if (statusEl) {
            if (total >= needCnt) {
              statusEl.innerHTML = `<span class="is-pool-ok"><span aria-hidden="true">✓</span><span class="sr-only">成功: </span>${total}道可用 (≥${needCnt})</span>`;
            } else {
              statusEl.innerHTML = `<span class="is-pool-warn"><span aria-hidden="true">⚠</span><span class="sr-only">警告: </span>仅${total}道可用 (<${needCnt}!)</span>`;
            }
          }
          rule._poolStatus = { ok: total >= needCnt, total, needed: needCnt };
          updateCrossRuleHint();
        } catch (err) {
          if (err.name === 'AbortError') { if (statusEl) statusEl.textContent = ''; return; }
          if (statusEl) statusEl.textContent = '查询失败，请修改规则后重试';
          rule._poolStatus = { ok: false, total: 0, needed: Number(rule.count) || 0 };
        } finally {
          poolCheckInFlight--;
          updateSaveButton();
        }
      }, 300);
      debounceTimers.set(i, timer);
    }

    const addRuleBtn = modal.querySelector('[data-action="te-add-rule"]');
    if (addRuleBtn) {
      addRuleBtn.addEventListener('click', () => {
        rules.push(createRule());
        isDirty = true;
        renderRulesList();
        const lastRule = modal.querySelector('.is-theory-exam-rule-item:last-child select');
        if (lastRule) lastRule.focus();
      }, { signal: sig });
    }

    let isModeSwitching = false;
    const modeRadios = modal.querySelectorAll('input[name="te-mode"]');
    modeRadios.forEach(radio => {
      radio.addEventListener('change', async () => {
        if (radio.checked) {
          const newMode = radio.value;
          if (newMode === currentMode) return;
          if (isModeSwitching) { radio.checked = false; modal.querySelector(`input[name="te-mode"][value="${currentMode}"]`).checked = true; return; }
          isModeSwitching = true;
          if (currentMode === 'fixed' && selectedQuestions.length > 0) {
            if (!await showConfirm('切换到随机组题？当前固定组题数据将暂时保留, 切回可恢复。', sig)) {
              isModeSwitching = false;
              radio.checked = false;
              modal.querySelector(`input[name="te-mode"][value="${currentMode}"]`).checked = true;
              return;
            }
            stashedFixed = [...selectedQuestions];
          }
          if (currentMode === 'fixed') {
            stashedBankState = { bankPage, bankProblems, bankTotal };
          }
          if (currentMode === 'random' && rules.length > 0) {
            if (!await showConfirm('切换到固定组题？当前随机组题数据将暂时保留, 切回可恢复。', sig)) {
              isModeSwitching = false;
              radio.checked = false;
              modal.querySelector(`input[name="te-mode"][value="${currentMode}"]`).checked = true;
              return;
            }
            stashedRandom = [...rules];
          }
          currentMode = newMode;
          isDirty = true;
          debounceTimers.forEach(t => clearTimeout(t)); debounceTimers.clear();
          debounceAborts.forEach(a => a.abort()); debounceAborts.clear();
          if (currentMode === 'fixed') {
            if (stashedFixed) { selectedQuestions = stashedFixed; stashedFixed = null; }
            if (stashedBankState) { bankPage = stashedBankState.bankPage; bankProblems = stashedBankState.bankProblems; bankTotal = stashedBankState.bankTotal; stashedBankState = null; }
            if (bankListLoaded) renderBankList();
            renderScoreArea();
            updateFixedTotal();
          } else {
            if (stashedRandom) { rules = stashedRandom; stashedRandom = null; }
            renderRulesList();
          }
          const fixedArea = modal.querySelector('.is-theory-exam-fixed-area');
          const randomArea = modal.querySelector('.is-theory-exam-random-area');
          if (fixedArea) {
            fixedArea.classList.toggle('is-hidden', currentMode !== 'fixed');
            fixedArea.setAttribute('aria-hidden', String(currentMode !== 'fixed'));
          }
          if (randomArea) {
            randomArea.classList.toggle('is-hidden', currentMode !== 'random');
            randomArea.setAttribute('aria-hidden', String(currentMode !== 'random'));
          }
          isModeSwitching = false;
        }
      }, { signal: sig });
    });

    function updateSaveButton() {
      const btn = modal.querySelector('#te-save-btn');
      if (!btn) return;
      if (isSaving) return;
      const titleVal = modal.querySelector('#te-title')?.value?.trim() || '';
      const nameVal = modal.querySelector('#te-name')?.value?.trim() || '';
      const descVal = modal.querySelector('#te-desc')?.value?.trim() || '';
      if (!titleVal || !nameVal || !descVal) { btn.disabled = true; btn.title = '请填写标题、链接和简介'; return; }
      if (titleVal.length > 500 || descVal.length > 5000) { btn.disabled = true; btn.title = '标题或简介过长'; return; }
      if (hasSubmissions) { btn.disabled = false; return; }
      let canSave = true;
      let reason = '';
      if (currentMode === 'fixed') {
        const total = selectedQuestions.reduce((s, q) => s + (q.score || 0), 0);
        if (selectedQuestions.length < 2) { canSave = false; reason = '至少选择2道题'; }
        else if (selectedQuestions.length > 50) { canSave = false; reason = '最多选择50道题'; }
        else if (total !== 100) { canSave = false; reason = `总分需为100, 当前${total}分`; }
      } else {
        const totalCount = rules.reduce((s, r) => s + (r.count || 0), 0);
        const totalScore = rules.reduce((s, r) => s + (r.count || 0) * (r.score_per_question || 0), 0);
        if (rules.length === 0) { canSave = false; reason = '请至少添加1条规则'; }
        else if (totalCount < 2) { canSave = false; reason = '总题数至少2题'; }
        else if (totalCount > 50) { canSave = false; reason = '总题数最多50题'; }
        else if (totalScore !== 100) { canSave = false; reason = `总分需为100, 当前${totalScore}分`; }
        else if (!rules.every(r => r.category_id && r.question_type && (r.difficulty_min || 1) <= (r.difficulty_max || 5))) { canSave = false; reason = '规则配置不完整或难度范围无效'; }
        else if (poolCheckInFlight > 0) { canSave = false; reason = '正在检查题池可用性…'; }
        else if (rules.some(r => !r.category_id || !r.question_type)) { canSave = false; reason = '请完善所有规则的分类和题型'; }
        else if (rules.some(r => !r._poolStatus)) { canSave = false; reason = '正在检查题池可用性…'; }
        else if (rules.some(r => r._poolStatus && !r._poolStatus.ok)) { canSave = false; reason = '部分规则题池可用题目不足, 请修正后重试'; }
      }
      btn.disabled = !canSave;
      btn.title = canSave ? '' : reason;
      btn.setAttribute('aria-label', '保存试卷');
      const hintEl = modal.querySelector('#te-save-hint');
      if (hintEl) {
        hintEl.textContent = canSave ? '' : reason;
        hintEl.classList.toggle('is-hidden', canSave);
      }
    }

    const saveBtn = modal.querySelector('#te-save-btn');
    if (saveBtn) {
      saveBtn.addEventListener('click', async () => {
        if (isSaving) return;
        const title = modal.querySelector('#te-title')?.value?.trim() || '';
        const name = (modal.querySelector('#te-name')?.value?.trim() || '').toLowerCase();
        const desc = modal.querySelector('#te-desc')?.value?.trim() || '';
        if (!title || !name || !desc) { showToast('请填写标题、链接和简介', 'error'); return; }
        if (title.length > 500) { showToast('标题不超过500字符', 'error'); return; }
        if (desc.length > 5000) { showToast('简介不超过5000字符', 'error'); return; }
        if (!/^[a-z0-9][a-z0-9_-]{0,31}$/.test(name)) { showToast('试卷链接只能包含小写英文/数字/_/-, 且以字母或数字开头, 最长32字符', 'error'); return; }

        const tags = (modal.querySelector('#te-tags')?.value || '').split(',').map(t => t.trim()).filter(Boolean);
        if (tags.length > 20) { showToast('标签最多20个', 'error'); return; }
        if (tags.some(t => t.length > 50)) { showToast('每个标签最长50字符', 'error'); return; }

        const quotaDays = parseInt(modal.querySelector('#te-quota-days')?.value, 10);
        if (isNaN(quotaDays) || quotaDays < 1 || quotaDays > 365) { showToast('周期(天)需为1-365的整数', 'error'); return; }
        const quotaLimit = parseInt(modal.querySelector('#te-quota-limit')?.value, 10);
        if (isNaN(quotaLimit) || quotaLimit < 1 || quotaLimit > 10000) { showToast('周期内次数需为1-10000的整数', 'error'); return; }

        const passScore = parseInt(modal.querySelector('#te-pass-score')?.value, 10);
        if (isNaN(passScore) || passScore < 1 || passScore > 100) { showToast('及格分需在 1-100 之间', 'error'); return; }

        const maxAttemptsVal = modal.querySelector('#te-max-attempts')?.value;
        if (maxAttemptsVal) {
          const maxAttemptsNum = Number(maxAttemptsVal);
          if (!Number.isInteger(maxAttemptsNum) || maxAttemptsNum < 1 || maxAttemptsNum > 10000) {
            showToast('最大尝试次数需为1-10000的整数', 'error');
            return;
          }
        }

        const payload = {
          title, name, desc,
          difficulty: Number(modal.querySelector('#te-difficulty')?.value) || 1,
          tags,
          theory_show_answer: modal.querySelector('#te-show-answer')?.checked,
          theory_pass_score: passScore,
          ranking_submission_mode: modal.querySelector('#te-ranking-mode')?.value || 'latest',
          theory_max_attempts: modal.querySelector('#te-max-attempts')?.value ? Number(modal.querySelector('#te-max-attempts').value) : null,
          theory_quota_days: quotaDays,
          theory_quota_limit: quotaLimit,
        };

        if (!hasSubmissions) {
          payload.theory_shuffle_questions = modal.querySelector('#te-shuffle-questions')?.checked;
          payload.theory_shuffle_options = modal.querySelector('#te-shuffle-options')?.checked;
          payload.theory_selection_mode = currentMode;
          if (currentMode === 'fixed') {
            payload.questions = selectedQuestions.map(q => ({
              bank_question_id: q.bank_question_id,
              score: q.score,
            }));
          } else {
            payload.theory_selection_rules = rules.map(r => ({
              category_id: r.category_id,
              question_type: r.question_type,
              count: r.count,
              score_per_question: r.score_per_question,
              difficulty_min: r.difficulty_min,
              difficulty_max: r.difficulty_max,
            }));
          }
        }

        isSaving = true;
        saveBtn.disabled = true;
        saveBtn.textContent = '保存中…';
        saveBtn.setAttribute('aria-busy', 'true');
        saveAbort = new AbortController();
        try {
          if (isEdit) {
            await api(`/api/contests/${contestId}/theory-exams/${e._id}`, { method: 'PUT', data: payload, signal: saveAbort.signal });
            showToast('试卷修改成功');
          } else {
            await api(`/api/contests/${contestId}/theory-exams`, { method: 'POST', data: payload, signal: saveAbort.signal });
            showToast('试卷创建成功');
          }
          close();
          if (onSuccess) onSuccess();
          else rerenderApp();
        } catch (err) {
          if (err.name === 'AbortError') return;
          showToast(err.message || '保存失败', 'error', 10000);
        } finally {
          isSaving = false;
          if (saveBtn.isConnected) {
            saveBtn.disabled = false;
            saveBtn.textContent = '保存试卷';
            saveBtn.removeAttribute('aria-busy');
          }
          updateSaveButton();
        }
      }, { signal: sig });
    }

    async function init() {
      const initAbort = new AbortController();
      const initSig = initAbort.signal;
      sig.addEventListener('abort', () => initAbort.abort());
      await loadCategories(initSig);

      if (isEdit && !hasSubmissions) {
        if (currentMode === 'fixed' && Array.isArray(e.theory_questions)) {
          try {
            const ids = e.theory_questions.map(q => q.bank_question_id);
            const batchRes = await api('/api/bank-problems/batch', { method: 'POST', data: { ids }, signal: initSig });
            const bankMap = new Map((batchRes?.data || []).map(p => [String(p._id), p]));
            const missingCount = e.theory_questions.filter(q => !bankMap.has(String(q.bank_question_id))).length;
            if (missingCount > 0) {
              showToast(`检测到 ${missingCount} 道题目已从题库删除，已自动移除`, 'warning', 10000);
            }
            selectedQuestions = e.theory_questions
              .filter(q => bankMap.has(String(q.bank_question_id)))
              .map((q) => {
                const bank = bankMap.get(String(q.bank_question_id));
                return {
                  bank_question_id: String(q.bank_question_id),
                  score: q.score,
                  question_type: bank.question_type || '',
                  title: bank.title || '',
                  difficulty: bank.difficulty || 1,
                  ID: bank.ID || '',
                };
              });
          } catch (err) {
            if (err.name === 'AbortError') return;
            showToast(err.message || '加载已有题目失败，请检查题目是否仍存在', 'error', 10000);
            selectedQuestions = [];
          }
          renderScoreArea();
          updateFixedTotal();
        } else if (currentMode === 'random' && Array.isArray(e.theory_selection_rules)) {
          rules = e.theory_selection_rules.map(r => createRule(r));
          renderRulesList();
          rules.forEach((_, i) => debouncePoolCheck(i));
        }
      } else if (isEdit && hasSubmissions && currentMode === 'fixed' && Array.isArray(e.theory_questions)) {
        try {
          const ids = e.theory_questions.map(q => q.bank_question_id);
          const batchRes = await api('/api/bank-problems/batch', { method: 'POST', data: { ids }, signal: initSig });
          const bankMap = new Map((batchRes?.data || []).map(p => [String(p._id), p]));
          selectedQuestions = e.theory_questions
            .filter(q => bankMap.has(String(q.bank_question_id)))
            .map((q) => {
              const bank = bankMap.get(String(q.bank_question_id));
              return {
                bank_question_id: String(q.bank_question_id),
                score: q.score,
                question_type: bank.question_type || '',
                title: bank.title || '',
                difficulty: bank.difficulty || 1,
                ID: bank.ID || '',
              };
            });
        } catch (err) {
          if (err.name === 'AbortError') return;
          selectedQuestions = [];
        }
        renderScoreArea();
        updateFixedTotal();
      } else if (isEdit && hasSubmissions && currentMode === 'random' && Array.isArray(e.theory_selection_rules)) {
        rules = e.theory_selection_rules.map(r => createRule(r));
        renderRulesList();
      }

      updateSaveButton();

      if (currentMode === 'fixed' && !hasSubmissions) {
        loadBankProblems(1, initSig).catch(() => {});
      }
    }

    return {
      async open() {
        prevFocus = document.activeElement;
        openOverlayModal(modal, 'theory-exam');
        const bodyEl = modal.querySelector('.is-theory-exam-modal-body');
        const saveBtnEl = modal.querySelector('#te-save-btn');
        if (bodyEl) bodyEl.classList.add('is-opacity-05');
        if (bodyEl) bodyEl.setAttribute('aria-busy', 'true');
        if (bodyEl) bodyEl.classList.add('is-pointer-events-none');
        if (saveBtnEl) saveBtnEl.disabled = true;
        if (bodyEl) {
          const loadingEl = document.createElement('p');
          loadingEl.className = 'is-muted is-text-center is-padding-24';
          loadingEl.textContent = '加载中…';
          loadingEl.setAttribute('data-role', 'modal-loading');
          bodyEl.appendChild(loadingEl);
        }
        try {
          await init();
        } catch (err) {
          showToast((err && err.message) || '试卷初始化失败，请检查网络后重试', 'error', 10000);
          if (bodyEl) {
            const errorEl = document.createElement('p');
            errorEl.className = 'is-error-text is-text-center is-padding-24';
            errorEl.setAttribute('role', 'alert');
            errorEl.textContent = '初始化失败: ' + ((err && err.message) || '未知错误');
            errorEl.setAttribute('data-role', 'modal-init-error');
            bodyEl.appendChild(errorEl);
          }
        } finally {
          if (bodyEl) bodyEl.classList.remove('is-opacity-05');
          if (bodyEl) bodyEl.classList.remove('is-pointer-events-none');
          if (bodyEl) bodyEl.removeAttribute('aria-busy');
          const loadingEl = bodyEl?.querySelector('[data-role="modal-loading"]');
          if (loadingEl) loadingEl.remove();
          updateSaveButton();
        }
        const titleInput = modal.querySelector('#te-title');
        if (titleInput && !titleInput.disabled) {
          try { titleInput.focus({ preventScroll: true }); } catch { titleInput.focus(); }
        } else {
          const firstFocusable = modal.querySelector('button:not([disabled]), input:not([disabled]):not([type="hidden"]), a[href], select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"]):not([disabled])');
          if (firstFocusable) {
            try { firstFocusable.focus({ preventScroll: true }); } catch { firstFocusable.focus(); }
          }
        }
      },
      close,
    };
  }

  return { renderTheoryExamModalHTML, bindTheoryExamModal };
}
