import { buildTheoryDetailsHtml } from '../theory-constants.js';
import { rankIdentity } from '../../core/shared.js';

export function renderSubmissionValidity(valid) {
  return valid === false
    ? '<span class="submission-invalid-label">成绩无效</span>'
    : '';
}

export function createProblemSubmissionPages(deps) {
  const {
    app,
    state,
    buildMsopgenCodeFileTabs,
    preferredToken,
    isPublicGroupRef,
    groupPath,
    contestPath,
    problemPath,
    groupContestScopedPath,
    groupProblemScopedPath,
    hashPath,
    escapeHtml,
    fmtDate,
    shellDefault,
    fmtOutputErrorRatio,
    statusKey,
    isPassStatus,
    backendStatusText,
    openStatusChip,
    copyTextToClipboard,
    escapeAttr,
    testcaseTimeLabel,
    api,
    downloadApiFile,
    extractApiErrorMessage,
    openOverlayModal,
    closeOverlayModal,
    showToast,
    getGroup,
    renderProblemDescriptionMarkdown
  } = deps;

async function renderSubmissionDetail(ctx) {
  const submissionId = String(ctx.params.submissionId || '').trim();
  const query = state.user ? { userId: state.user._id } : {};
  const submission = await api(`/api/submissions/${submissionId}`, { query });
  const resolvedGroup =
    submission.group ||
    submission.contest?.group ||
    (submission.group_id ? await getGroup(submission.group_id).catch(() => null) : null);
  const contestId = String(submission.contest?._id || submission.contest_id || '');
  const problemId = String(submission.problem?._id || submission.problem_id || '');
  const cachedProblemContext = problemId ? state.problemContextCache.get(problemId) || {} : {};
  const problemToken = String(
    preferredToken(submission.problem, '')
    || cachedProblemContext.problemToken
    || problemId
  ).trim();
  const problemRouteRef = submission.problem && typeof submission.problem === 'object'
    ? submission.problem
    : (problemToken || problemId);
  const groupId = String(
    resolvedGroup?._id || submission.group?._id || submission.group_id || submission.contest?.group_id || ''
  );
  const contextGroupId = String(ctx.query.groupId || groupId || '').trim();
  const inGroupSpace = Boolean(contextGroupId) && !isPublicGroupRef(contextGroupId);
  state.submissionContextCache.set(String(submissionId), {
    groupId,
    contestId,
    problemId,
    problemToken,
    submissionId: String(submissionId)
  });
  if (submission.problem?._id || submission.problem_id) {
    state.problemContextCache.set(problemId, {
      groupId,
      contestId,
      problemId,
      problemToken
    });
  }

  let fetchedProblem = null;
  let isTheorySubmission = String(submission.problem?.code_template || '') === 'theory_question';

  if (!isTheorySubmission && problemId && !submission.problem?.code_template) {
    fetchedProblem = await api(`/api/problems/${problemId}`).catch(() => ({}));
    isTheorySubmission = fetchedProblem?.code_template === 'theory_question';
  }

  if (isTheorySubmission) {
    const theoryProblem = submission.problem?.code_template
      ? submission.problem
      : fetchedProblem;
    const showAnswer = theoryProblem.theory_show_answer;
    const theoryScore = submission.theory_score ?? 0;
    const theoryTotalScore = theoryProblem.theory_total_score ?? 100;
    const passScore = theoryProblem.theory_pass_score ?? 60;
    const theoryStatus = submission.status || (theoryScore >= passScore ? 'Pass' : 'Fail');
    const theoryAnswers = Array.isArray(submission.theory_answers) ? submission.theory_answers : [];
    const theoryQuestionOrder = Array.isArray(submission.theory_question_order) ? submission.theory_question_order : [];
    const orderedAnswers = theoryQuestionOrder.length === theoryAnswers.length
      ? theoryQuestionOrder.map(origIdx => theoryAnswers[origIdx] || {})
      : theoryAnswers;

    const problemTitle = String(theoryProblem.title || theoryProblem.name || '理论测试');
    const problemContentPath = problemId ? hashPath(
      inGroupSpace
        ? groupProblemScopedPath(resolvedGroup, submission.contest, problemRouteRef, 'content')
        : problemPath(resolvedGroup, contestId, problemRouteRef, 'content')
    ) : '';
    const problemTitleNode = problemContentPath
      ? `<a class="open-problem-title-link" href="${problemContentPath}">${escapeHtml(problemTitle)}</a>`
      : escapeHtml(problemTitle);

    const groupTitle = String(resolvedGroup?.title || resolvedGroup?.name || '小组');
    const contestTitle = String(submission.contest?.title || submission.contest?.name || '赛事');
    const isOngoing = Boolean(submission.contest?.ongoing);
    const topNav = inGroupSpace ? 'groups' : isOngoing ? 'problems' : 'contests';
    const breadcrumbRoot = isOngoing ? '开放题库' : '赛事';
    const breadcrumbRootPath = inGroupSpace ? groupPath(resolvedGroup) : isOngoing ? '/problems' : '/contests';
    const breadcrumbContestPath = inGroupSpace
      ? groupContestScopedPath(resolvedGroup, submission.contest)
      : contestPath(resolvedGroup, contestId);

    const theoryDetailsHtml = (showAnswer && theoryAnswers.length > 0)
      ? buildTheoryDetailsHtml(orderedAnswers, {
          idPrefix: 'theory-detail-q',
          noCorrectAnswerHint: '本题提交时未开启答案展示',
          noExplanationHint: '本题提交时未开启答案展示',
          gateByHasAnswer: true,
          escapeHtml,
          renderMarkdown: renderProblemDescriptionMarkdown,
        })
      : '';

    const rankingPath = problemId ? hashPath(
      inGroupSpace
        ? groupProblemScopedPath(resolvedGroup, submission.contest, problemRouteRef, 'ranking')
        : problemPath(resolvedGroup, contestId, problemRouteRef, 'ranking')
    ) : '';

    const theoryHtml = shellDefault(
      `<main class="page-main">
        <div class="open-problem-breadcrumb">${
          inGroupSpace
            ? `<a class="breadcrumb-link" href="${hashPath(breadcrumbRootPath)}">${escapeHtml(groupTitle)}</a> / <a class="breadcrumb-link" href="${hashPath(breadcrumbContestPath)}">${escapeHtml(contestTitle)}</a> / <a class="breadcrumb-link" href="${problemContentPath}">${escapeHtml(problemTitle)}</a> / <strong>提交记录</strong>`
            : isOngoing
              ? `<a class="breadcrumb-link" href="${hashPath(breadcrumbRootPath)}">${escapeHtml(breadcrumbRoot)}</a> / <a class="breadcrumb-link" href="${problemContentPath}">${escapeHtml(problemTitle)}</a> / <strong>提交记录</strong>`
              : `<a class="breadcrumb-link" href="${hashPath(breadcrumbRootPath)}">${escapeHtml(breadcrumbRoot)}</a> / <a class="breadcrumb-link" href="${hashPath(breadcrumbContestPath)}">${escapeHtml(contestTitle)}</a> / <a class="breadcrumb-link" href="${problemContentPath}">${escapeHtml(problemTitle)}</a> / <strong>提交记录</strong>`
        }</div>
        <section class="card open-submission-head-card">
          <div class="open-submission-head-top">
            <div class="open-problem-title-row">
              <h2>${problemTitleNode}</h2>
            </div>
          </div>
          <div class="open-submission-meta-line">
            <span>提交 ID：${escapeHtml(submission.ID || submission._id)}</span>
            <span>提交人：${escapeHtml(rankIdentity(submission.user))}</span>
            <span>提交时间：${fmtDate(submission.create_time)}</span>
            <span>提交状态：${openStatusChip(theoryStatus, true)}</span>
          </div>
        </section>
        <section class="card">
          <div class="open-theory-result-summary is-text-center">
            <div class="open-theory-result-score">总分: ${Number(theoryScore) || 0} / ${Number(theoryTotalScore) || 100}</div>
            <div class="open-theory-result-pass">通过线: ${Number(passScore) || 60}</div>
          </div>
          ${theoryDetailsHtml}
          <div class="open-theory-result-actions">
            ${rankingPath ? `<a class="open-theory-action-btn" href="${rankingPath}">查看排名</a>` : ''}
            <a class="open-theory-action-btn" href="${problemContentPath}">返回题目</a>
          </div>
        </section>
      </main>`,
      { top: topNav }
    );

    return {
      html: theoryHtml,
      bind() {
        app.querySelectorAll('.open-theory-result-qnav .open-qnav-dot').forEach(dot => {
          dot.addEventListener('click', () => {
            const idx = dot.getAttribute('data-qnav-index');
            const target = app.querySelector(`#theory-detail-q${idx}`);
            if (target) { target.scrollIntoView({ behavior: 'smooth', block: 'start' }); try { target.focus({ preventScroll: true }); } catch { target.focus(); } }
          });
        });
      }
    };
  }

  const rows = Array.isArray(submission.result) ? submission.result : [];
  const resultSummary = (items, total = items.length) => {
    const visible = items.filter(item => item.testcase_status !== 'Hidden');
    const hidden = items.filter(item => item.testcase_status === 'Hidden').length;
    const passed = visible.filter(item => isPassStatus(item.testcase_status)).length;
    return `通过：${passed} / ${visible.length}（共 ${total} 个测试点${hidden ? `，${hidden} 个隐藏` : ''}）`;
  };
  const renderSubmissionStatusNode = (status, msgKey, msgTitle) => {
    const chip = openStatusChip(status, true);
    if (!msgKey || statusKey(status) === 'pass') return chip;
    return `<button type="button" class="submission-status-trigger" data-action="show-status-msg" data-msg-key="${escapeAttr(
      msgKey
    )}" data-msg-title="${escapeAttr(msgTitle || '评测信息')}">${chip}</button>`;
  };
  const createMsgRegistry = () => {
    const map = new Map();
    let seq = 0;
    const register = (message) => {
      const text = String(message ?? '').trim();
      if (!text) return '';
      seq += 1;
      const key = `status_msg_${seq}`;
      map.set(key, text);
      return key;
    };
    return { register, map };
  };
  const buildResultRowsHtml = (rowList, registerMsg) => {
    const hiddenMsgKey = registerMsg('竞赛场景，该测试点为隐藏状态，结果不予展示。');
    return rowList
    .map((item, index) => {
      if (item.testcase_status === 'Hidden') {
        return `<tr>
        <td>${index + 1}</td>
        <td><button type="button" class="submission-status-trigger" data-action="show-status-msg" data-msg-key="${escapeAttr(
          hiddenMsgKey
        )}" data-msg-title="隐藏测试点">*（隐藏）</button></td>
        <td>*</td>
        <td>*</td>
        <td>*</td>
      </tr>`;
      }
      const testcaseType = String(item.type || item.case_type || '').toLowerCase();
      const isFunctionalCase = testcaseType === 'functional';
      const bestTimeRaw = item.best_time ?? item.bestTime;
      const bestTimeNum = Number(bestTimeRaw);
      const bestTimeLabel = isFunctionalCase
        ? '-'
        : Number.isFinite(bestTimeNum) && bestTimeNum > 0 ? testcaseTimeLabel(bestTimeRaw) : '-';
      const timeLabel = isFunctionalCase && isPassStatus(item.testcase_status)
        ? 'pass'
        : testcaseTimeLabel(item.time);
      const rowMsgKey = registerMsg(item.msg);
      return `<tr>
        <td>${index + 1}</td>
        <td>${renderSubmissionStatusNode(
          item.testcase_status,
          rowMsgKey,
          `测试点 ${index + 1}：${backendStatusText(item.testcase_status)}`
        )}</td>
        <td>${escapeHtml(fmtOutputErrorRatio(item.precision_ratio))}</td>
        <td>${escapeHtml(timeLabel)}</td>
        <td>${escapeHtml(bestTimeLabel)}</td>
      </tr>`;
    })
    .join('') || `<tr><td colspan="5" class="empty">暂无结果明细</td></tr>`;
  };
  const { register: registerStatusMessage, map: statusMessageMap } = createMsgRegistry();
  const firstFailureWithMsg = rows.find(
    (item) => statusKey(item?.testcase_status) !== 'pass' && String(item?.msg ?? '').trim()
  );
  const fallbackWithMsg = rows.find((item) => String(item?.msg ?? '').trim());
  const submissionStatusMsgKey = registerStatusMessage(firstFailureWithMsg?.msg || fallbackWithMsg?.msg || '');
  const normalizeSubmissionProjectFiles = (items) => {
    if (!Array.isArray(items)) return [];
    return items
      .map((item) => {
        const filePath = String(item?.path || item?.key || item?.label || '').trim();
        if (!filePath) return null;
        return {
          key: filePath,
          label: item.label || filePath,
          content: String(item.content ?? '')
        };
      })
      .filter(Boolean);
  };
  const codeViewDeniedMessage = '你没有权限查看该代码，如果确认有权限请重新登录';
  const canViewCode = submission.can_view_code !== false;
  const legacySubmissionCodeMap = {
    tiling_h: submission.tiling_h || '',
    host_cpp: submission.host_cpp || '',
    kernel_cpp: submission.kernel_cpp || '',
    tiling_key_h: submission.tiling_key_h || submission.tiling_key_cpp || ''
  };
  const legacyCodeFiles = buildMsopgenCodeFileTabs(legacySubmissionCodeMap).map((item) => ({
    key: item.key,
    label: item.label,
    content: legacySubmissionCodeMap[item.key] || ''
  }));
  const deniedCodeFiles = [{ key: 'permission.txt', label: '提示', content: codeViewDeniedMessage }];
  const projectCodeFiles = canViewCode ? normalizeSubmissionProjectFiles(submission.files) : [];
  const codeFiles = canViewCode
    ? (projectCodeFiles.length ? projectCodeFiles : legacyCodeFiles)
    : deniedCodeFiles;
  const submissionCodeMap = Object.fromEntries(codeFiles.map((item) => [item.key, item.content || '']));
  const hasVisibleCode = codeFiles.length > 0;
  const availableFile =
    codeFiles.find((item) => String(submissionCodeMap[item.key] || '').trim())?.key ||
    codeFiles[0]?.key;
  const contestTitle = String(submission.contest?.title || submission.contest?.name || '开放题库');
  const problemTitle = String(submission.problem?.title || submission.problem?.name || '提交详情');
  const groupTitle = String(resolvedGroup?.title || resolvedGroup?.name || '小组');
  const topNav = inGroupSpace ? 'groups' : submission.contest?.ongoing ? 'problems' : 'contests';
  const breadcrumbRoot = submission.contest?.ongoing ? '开放题库' : '赛事';
  const breadcrumbRootPath = inGroupSpace ? groupPath(contextGroupId || groupId) : submission.contest?.ongoing ? '/problems' : '/contests';
  const breadcrumbContestPath = inGroupSpace
    ? groupContestScopedPath(contextGroupId || groupId, contestId || submission.contest?._id || submission.contest?.id || '')
    : contestPath(
        resolvedGroup || submission.group || submission.group_id || submission.contest?.group || submission.contest?.group_id || '',
        submission.contest || contestId
      );
  const problemContentPath = inGroupSpace
    ? groupProblemScopedPath(
        contextGroupId || groupId,
        contestId || submission.contest?._id || submission.contest?.id || '',
        problemRouteRef,
        'content'
      )
    : problemPath(
        resolvedGroup || submission.group || submission.group_id || submission.contest?.group || submission.contest?.group_id || '',
        submission.contest || contestId,
        problemRouteRef,
        'content'
      );
  const problemContentHref = problemId ? hashPath(problemContentPath) : '';
  const problemTitleNode = problemContentHref
    ? `<a class="open-problem-title-link" href="${problemContentHref}">${escapeHtml(problemTitle)}</a>`
    : escapeHtml(problemTitle);
  const breadcrumbProblemNode = problemContentHref
    ? `<a class="breadcrumb-link" href="${problemContentHref}">${escapeHtml(problemTitle)}</a>`
    : escapeHtml(problemTitle);

  const html = shellDefault(
    `<main class="page-main">
      <div class="open-problem-breadcrumb">${
        inGroupSpace
          ? `<a class="breadcrumb-link" href="${hashPath(breadcrumbRootPath)}">${escapeHtml(
              groupTitle
            )}</a> / <a class="breadcrumb-link" href="${hashPath(breadcrumbContestPath)}">${escapeHtml(
              contestTitle
            )}</a> / ${breadcrumbProblemNode} / <strong>提交记录</strong>`
          : `<a class="breadcrumb-link" href="${hashPath(breadcrumbRootPath)}">${escapeHtml(
              breadcrumbRoot
            )}</a> / <a class="breadcrumb-link" href="${hashPath(breadcrumbContestPath)}">${escapeHtml(
              contestTitle
            )}</a> / ${breadcrumbProblemNode} / <strong>提交记录</strong>`
      }</div>

      <section class="card open-submission-head-card">
        <div class="open-submission-head-top">
          <div class="open-problem-title-row">
            <h2>${problemTitleNode}</h2>
          </div>
          ${
            hasVisibleCode && canViewCode
              ? `<div class="open-submission-toolbar">
            <button type="button" class="open-editor-toolbar-btn" data-action="download-submission-project">下载工程</button>
          </div>`
              : ''
          }
        </div>
        <div class="open-submission-meta-line">
          <span>提交 ID：${escapeHtml(submission.ID || submission._id)}</span>
          <span>提交人：${escapeHtml(rankIdentity(submission.user))}</span>
          <span>提交时间：${fmtDate(submission.create_time)}</span>
          <span id="submission-status-cell">提交状态：${renderSubmissionStatusNode(
            submission.status,
            submissionStatusMsgKey,
            `提交状态：${backendStatusText(submission.status)}`
          )}${renderSubmissionValidity(submission.valid)}</span>
        </div>
      </section>

      <div class="open-submission-main">
        <section class="card open-submission-code-card">
          <div class="open-submission-code-head">
            <div class="open-submission-file-tabs">
              ${codeFiles
                .map(
                  (item) =>
                    `<button data-action="switch-submission-file" data-file="${escapeAttr(item.key)}" class="${
                      item.key === availableFile ? 'active' : ''
                    }">${escapeHtml(item.label)}</button>`
                )
                .join('')}
            </div>
            <div class="open-submission-head-icons">
              <button class="open-inline-icon-btn" data-action="scroll-submission-top" title="滚动到顶部" aria-label="滚动到顶部">↺</button>
              <button class="open-inline-icon-btn" data-action="copy-submission-code" title="复制代码" aria-label="复制代码">⧉</button>
            </div>
          </div>
          <div class="open-submission-code-wrap">
            <pre class="open-submission-line-numbers" id="submission-lines"></pre>
            <pre class="open-submission-code-block" id="submission-code"></pre>
          </div>
        </section>

        <aside class="card open-submission-result-card">
          <h3>执行结果</h3>
          <table class="open-submission-result-table">
            <thead><tr><th>测试点</th><th>结果</th><th>输出错误占比</th><th>用时</th><th>最优用时</th></tr></thead>
            <tbody id="submission-result-tbody">
              ${buildResultRowsHtml(rows, registerStatusMessage)}
            </tbody>
          </table>
          <div class="open-submission-pass-rate" id="submission-pass-rate" aria-live="polite">${resultSummary(rows, submission.total_testcase_count)}</div>
        </aside>
      </div>
      <div class="modal-mask submission-status-modal is-hidden" id="submission-status-msg-modal" role="dialog" aria-modal="true" aria-labelledby="submission-status-msg-title">
        <div class="submission-status-dialog">
          <div class="submission-status-dialog-head">
            <h4 id="submission-status-msg-title">评测机返回信息</h4>
            <button type="button" class="submission-status-dialog-close" data-action="close-status-msg" aria-label="关闭">×</button>
          </div>
          <pre id="submission-status-msg-content" class="submission-status-dialog-content"></pre>
        </div>
      </div>
    </main>`,
    { top: topNav }
  );

  return {
    html,
    bind() {
      const codeMap = { ...submissionCodeMap };
      const codeNode = app.querySelector('#submission-code');
      const linesNode = app.querySelector('#submission-lines');
      let activeFile = availableFile;

      const syncSubmissionCodeScroll = () => {
        if (!codeNode || !linesNode) return;
        linesNode.scrollTop = codeNode.scrollTop;
      };

      function renderCode() {
        if (!codeNode || !linesNode) return;
        const code = String(codeMap[activeFile] || '');
        const lineCount = Math.max(1, code.split('\n').length);
        linesNode.textContent = Array.from({ length: lineCount }, (_, idx) => String(idx + 1)).join('\n');
        codeNode.textContent = code || '// Empty file';
        codeNode.scrollTop = 0;
        codeNode.scrollLeft = 0;
        syncSubmissionCodeScroll();
        app.querySelectorAll('[data-action="switch-submission-file"]').forEach((btn) => {
          btn.classList.toggle('active', btn.dataset.file === activeFile);
        });
      }

      app.querySelectorAll('[data-action="switch-submission-file"]').forEach((btn) => {
        btn.addEventListener('click', () => {
          activeFile = btn.dataset.file;
          renderCode();
        });
      });

      const copyBtn = app.querySelector('[data-action="copy-submission-code"]');
      if (copyBtn) {
        copyBtn.addEventListener('click', async () => {
          try {
            const copied = await copyTextToClipboard(String(codeMap[activeFile] || ''));
            if (!copied) {
              showToast('复制失败', 'error');
              return;
            }
            showToast('代码已复制');
          } catch {
            showToast('复制失败', 'error');
          }
        });
      }

      const toTopBtn = app.querySelector('[data-action="scroll-submission-top"]');
      if (toTopBtn) {
        toTopBtn.addEventListener('click', () => {
          codeNode.scrollTop = 0;
          codeNode.scrollLeft = 0;
          syncSubmissionCodeScroll();
        });
      }

      if (codeNode) {
        codeNode.addEventListener('scroll', syncSubmissionCodeScroll);
      }
      if (linesNode && codeNode) {
        linesNode.addEventListener(
          'wheel',
          (event) => {
            event.preventDefault();
            codeNode.scrollTop += event.deltaY;
            codeNode.scrollLeft += event.deltaX;
          },
          { passive: false }
        );
      }

      const downloadSubmissionBtn = app.querySelector('[data-action="download-submission-project"]');
      if (downloadSubmissionBtn) {
        downloadSubmissionBtn.addEventListener('click', async () => {
          downloadSubmissionBtn.disabled = true;
          downloadSubmissionBtn.textContent = '打包中…';
          try {
            const result = await downloadApiFile(`/api/submissions/${submissionId}/package`, {
              query: {}
            });
            showToast(`${result.fileName || '工程包'} 已开始下载`);
          } catch (error) {
            showToast(extractApiErrorMessage(error, '下载工程失败'), 'error');
          } finally {
            downloadSubmissionBtn.disabled = false;
            downloadSubmissionBtn.textContent = '下载工程';
          }
        });
      }

      const statusMsgModal = app.querySelector('#submission-status-msg-modal');
      const statusMsgTitleNode = app.querySelector('#submission-status-msg-title');
      const statusMsgContentNode = app.querySelector('#submission-status-msg-content');
      let statusMsgTriggerBtn = null;
      const closeStatusMsgModal = () => {
        closeOverlayModal(statusMsgModal, 'submission-status-msg-modal');
        if (statusMsgTriggerBtn && statusMsgTriggerBtn.isConnected) {
          try { statusMsgTriggerBtn.focus({ preventScroll: true }); } catch { statusMsgTriggerBtn.focus(); }
          statusMsgTriggerBtn = null;
        }
      };

      app.querySelectorAll('[data-action="show-status-msg"]').forEach((btn) => {
        btn.addEventListener('click', () => {
          const msgKey = String(btn.dataset.msgKey || '').trim();
          const msgText = statusMessageMap.get(msgKey) || '';
          if (!msgText) {
            showToast('评测机未返回详细信息');
            return;
          }
          if (statusMsgTitleNode) {
            statusMsgTitleNode.textContent = btn.dataset.msgTitle || '评测机返回信息';
          }
          if (statusMsgContentNode) {
            statusMsgContentNode.textContent = msgText;
          }
          openOverlayModal(statusMsgModal, 'submission-status-msg-modal');
          statusMsgTriggerBtn = btn;
          const closeBtn = statusMsgModal.querySelector('[data-action="close-status-msg"]');
          if (closeBtn) try { closeBtn.focus({ preventScroll: true }); } catch { closeBtn.focus(); }
        });
      });

      app.querySelectorAll('[data-action="close-status-msg"]').forEach((btn) => {
        btn.addEventListener('click', closeStatusMsgModal);
      });
      if (statusMsgModal) {
        statusMsgModal.addEventListener('click', (event) => {
          if (event.target === statusMsgModal) closeStatusMsgModal();
        });
        statusMsgModal.addEventListener('keydown', (e) => {
          if (getComputedStyle(statusMsgModal).display === 'none') return;
          if (e.key === 'Escape') {
            e.preventDefault();
            closeStatusMsgModal();
          } else if (e.key === 'Tab') {
            const focusables = Array.from(statusMsgModal.querySelectorAll(
              'button:not([disabled]), a[href]'
            )).filter(el => el.offsetParent !== null);
            if (focusables.length === 0) return;
            const first = focusables[0];
            const last = focusables[focusables.length - 1];
            if (e.shiftKey) {
              if (document.activeElement === first || !statusMsgModal.contains(document.activeElement)) {
                e.preventDefault();
                try { last.focus({ preventScroll: true }); } catch { last.focus(); }
              }
            } else {
              if (document.activeElement === last || !statusMsgModal.contains(document.activeElement)) {
                e.preventDefault();
                try { first.focus({ preventScroll: true }); } catch { first.focus(); }
              }
            }
          }
        });
      }

      renderCode();

      if (statusKey(submission.status) === 'waiting') {
        const POLL_INTERVAL = 3000;
        let pollTimer = null;
        const statusCell = app.querySelector('#submission-status-cell');
        const tbody = app.querySelector('#submission-result-tbody');
        const passRate = app.querySelector('#submission-pass-rate');
        const stopPolling = () => {
          if (pollTimer) { clearTimeout(pollTimer); pollTimer = null; }
        };
        const doPoll = async () => {
          if (!statusCell || !statusCell.isConnected) { stopPolling(); return; }
          try {
            const fresh = await api(`/api/submissions/${submissionId}`, { query });
            if (!statusCell?.isConnected) { stopPolling(); return; }
            if (!fresh || statusKey(fresh.status) === 'waiting') {
              pollTimer = setTimeout(doPoll, POLL_INTERVAL);
              return;
            }
            const freshRows = Array.isArray(fresh.result) ? fresh.result : [];
            const { register: registerFreshMsg, map: freshMsgMap } = createMsgRegistry();
            const freshFirstFailure = freshRows.find(
              (item) => statusKey(item?.testcase_status) !== 'pass' && String(item?.msg ?? '').trim()
            );
            const freshFallback = freshRows.find((item) => String(item?.msg ?? '').trim());
            const freshMsgKey = registerFreshMsg(freshFirstFailure?.msg || freshFallback?.msg || '');
            statusCell.innerHTML = `提交状态：${renderSubmissionStatusNode(
              fresh.status,
              freshMsgKey,
              `提交状态：${backendStatusText(fresh.status)}`
            )}${renderSubmissionValidity(fresh.valid)}`;
            if (tbody) {
              tbody.innerHTML = buildResultRowsHtml(freshRows, registerFreshMsg);
            }
            if (passRate) {
              passRate.textContent = resultSummary(freshRows, fresh.total_testcase_count);
            }
            [statusCell, tbody].forEach((container) => {
              if (!container) return;
              container.querySelectorAll('[data-action="show-status-msg"]').forEach((btn) => {
                btn.addEventListener('click', () => {
                  const msgKey = String(btn.dataset.msgKey || '').trim();
                  const msgText = freshMsgMap.get(msgKey) || '';
                  if (!msgText) {
                    showToast('评测机未返回详细信息');
                    return;
                  }
                  if (statusMsgTitleNode) {
                    statusMsgTitleNode.textContent = btn.dataset.msgTitle || '评测机返回信息';
                  }
                  if (statusMsgContentNode) {
                    statusMsgContentNode.textContent = msgText;
                  }
                  openOverlayModal(statusMsgModal, 'submission-status-msg-modal');
                  statusMsgTriggerBtn = btn;
                  const closeBtn2 = statusMsgModal.querySelector('[data-action="close-status-msg"]');
                  if (closeBtn2) try { closeBtn2.focus({ preventScroll: true }); } catch { closeBtn2.focus(); }
                });
              });
            });
            stopPolling();
          } catch (err) {
            const errStatus = err?.status ?? err?.response?.status ?? err?.statusCode;
            if (typeof errStatus === 'number' && errStatus >= 400 && errStatus < 500 && errStatus !== 429) {
              showToast(errStatus === 401 ? '登录已过期，请重新登录后刷新页面' : '评测状态获取异常，请刷新页面或返回列表查看');
              stopPolling();
              return;
            }
            pollTimer = setTimeout(doPoll, POLL_INTERVAL);
          }
        };
        pollTimer = setTimeout(doPoll, POLL_INTERVAL);
      }
    }
  };
}

  return {
    renderSubmissionDetail
  };
}
