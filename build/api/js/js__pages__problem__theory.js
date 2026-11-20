import { QUESTION_TYPE_LABELS, trapModalFocus, buildTheoryDetailsHtml } from '../theory-constants.js';

export function createProblemTheoryPages(deps) {
  const {
    state,
    hashPath,
    navTo,
    escapeHtml,
    shellDefault,
    ensureAuthedUserPage,
    openStatusChip,
    renderProblemDescriptionMarkdown,
    api,
    openOverlayModal,
    closeOverlayModal,
    showToast,
    isPublicGroupRef,
    contestPathWithTab
  } = deps;

  let submitAbortController = null;
  let prevCleanup = null;
  let confirmFocusCleanup = null;
  let resultFocusCleanup = null;
  let qnavTimer = null;
  let submitted = false;

  function bindModalFocusTrap(modalEl, onClose) {
    const prevFocus = document.activeElement;
    const handler = (e) => trapModalFocus(modalEl, e, onClose);
    document.addEventListener('keydown', handler);
    const firstFocusable = modalEl.querySelector('button:not([disabled]), a[href], input:not([disabled]):not([type="hidden"]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"]):not([disabled])');
    if (firstFocusable) {
      try { firstFocusable.focus({ preventScroll: true }); } catch { firstFocusable.focus(); }
    }
    return () => {
      document.removeEventListener('keydown', handler);
      if (prevFocus && typeof prevFocus.focus === 'function') {
        try { prevFocus.focus({ preventScroll: true }); } catch { prevFocus.focus(); }
      }
    };
  }

  function theoryDraftKey(userId, problemId, attemptNumber, questionsHash) {
    return `theory_draft_${userId}_${problemId}_${attemptNumber}_${questionsHash || ''}`;
  }

  function loadDraft(userId, problemId, attemptNumber, questionsHash) {
    try {
      const raw = localStorage.getItem(theoryDraftKey(userId, problemId, attemptNumber, questionsHash));
      if (!raw) return null;
      const parsed = JSON.parse(raw);
      if (!Array.isArray(parsed)) return null;
      return parsed;
    } catch {
      localStorage.removeItem(theoryDraftKey(userId, problemId, attemptNumber, questionsHash));
      return null;
    }
  }

  function saveDraft(userId, problemId, attemptNumber, questionsHash, answers) {
    try {
      localStorage.setItem(theoryDraftKey(userId, problemId, attemptNumber, questionsHash), JSON.stringify(answers));
    } catch {
      // localStorage may be full or disabled
    }
  }

  function clearAllDrafts(userId, problemId) {
    try {
      const prefix = `theory_draft_${userId}_${problemId}_`;
      for (let i = localStorage.length - 1; i >= 0; i--) {
        const key = localStorage.key(i);
        if (key && key.startsWith(prefix)) localStorage.removeItem(key);
      }
    } catch {
      // ignore
    }
  }

  function renderQuestionCard(q, index) {
    const typeLabel = QUESTION_TYPE_LABELS[q.question_type] || q.question_type || '题目';

    const isMultiple = q.question_type === 'multiple_choice';
    const isTrueFalse = q.question_type === 'true_false';
    const isFillBlank = q.question_type === 'fill_blank';

    let optionsHtml = '';
    if (isTrueFalse) {
      optionsHtml = `
        <div class="open-theory-options">
          <label class="open-theory-option">
            <input type="radio" name="q${index}" value="true" data-question-index="${index}">
            <span>正确</span>
          </label>
          <label class="open-theory-option">
            <input type="radio" name="q${index}" value="false" data-question-index="${index}">
            <span>错误</span>
          </label>
        </div>`;
    } else if (isFillBlank) {
      const blankCount = (q.content || '').match(/\[_+\]/g)?.length || 1;
      const inputs = Array.from({ length: blankCount }, (_, i) =>
        `<input type="text" class="open-theory-fill-input" data-question-index="${index}" data-blank-index="${i}" placeholder="第${i + 1}空" aria-label="第${index + 1}题第${i + 1}空" maxlength="5000">`
      ).join('');
      optionsHtml = `<div class="open-theory-fill-blanks">${inputs}</div>`;
    } else {
      const options = Array.isArray(q.options) ? q.options : [];
      optionsHtml = `
        <div class="open-theory-options">
          ${options.map((opt, i) => {
            const letter = String.fromCharCode(65 + i);
            const inputType = isMultiple ? 'checkbox' : 'radio';
            return `
            <label class="open-theory-option">
              <input type="${inputType}" name="q${index}" value="${escapeHtml(opt)}" data-question-index="${index}">
              <span class="open-theory-option-letter">${escapeHtml(letter)}</span>
              <span class="open-theory-option-text">${escapeHtml(opt)}</span>
            </label>`;
          }).join('')}
        </div>`;
    }

    const contentHtml = isFillBlank
      ? renderProblemDescriptionMarkdown(
          (q.content || '').replace(/\[_+\]/g, '【___】'),
          '暂无题目内容'
        )
      : renderProblemDescriptionMarkdown(q.content || q.title || '', '暂无题目内容');

    return `
    <div class="open-theory-question-card" id="theory-q${index}" data-question-index="${index}" tabindex="-1">
      <div class="open-theory-question-header">
        <span class="open-theory-question-num">第${index + 1}题</span>
        <span class="open-theory-question-score">${Number(q.score) || 0}分</span>
        <span class="open-theory-question-type">${escapeHtml(typeLabel)}</span>
      </div>
      <div class="open-theory-question-title">${escapeHtml(q.title || '')}</div>
      <div class="open-theory-question-content open-problem-markdown">${contentHtml}</div>
      ${optionsHtml}
    </div>`;
  }

  function collectAnswers(questions, root = document) {
    const answers = [];
    for (let i = 0; i < questions.length; i++) {
      const q = questions[i];
      const isMultiple = q.question_type === 'multiple_choice';
      const isFillBlank = q.question_type === 'fill_blank';

      if (isFillBlank) {
        const inputs = root.querySelectorAll(`input[data-question-index="${i}"][data-blank-index]`);
        const blanks = [];
        inputs.forEach(input => blanks.push(input.value || ''));
        answers.push(blanks);
      } else if (isMultiple) {
        const checked = root.querySelectorAll(`input[name="q${i}"]:checked`);
        const vals = [];
        checked.forEach(c => vals.push(c.value));
        answers.push(vals);
      } else {
        const checked = root.querySelector(`input[name="q${i}"]:checked`);
        answers.push(checked ? [checked.value] : []);
      }
    }
    return answers;
  }

  function setAnswers(questions, answers, root = document) {
    if (!Array.isArray(answers) || answers.length !== questions.length) return;
    for (let i = 0; i < questions.length; i++) {
      const q = questions[i];
      const ans = answers[i];
      if (!Array.isArray(ans)) continue;

      const isFillBlank = q.question_type === 'fill_blank';
      const isMultiple = q.question_type === 'multiple_choice';

      if (isFillBlank) {
        const inputs = root.querySelectorAll(`input[data-question-index="${i}"][data-blank-index]`);
        inputs.forEach(input => { const idx = Number(input.dataset.blankIndex); input.value = ans[idx] != null ? ans[idx] : ''; });
      } else if (isMultiple) {
        const inputs = root.querySelectorAll(`input[name="q${i}"]`);
        inputs.forEach(input => { input.checked = ans.includes(input.value); const option = input.closest('.open-theory-option'); if (option) option.classList.toggle('is-checked', input.checked); });
      } else {
        const val = ans.length > 0 ? ans[0] : null;
        const inputs = root.querySelectorAll(`input[name="q${i}"]`);
        inputs.forEach(input => { input.checked = val !== null && input.value === val; const option = input.closest('.open-theory-option'); if (option) option.classList.toggle('is-checked', input.checked); });
      }
    }
  }

  function updateQnav(questions, root = document) {
    const answers = collectAnswers(questions, root);
    let answeredCount = 0;
    const dots = root.querySelectorAll('.open-qnav-dot');
    dots.forEach((dot, i) => {
      const isAnswered = Array.isArray(answers[i]) && answers[i].length > 0 &&
        (questions[i].question_type !== 'fill_blank' || answers[i].every(x => x.trim()));
      dot.classList.toggle('answered', isAnswered);
      dot.classList.toggle('unanswered', !isAnswered);
      dot.setAttribute('aria-label', `第${i + 1}题, ${isAnswered ? '已答' : '未答'}`);
      if (isAnswered) answeredCount++;
    });
    const statEl = root.querySelector('#theory-answered-stat');
    if (statEl) statEl.textContent = `已答: ${answeredCount}/${questions.length}题`;
  }

  async function renderProblemTheory(ctx) {
    if (prevCleanup) { prevCleanup(); prevCleanup = null; }
    submitted = false;

    const problemId = String(ctx.params.problemId || '').trim();
    const fromHome = String(ctx.query?.from || '').trim() === 'home';
    const ctxGroupId = String(ctx.query?.groupId || '').trim();
    const topNav = fromHome ? 'problems'
      : (ctxGroupId && !isPublicGroupRef(ctxGroupId)) ? 'groups'
      : 'contests';
    if (!problemId) return { html: shellDefault('<p>题目ID无效</p>', { top: topNav }) };

    const authGuard = ensureAuthedUserPage();
    if (authGuard) return authGuard;

    const userId = state.user ? String(state.user._id) : '';

    let problem, theoryData;
    try {
      problem = await api(`/api/problems/${problemId}`, state.user ? { query: { userId: state.user._id } } : {});
      if (!problem || problem.code_template !== 'theory_question') {
        return { html: shellDefault('<p>该题目不是理论题试卷</p>', { top: topNav }) };
      }
    } catch (err) {
      if (err.status === 404) return { html: shellDefault('<p>试卷不存在</p>', { top: topNav }) };
      if (err.status === 403) return { html: shellDefault('<p>您无权限参加此考试</p>', { top: topNav }) };
      return { html: shellDefault('<p>加载试卷失败，请稍后重试</p>', { top: topNav }) };
    }

    try {
      theoryData = await api(`/api/problems/${problemId}/theory-questions`);
    } catch (err) {
      if (err.status === 403) return { html: shellDefault('<p>您无权限参加此考试</p>', { top: topNav }) };
      if (err.status === 429) return { html: shellDefault(`<p>${escapeHtml(err.message || '请求过于频繁，请稍后再试')}</p>`, { top: topNav }) };
      if (err.status === 503) return { html: shellDefault(`<p>${escapeHtml(err.message || '加载试卷失败，请稍后重试')}</p>`, { top: topNav }) };
      return { html: shellDefault('<p>加载试卷失败，请稍后重试或联系管理员</p>', { top: topNav }) };
    }

    const questions = Array.isArray(theoryData.data?.questions) ? theoryData.data.questions : [];
    const attemptNumber = theoryData.data?.attempt_number || 1;
    const questionOrder = theoryData.data?.question_order || [];
    const questionsHash = theoryData.data?.selected_questions_hash || '';

    if (questions.length === 0) {
      return { html: shellDefault(`
        <div class="open-theory-exam-page">
          <div class="open-problem-head-card">
            <h1>${escapeHtml(problem.title || '理论测试')}</h1>
          </div>
          <div class="open-theory-empty-state">
            <p>试卷暂无题目，请联系管理员。</p>
          </div>
        </div>`, { top: topNav }) };
    }

    const draftAnswers = loadDraft(userId, problemId, attemptNumber, questionsHash);

    const titleHtml = escapeHtml(problem.title || '理论测试');
    const descHtml = renderProblemDescriptionMarkdown(problem.desc || '', '暂无描述');
    const tagsHtml = (Array.isArray(problem.tags) ? problem.tags : [])
      .map(t => `<span class="open-problem-tag">${escapeHtml(t)}</span>`).join(' ');
    const diff = Math.max(1, Math.min(5, problem.difficulty || 1));
    const difficultyStars = '★'.repeat(diff) + '☆'.repeat(5 - diff);

    const questionsHtml = questions.map((q, i) =>
      renderQuestionCard(q, i)
    ).join('');

    const qnavDots = questions.map((_, i) =>
      `<button type="button" class="open-qnav-dot unanswered" aria-label="第${i + 1}题, 未答" data-qnav-index="${i}">${i + 1}</button>`
    ).join('');

    const headHtml = `
      <div class="open-problem-head-card">
        <div class="open-problem-head-main">
          <h1>${titleHtml}</h1>
          <div class="open-problem-tag-list">${tagsHtml}</div>
          <div class="open-difficulty" aria-label="难度${diff}星">${difficultyStars}</div>
        </div>
      </div>`;

    const bodyHtml = `
      <div class="open-theory-exam-page" id="theory-exam-page">
        ${headHtml}
        <div class="open-theory-desc open-problem-markdown">${descHtml}</div>
        <div class="open-theory-questions" id="theory-questions-container">
          ${questionsHtml}
        </div>
        <div class="open-theory-bottom-bar" id="theory-bottom-bar">
          <div class="open-theory-qnav" role="group" aria-label="题号导航">
            ${qnavDots}
          </div>
          <div class="open-theory-status-row">
            <span id="theory-answered-stat" aria-live="polite" aria-atomic="true">已答: 0/${questions.length}题</span>
            <button type="button" class="open-theory-submit-btn" id="theory-submit-btn">提交试卷</button>
          </div>
        </div>
        <div class="modal-mask open-theory-confirm-modal is-hidden" id="theory-confirm-modal" role="dialog" aria-modal="true" aria-labelledby="theory-confirm-title" aria-describedby="theory-confirm-msg">
          <div class="open-theory-confirm-content">
            <h3 id="theory-confirm-title">确认提交</h3>
            <p id="theory-confirm-msg"></p>
            <div class="open-theory-confirm-actions">
              <button type="button" id="theory-confirm-cancel">取消</button>
              <button type="button" id="theory-confirm-ok">确认提交</button>
            </div>
          </div>
        </div>
        <div class="modal-mask open-theory-result-modal is-hidden" id="theory-result-modal" role="dialog" aria-modal="true" aria-labelledby="theory-result-title" aria-describedby="theory-result-score">
          <div class="open-theory-result-content" id="theory-result-content"></div>
        </div>
      </div>`;

    const html = shellDefault(bodyHtml, { title: titleHtml, top: topNav });

    return {
      html,
      bind() {
        const container = document.getElementById('theory-exam-page');
        if (!container) return prevCleanup;
        const questionsContainer = document.getElementById('theory-questions-container');

        if (draftAnswers) {
          setAnswers(questions, draftAnswers, container);
          showToast('已恢复未保存的答题内容');
        }
        updateQnav(questions, container);

        container.querySelectorAll('.open-qnav-dot').forEach(dot => {
          dot.addEventListener('click', () => {
            const idx = dot.getAttribute('data-qnav-index');
            const target = document.getElementById(`theory-q${idx}`);
            if (target) { target.scrollIntoView({ behavior: 'smooth', block: 'start' }); try { target.focus({ preventScroll: true }); } catch { target.focus(); } }
          });
        });

        const updateQnavDebounced = () => {
          if (qnavTimer) clearTimeout(qnavTimer);
          qnavTimer = setTimeout(() => updateQnav(questions, container), 150);
        };
        if (questionsContainer) {
          questionsContainer.addEventListener('change', updateQnavDebounced);
          questionsContainer.addEventListener('input', updateQnavDebounced);
          questionsContainer.addEventListener('change', (e) => {
            const input = e.target;
            if (!input || (input.type !== 'radio' && input.type !== 'checkbox')) return;
            const option = input.closest('.open-theory-option');
            if (!option) return;
            if (input.type === 'radio') {
              const group = questionsContainer.querySelectorAll(`input[name="${input.name}"]`);
              group.forEach(r => {
                const opt = r.closest('.open-theory-option');
                if (opt) opt.classList.remove('is-checked');
              });
            }
            option.classList.toggle('is-checked', input.checked);
          });
        }

        let draftTimer = null;
        const saveDraftDebounced = () => {
          if (draftTimer) clearTimeout(draftTimer);
          draftTimer = setTimeout(() => {
            const answers = collectAnswers(questions, container);
            saveDraft(userId, problemId, attemptNumber, questionsHash, answers);
          }, 2000);
        };
        if (questionsContainer) {
          questionsContainer.addEventListener('change', saveDraftDebounced);
          questionsContainer.addEventListener('input', saveDraftDebounced);
        }

        const theoryBeforeUnload = (e) => {
          if (submitted) return;
          const answers = collectAnswers(questions, container);
          const hasAny = answers.some((a, i) => Array.isArray(a) && a.length > 0 &&
            (questions[i].question_type !== 'fill_blank' || a.some(x => x.trim())));
          if (hasAny) {
            saveDraft(userId, problemId, attemptNumber, questionsHash, answers);
            e.preventDefault();
          }
        };
        window.addEventListener('beforeunload', theoryBeforeUnload);

        const theoryStorageHandler = (e) => {
          if (e.key === theoryDraftKey(userId, problemId, attemptNumber, questionsHash) && e.newValue === null) {
            setAnswers(questions, questions.map(() => []), container);
            updateQnav(questions, container);
            showToast('已在其他标签页提交，答题内容已清空', 'warning');
          }
        };
        window.addEventListener('storage', theoryStorageHandler);

        prevCleanup = () => {
          window.removeEventListener('beforeunload', theoryBeforeUnload);
          window.removeEventListener('storage', theoryStorageHandler);
          if (qnavTimer) { clearTimeout(qnavTimer); qnavTimer = null; }
          if (draftTimer) {
            clearTimeout(draftTimer);
            draftTimer = null;
            if (!submitted) {
              const answers = collectAnswers(questions, container);
              saveDraft(userId, problemId, attemptNumber, questionsHash, answers);
            }
          }
          if (submitAbortController) { submitAbortController.abort(); submitAbortController = null; }
          if (confirmFocusCleanup) { confirmFocusCleanup(); confirmFocusCleanup = null; }
          if (resultFocusCleanup) { resultFocusCleanup(); resultFocusCleanup = null; }
        };

        const submitBtn = document.getElementById('theory-submit-btn');
        const confirmModal = document.getElementById('theory-confirm-modal');
        const confirmMsg = document.getElementById('theory-confirm-msg');
        const confirmOk = document.getElementById('theory-confirm-ok');
        const confirmCancel = document.getElementById('theory-confirm-cancel');

        const closeConfirmModal = () => {
          closeOverlayModal(confirmModal, 'theory-confirm');
          if (confirmFocusCleanup) { confirmFocusCleanup(); confirmFocusCleanup = null; }
        };

        if (submitBtn) submitBtn.addEventListener('click', () => {
          const answers = collectAnswers(questions, container);
          const unanswered = answers.filter((a, i) => {
            if (!Array.isArray(a) || a.length === 0) return true;
            if (questions[i].question_type === 'fill_blank') return a.some(x => !x.trim());
            return false;
          }).length;
          if (unanswered > 0) {
            confirmMsg.textContent = `您有 ${unanswered} 题未作答，确认提交？本次为第 ${attemptNumber} 次提交，提交后不可修改。`;
          } else {
            confirmMsg.textContent = `确认提交试卷？本次为第 ${attemptNumber} 次提交，提交后不可修改。`;
          }
          openOverlayModal(confirmModal, 'theory-confirm');
          if (confirmFocusCleanup) { confirmFocusCleanup(); confirmFocusCleanup = null; }
          confirmFocusCleanup = bindModalFocusTrap(confirmModal, closeConfirmModal);
        });

        if (confirmCancel) confirmCancel.addEventListener('click', closeConfirmModal);

        if (confirmModal) {
          confirmModal.addEventListener('click', (e) => {
            if (e.target === confirmModal) closeConfirmModal();
          });
        }

        if (confirmOk) confirmOk.addEventListener('click', async () => {
          closeConfirmModal();
          if (submitBtn) {
            submitBtn.disabled = true;
            submitBtn.textContent = '提交试卷...';
            submitBtn.setAttribute('aria-busy', 'true');
          }

          const answers = collectAnswers(questions, container);
          try {
            if (submitAbortController) submitAbortController.abort();
            submitAbortController = new AbortController();

            const result = await api(`/api/submissions/submit`, {
              method: 'POST',
              data: {
                userId: state.user._id,
                problemId,
                answers,
                attempt_number: attemptNumber,
                question_order: questionOrder,
                selected_questions_hash: questionsHash
              },
              signal: submitAbortController.signal
            });

            clearAllDrafts(userId, problemId);
            submitted = true;
            showResult(result, {
              backHref: fromHome
                ? '/problems'
                : contestPathWithTab(ctxGroupId || problem?.group_id, problem?.contest_id, 'problems')
            });
          } catch (err) {
            if (err.name === 'AbortError') return;
            if (submitted) {
              console.error('[theory] showResult failed after successful submit', err);
              showToast('提交成功，但结果展示失败，请刷新查看', 'error');
              return;
            }
            if (err.status === 409) {
              submitted = true;
              showToast('试卷已更新，正在刷新题目...', 'warning');
              clearAllDrafts(userId, problemId);
              const targetPath = window.location.pathname;
              const targetQuery = Object.fromEntries(new URLSearchParams(window.location.search));
              setTimeout(() => {
                if (window.location.pathname === targetPath) navTo(targetPath, targetQuery);
              }, 1500);
            } else if (err.status === 429) {
              showToast('正在处理上次提交，请稍后重试', 'error');
            } else if (err.status === 400) {
              showToast(err.message || '提交失败，请检查答案', 'error');
            } else {
              showToast(err.message || '提交失败，请稍后重试', 'error');
            }
          } finally {
            if (submitBtn && !submitted) {
              submitBtn.disabled = false;
              submitBtn.textContent = '提交试卷';
              submitBtn.removeAttribute('aria-busy');
            } else if (submitBtn && submitted) {
              submitBtn.disabled = true;
              submitBtn.textContent = '已提交';
              submitBtn.removeAttribute('aria-busy');
            }
          }
        });

        return prevCleanup;
    }
  };
  }

  function showResult(result, opts = {}) {
    const data = result.data || result;
    const score = Number(data.theory_score) || 0;
    const totalScore = Number(data.theory_total_score) || 100;
    const passScore = Number(data.theory_pass_score) || 60;
    const status = data.status || (score >= passScore ? 'Pass' : 'Fail');
    const details = data.details;
    const quota = data.quota || {};

    const statusChip = openStatusChip ? openStatusChip(status) : escapeHtml(status);

    const detailsHtml = buildTheoryDetailsHtml(details, {
      idPrefix: 'theory-result-q',
      escapeHtml,
      renderMarkdown: renderProblemDescriptionMarkdown,
    });

    const canRetry = (quota.total_max == null || (quota.total_used || 0) < quota.total_max) &&
                     (quota.period_max == null || (quota.period_used || 0) < quota.period_max);

    const resultHtml = `
      <div class="open-theory-result-page">
        <div class="open-theory-result-summary">
          <h2 id="theory-result-title" tabindex="-1">提交完成</h2>
          <div class="open-theory-result-score" id="theory-result-score" aria-live="polite">总分: ${score} / ${totalScore} ${statusChip}</div>
          <div class="open-theory-result-pass">通过线: ${passScore}</div>
        </div>
        ${detailsHtml}
        <div class="open-theory-result-actions">
          <button type="button" class="open-theory-action-btn" id="theory-retry-btn"${!canRetry ? ' disabled' : ''}>再试一次</button>
          ${!canRetry ? '<span class="is-hint-text">配额已用完，请等待重置后刷新重试</span>' : ''}
          <button type="button" class="open-theory-action-btn" id="theory-ranking-btn">查看排名</button>
          <button type="button" class="open-theory-action-btn" id="theory-back-btn">返回题目列表</button>
        </div>
      </div>`;

    const modal = document.getElementById('theory-result-modal');
    const content = document.getElementById('theory-result-content');
    if (content) content.innerHTML = resultHtml;
    const closeResultModal = () => {
      closeOverlayModal(modal, 'theory-result');
      if (resultFocusCleanup) { resultFocusCleanup(); resultFocusCleanup = null; }
    };

    const retryBtn = document.getElementById('theory-retry-btn');
    if (retryBtn) retryBtn.addEventListener('click', () => {
      closeResultModal();
      navTo(window.location.pathname, Object.fromEntries(new URLSearchParams(window.location.search)));
    });

    const rankingBtn = document.getElementById('theory-ranking-btn');
    if (rankingBtn) rankingBtn.addEventListener('click', () => {
      closeResultModal();
      const base = location.pathname.replace(/\/submit\/?$/, '');
      navTo(base + '/ranking', Object.fromEntries(new URLSearchParams(window.location.search)));
    });

    const backBtn = document.getElementById('theory-back-btn');
    if (backBtn) backBtn.addEventListener('click', () => {
      closeResultModal();
      navTo(opts.backHref || '/problems');
    });

    const resultRoot = modal || document;
    resultRoot.querySelectorAll('.open-theory-result-qnav .open-qnav-dot').forEach(dot => {
      dot.addEventListener('click', () => {
        const idx = dot.getAttribute('data-qnav-index');
        const target = document.getElementById(`theory-result-q${idx}`);
        if (target) { target.scrollIntoView({ behavior: 'smooth', block: 'start' }); try { target.focus({ preventScroll: true }); } catch { target.focus(); } }
      });
    });

    if (modal) {
      openOverlayModal(modal, 'theory-result');
      const escapeCloseResult = () => {
        closeResultModal();
      };
      resultFocusCleanup = bindModalFocusTrap(modal, escapeCloseResult);
      const titleEl = document.getElementById('theory-result-title');
      if (titleEl) try { titleEl.focus({ preventScroll: true }); } catch { titleEl.focus(); }
    }
  }

  return { renderProblemTheory };
}
