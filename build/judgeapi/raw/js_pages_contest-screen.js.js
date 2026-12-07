import foundation from '../foundation.js';
import { rankIdentity, renderRankIdentityCell } from '../core/shared.js';
import {
  buildContestScreenLocationUrl,
  buildProblemRankingRequestPath,
  normalizeProblemRankingSearch,
  problemRankingEmptyMessage,
  problemRankingSubmitterLabel,
  problemRankingSearchForTab
} from './contest-screen-search.js';

export function createContestScreenPages(extraDeps = {}) {
  const deps = { ...foundation, ...extraDeps };
  const {
    app, state, escapeHtml, fmtDate, fmtScore,
    hashPath, api, apiPath, getContest, getGroup, sortProblemsLexicographically,
    ensureAuthedUserPage, noPermissionHtml, shellDefault,
    isContestScreenAdminRole, testcaseTimeLabel, isPassStatus,
    isRankingFrozen, isRankingHidden
  } = deps;

  const REFRESH_INTERVAL_MS = 10000;
  const SERVER_TIME_RECALIBRATE_MS = 300000;
  const HEADER_PX = 160;
  const ROW_HEIGHT_PX = 48;
  const FETCH_TIMEOUT_MS = 3000;
  const SCROLL_LOAD_THRESHOLD_PX = 50;

  function toFiniteNum(val, def = 0) {
    const n = Number(val);
    return Number.isFinite(n) ? n : def;
  }

  function matchSelf(item, selfId) {
    if (selfId == null) return false;
    const user = item.submitter || item.user || null;
    const submitterId = item.submitter_id ?? user?._id ?? item.user_id;
    return submitterId != null && selfId === String(submitterId);
  }

  function calcViewportPageSize(hasProblemSearch = false) {
    const vh = window.innerHeight || 800;
    const rows = Math.floor((vh - HEADER_PX - (hasProblemSearch ? 49 : 0)) / ROW_HEIGHT_PX);
    return Math.max(10, Math.min(100, rows));
  }

  async function fetchServerTimeOffset() {
    let timeoutId = null;
    try {
      const t1 = Date.now();
      const controller = new AbortController();
      timeoutId = setTimeout(() => controller.abort(), FETCH_TIMEOUT_MS);
      const response = await fetch(apiPath('/health'), { signal: controller.signal });
      clearTimeout(timeoutId);
      timeoutId = null;
      const t2 = Date.now();
      const dateHeader = response.headers.get('date');
      if (!dateHeader) return null;
      const serverTime = new Date(dateHeader).getTime();
      if (!Number.isFinite(serverTime)) return null;
      return serverTime - (t1 + t2) / 2;
    } catch (e) { console.warn('[contest-screen] fetchServerTimeOffset failed:', e); return null; }
    finally {
      if (timeoutId) clearTimeout(timeoutId);
    }
  }

  function formatServerTime(offset) {
    const now = Date.now() + offset;
    const d = new Date(now);
    const yyyy = d.getFullYear();
    const mm = String(d.getMonth() + 1).padStart(2, '0');
    const dd = String(d.getDate()).padStart(2, '0');
    const hh = String(d.getHours()).padStart(2, '0');
    const mi = String(d.getMinutes()).padStart(2, '0');
    const ss = String(d.getSeconds()).padStart(2, '0');
    return `${yyyy}/${mm}/${dd} ${hh}:${mi}:${ss}`;
  }

  function normalizeRankRows(rows, rankingMode) {
    return rows
      .map((item) => ({
        ...item,
        score: toFiniteNum(item?.score),
        passCount: toFiniteNum(item?.passCount),
        submissionCount: toFiniteNum(item?.submissionCount),
        attemptCount: toFiniteNum(item?.attemptCount),
      }))
      .sort((a, b) => {
        if (rankingMode === 'num') {
          return b.passCount - a.passCount || b.score - a.score || a.submissionCount - b.submissionCount;
        }
        return b.score - a.score || b.passCount - a.passCount || a.submissionCount - b.submissionCount;
      });
  }

  function renderTotalRankRows(rows, startIndex, isTeamRanking) {
    const selfId = state.user?._id != null ? String(state.user._id) : null;
    return rows
      .map((item, idx) => {
        const ranking = startIndex + idx + 1;
        const user = item.submitter || item.user || null;
        const identity = isTeamRanking
          ? item.team?.team_name || item.team?.name || item.team?.team_id || '-'
          : rankIdentity(user);
        const isSelf = matchSelf(item, selfId);
        return `<tr class="${isSelf ? 'cs-self' : ''}">
          <td>${ranking}${isSelf ? '<span class="cs-self-tag">我</span>' : ''}</td>
          <td>${renderRankIdentityCell(identity, escapeHtml, 'open-problem-rank-identity')}</td>
          <td>${escapeHtml(item.passCount)}</td>
          <td>${escapeHtml(fmtScore(item.score, 2))}</td>
          ${isTeamRanking ? `<td>${escapeHtml(item.attemptCount)}</td><td>${escapeHtml(item.submissionCount)}</td>` : ''}
        </tr>`;
      })
      .join('');
  }

  function renderTotalRankTable(rows, isTeamRanking) {
    if (!rows.length) {
      return `<div class="cs-empty" role="status">暂无排行数据</div>`;
    }

    // [R6-P4] "最新提交者"列已随 web 端一并清理：后端 stats 从未下发 submitter 字段
    // （v1 与当前一致），显示条件 rankRows.some(item => item?.submitter) 恒 false——
    // 该列在两版中都从未真正渲染过（死代码）。若产品需要"每队最近提交人"展示，
    // 需先由 getContestTeamSubmissionStats 下发该字段再恢复列
    return `<div class="cs-table-wrap">
      <table class="cs-table">
        <thead>
          <tr>
            <th>排名</th>
            <th>${isTeamRanking ? '队伍' : '提交人'}</th>
            <th>通过题数</th>
            <th>总分</th>
            ${isTeamRanking ? '<th>尝试题数</th><th>提交次数</th>' : ''}
          </tr>
        </thead>
        <tbody>
          ${renderTotalRankRows(rows, 0, isTeamRanking)}
        </tbody>
      </table>
    </div>`;
  }

  function renderProblemRankRows(rows, startIndex, isTeamRanking, testcases) {
    const selfId = state.user?._id != null ? String(state.user._id) : null;
    const tcList = Array.isArray(testcases) ? testcases : [];
    const tcTypeMap = new Map(tcList.map((tc) => [String(tc._id || tc.id || ''), String(tc.type || 'default')]));
    return rows
      .map((item, idx) => {
        const ranking = item.rank != null ? escapeHtml(item.rank) : escapeHtml(startIndex + idx + 1);
        const user = item.submitter || item.user || null;
        const identity = rankIdentity(user);
        const teamName = item.team?.team_name || item.team?.name || '-';
        const isSelf = matchSelf(item, selfId);
        const resultMap = new Map();
        if (Array.isArray(item.result)) {
          for (const r of item.result) {
            if (r?.testcase_id != null) resultMap.set(String(r.testcase_id), r);
          }
        }
        const caseCells = tcList.map((tc) => {
          const tcId = String(tc._id || tc.id || '');
          if (tc.hidden) return '<td class="cs-case-hidden">*</td>';
          const r = resultMap.get(tcId);
          if (!r || !isPassStatus(r.testcase_status)) return '<td class="cs-case-na">-</td>';
          if (tcTypeMap.get(tcId) === 'functional') return '<td class="cs-case-pass">pass</td>';
          const timeLabel = testcaseTimeLabel(r.time);
          if (timeLabel === '-') return '<td class="cs-case-na">-</td>';
          return `<td class="cs-case-pass">${escapeHtml(timeLabel)}</td>`;
        }).join('');
        return `<tr class="${isSelf ? 'cs-self' : ''}">
          <td>${ranking}${isSelf ? '<span class="cs-self-tag">我</span>' : ''}</td>
          <td>${renderRankIdentityCell(isTeamRanking ? teamName : identity, escapeHtml, 'open-problem-rank-identity')}</td>
          ${isTeamRanking ? `<td>${renderRankIdentityCell(identity, escapeHtml, 'open-problem-rank-identity')}</td>` : ''}
          <td>${escapeHtml(fmtScore(toFiniteNum(item.score, 0), 2))}</td>
          <td>${fmtDate(item.create_time)}</td>
          ${caseCells}
        </tr>`;
      })
      .join('');
  }

  function renderProblemRankTable(rows, isTeamRanking, testcases, searchQuery = '', submissionMode = 'latest') {
    if (!rows.length) {
      return `<div class="cs-empty" role="status">${escapeHtml(problemRankingEmptyMessage(searchQuery))}</div>`;
    }

    const tcList = Array.isArray(testcases) ? testcases : [];
    const hasCases = tcList.length > 0;
    const caseHeaders = tcList.map((tc, i) => `<th class="cs-case-th${tc.hidden ? ' cs-case-th-hidden' : ''}">测试点 ${i + 1}</th>`).join('');
    return `<div class="cs-table-wrap${hasCases ? ' cs-table-wrap-cases' : ''}">
      <table class="cs-table${hasCases ? ' cs-table-cases' : ''}">
        <thead>
          <tr>
            <th>排名</th>
            <th>${isTeamRanking ? '队伍' : '提交人'}</th>
            ${isTeamRanking ? `<th>${problemRankingSubmitterLabel(submissionMode)}</th>` : ''}
            <th>分数</th>
            <th>提交时间</th>
            ${caseHeaders}
          </tr>
        </thead>
        <tbody>
          ${renderProblemRankRows(rows, 0, isTeamRanking, testcases)}
        </tbody>
      </table>
    </div>`;
  }

  async function renderContestScreen(ctx) {
    const contestId = ctx.params.contestId;
    const contestIdEnc = encodeURIComponent(contestId);
    const tabFromQuery = String(ctx.query?.tab || '').trim();

    const authGuard = ensureAuthedUserPage();
    if (authGuard) return authGuard;

    let serverTimeOffset = 0;
    let contest = null;
    let problems = [];
    let loadError = null;

    const [offsetResult, contestResult] = await Promise.allSettled([
      fetchServerTimeOffset(),
      getContest(contestId)
    ]);
    if (offsetResult.status === 'fulfilled' && offsetResult.value !== null) {
      serverTimeOffset = offsetResult.value;
    }
    if (contestResult.status === 'fulfilled') {
      contest = contestResult.value;
    } else {
      loadError = contestResult.reason?.message || '赛事不存在';
    }

    if (!loadError && !contest) {
      loadError = '赛事不存在';
    }

    // [文案口径] 搜索占位符按组类型动态生成：公开组不下发组内昵称，占位符不提
    // "组内昵称"以免虚假功能提示。
    // [性能] 组信息（getGroup 走 groupCache，会话内至多一次请求）与权限校验并行——
    // 组信息仅用于占位符，不应在大屏首屏串行多付一个 RTT
    const apiContestId = contest ? encodeURIComponent(String(contest._id || contest.id || contestId)) : contestIdEnc;
    let contestGroup = null;
    if (!loadError && contest) {
      const groupPromise = contest.group_id
        ? getGroup(String(contest.group_id)).catch(() => null)
        : Promise.resolve(null);
      const permPromise = api(`/api/contests/${apiContestId}/manage-permission`, { query: {} })
        .catch((e) => {
          console.warn('[contest-screen] manage-permission check failed:', e);
          return null;
        });
      const [groupResult, perm] = await Promise.all([groupPromise, permPromise]);
      contestGroup = groupResult;
      const role = perm?.role;
      if (!isContestScreenAdminRole(role)) {
        const message = perm
          ? '仅赛事管理员、小组管理员和全局管理员可访问全屏排行榜'
          : '无法验证权限，请稍后重试';
        return { html: shellDefault(`<main class="page-main">${noPermissionHtml(message)}</main>`, { top: 'contests' }), bind() {} };
      }
    }
    const rankSearchPlaceholder = contestGroup && !contestGroup.is_public
      ? '用户 ID、昵称、组内昵称、GitCode、Huawei 或队伍'
      : '用户 ID、昵称、GitCode、Huawei 或队伍';

    if (!loadError && contest) {
      try {
        problems = await api(`/api/problems/contest/${apiContestId}`);
        if (!Array.isArray(problems)) problems = [];
      } catch (e) { console.warn('[contest-screen] load problems failed:', e); problems = []; }
    }

    const orderedProblems = sortProblemsLexicographically(problems);
    let isTeamRanking = String(contest?.organization_mode || '').trim() === 'huawei_team'
        || String(contest?.organization_mode || '').trim() === 'gitcode_team';
    const rankingMode = contest?.ranking_mode === 'num' ? 'num' : 'score';
    const showTotalRanking = contest?.show_total_ranking !== false;
    const contestTitle = contest ? String(contest.title || contest.name || '开放赛事') : '赛事';

    const problemTabs = orderedProblems.map((p) => String(p._id || p.id || '')).filter(Boolean);
    const validTabs = [...(showTotalRanking ? ['total'] : []), ...problemTabs];
    const defaultTab = showTotalRanking
      ? 'total'
      : (problemTabs[0] || '');
    const activeTab = validTabs.includes(tabFromQuery) ? tabFromQuery : defaultTab;
    const hasActiveProblemTab = problemTabs.includes(activeTab);
    const initialProblemSearchQuery = hasActiveProblemTab
      ? problemRankingSearchForTab(activeTab, ctx.query?.q)
      : '';

    if (!loadError && validTabs.length === 0) {
      loadError = '暂无排行数据';
    }

    function safeTabId(tab) {
      return tab === 'total' ? 'total' : tab.replace(/[^a-zA-Z0-9_-]/g, '');
    }

    let pageSize = calcViewportPageSize(hasActiveProblemTab);

    const storedTheme = (() => { try { return localStorage.getItem('cs-theme'); } catch { return null; } })();
    const isDarkDefault = storedTheme === 'dark';

    const html = `<div class="cs-page${isDarkDefault ? '' : ' light'}">
      <div class="cs-banner">
        <span class="cs-banner-logo">CANNJudge</span>
        <span class="cs-banner-title" title="${escapeHtml(contestTitle)}">${escapeHtml(contestTitle)}</span>
        <span class="cs-banner-time" data-cs-server-time></span>
        <button class="cs-theme-toggle" type="button" data-cs-theme-toggle title="切换主题" aria-label="切换主题" aria-pressed="${isDarkDefault ? 'true' : 'false'}">
          <svg class="cs-theme-icon-moon" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/></svg>
          <svg class="cs-theme-icon-sun" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="5"/><line x1="12" y1="1" x2="12" y2="3"/><line x1="12" y1="21" x2="12" y2="23"/><line x1="4.22" y1="4.22" x2="5.64" y2="5.64"/><line x1="18.36" y1="18.36" x2="19.78" y2="19.78"/><line x1="1" y1="12" x2="3" y2="12"/><line x1="21" y1="12" x2="23" y2="12"/><line x1="4.22" y1="19.78" x2="5.64" y2="18.36"/><line x1="18.36" y1="5.64" x2="19.78" y2="4.22"/></svg>
        </button>
        <button class="cs-banner-close" type="button" data-cs-close title="退出全屏" aria-label="退出全屏">
          <svg width="20" height="20" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><line x1="5" y1="5" x2="15" y2="15"/><line x1="15" y1="5" x2="5" y2="15"/></svg>
        </button>
      </div>
      <nav class="cs-tabs" role="tablist" aria-label="排行榜分类" data-cs-tablist>
        ${showTotalRanking ? `<a id="cs-tab-total" class="cs-tab ${activeTab === 'total' ? 'active' : ''}" data-cs-tab="total" role="tab" aria-selected="${activeTab === 'total' ? 'true' : 'false'}" tabindex="${activeTab === 'total' ? 0 : -1}" aria-controls="cs-tabpanel" href="${hashPath(`/contest/${contestIdEnc}/screen`, { tab: 'total' })}">总排行</a>` : ''}
        ${orderedProblems
          .filter((p) => String(p._id || p.id || ''))
          .map((p) => {
            const pid = String(p._id || p.id || '');
            const ptitle = String(p.title || p.name || pid);
            return `<a id="cs-tab-${safeTabId(pid)}" class="cs-tab ${activeTab === pid ? 'active' : ''}" data-cs-tab="${escapeHtml(pid)}" role="tab" aria-selected="${activeTab === pid ? 'true' : 'false'}" tabindex="${activeTab === pid ? 0 : -1}" aria-controls="cs-tabpanel" href="${hashPath(`/contest/${contestIdEnc}/screen`, { tab: pid })}">${escapeHtml(ptitle)}</a>`;
          })
          .join('')}
      </nav>
      <div class="cs-ranking-search" data-cs-ranking-search${hasActiveProblemTab ? '' : ' hidden'}>
        <form class="cs-ranking-search-form" data-cs-ranking-search-form role="search">
          <label class="cs-ranking-search-label" for="cs-ranking-search-input">搜索单题排行榜</label>
          <input id="cs-ranking-search-input" class="cs-ranking-search-input" data-cs-ranking-search-input type="search" maxlength="100" autocomplete="off" value="${escapeHtml(initialProblemSearchQuery)}" placeholder="${escapeHtml(rankSearchPlaceholder)}" />
          <button class="cs-ranking-search-submit" type="submit">搜索</button>
          <button class="cs-ranking-search-clear" data-cs-ranking-search-clear type="button"${initialProblemSearchQuery ? '' : ' hidden'}>清除</button>
        </form>
      </div>
      <div class="cs-content" id="cs-tabpanel" data-cs-content role="tabpanel" tabindex="0"${validTabs.length > 0 ? ` aria-labelledby="cs-tab-${safeTabId(activeTab)}"` : ''} aria-busy="${loadError ? 'false' : 'true'}">
        ${loadError ? `<div class="cs-error" role="alert">${escapeHtml(loadError)}</div>` : '<div class="cs-loading" role="status">加载中…</div>'}
      </div>
      <div class="cs-refresh-info">
        <span data-cs-last-update>—</span>
        <button class="cs-refresh-btn" type="button" data-cs-refresh>刷新</button>
      </div>
    </div>`;

    return {
      html,
      bind() {
        const contentEl = app.querySelector('[data-cs-content]');
        const timeEl = app.querySelector('[data-cs-server-time]');
        const lastUpdateEl = app.querySelector('[data-cs-last-update]');
        const refreshBtn = app.querySelector('[data-cs-refresh]');
        const closeBtn = app.querySelector('[data-cs-close]');
        const themeToggleBtn = app.querySelector('[data-cs-theme-toggle]');
        const tabEls = app.querySelectorAll('[data-cs-tab]');
        const tablistEl = app.querySelector('[data-cs-tablist]');
        const rankingSearchEl = app.querySelector('[data-cs-ranking-search]');
        const rankingSearchForm = app.querySelector('[data-cs-ranking-search-form]');
        const rankingSearchInput = app.querySelector('[data-cs-ranking-search-input]');
        const rankingSearchClear = app.querySelector('[data-cs-ranking-search-clear]');

        if (!contentEl) return;

        const bindToken = state.routeToken;
        let refreshTimer = null;
        let clockTimer = null;
        let recalibrateTimer = null;
        let currentOffset = serverTimeOffset;
        let isVisible = !document.hidden;
        let loadSeq = 0;
        let cleaned = false;
        let totalAllRows = [];
        let totalDisplayCount = 0;
        let problemLoadedCount = 0;
        let problemNextPage = 1;
        let problemHasMore = false;
        let problemTestcases = [];
        let isLoadingMore = false;
        let isLoading = false;
        let resizeTimer = null;
        let activeTabCache = activeTab;
        let problemSearchQuery = initialProblemSearchQuery;
        const cleanupTimers = new Set();

        function isAlive() {
          if (state.routeToken !== bindToken) {
            if (!cleaned) cleanup();
            return false;
          }
          return true;
        }

        function cleanup() {
          if (cleaned) return;
          cleaned = true;
          if (clockTimer) { clearInterval(clockTimer); clockTimer = null; }
          if (refreshTimer) { clearTimeout(refreshTimer); refreshTimer = null; }
          if (recalibrateTimer) { clearTimeout(recalibrateTimer); recalibrateTimer = null; }
          if (resizeTimer) { clearTimeout(resizeTimer); resizeTimer = null; }
          cleanupTimers.forEach((t) => clearTimeout(t));
          cleanupTimers.clear();
          document.removeEventListener('visibilitychange', onVisibilityChange);
          window.removeEventListener('resize', onResize);
          window.removeEventListener('keydown', onKeydown);
          contentEl.removeEventListener('scroll', onScroll);
          if (tablistEl && onTablistKeydown) tablistEl.removeEventListener('keydown', onTablistKeydown);
          if (themeToggleBtn && onThemeToggle) themeToggleBtn.removeEventListener('click', onThemeToggle);
        }

        function closeScreen() {
          if (history.length > 1) history.back();
          else location.href = hashPath(`/contest/${contestIdEnc}`);
        }

        const onKeydown = (e) => {
          if (!isAlive()) return;
          if (e.key === 'Escape') {
            closeScreen();
          }
        };

        const onVisibilityChange = async () => {
          if (!isAlive()) return;
          isVisible = !document.hidden;
          if (isVisible && !loadError) {
            loadRanking(false);
            try {
              const offset = await fetchServerTimeOffset();
              if (offset !== null && isAlive()) { currentOffset = offset; updateClock(); }
            } catch { /* keep existing offset */ }
            if (isAlive()) scheduleRecalibrate();
          }
        };

        const onScroll = () => {
          if (!isAlive() || isLoadingMore || isLoading) return;
          const { scrollTop, scrollHeight, clientHeight } = contentEl;
          if (scrollHeight <= clientHeight) return;
          if (scrollTop + clientHeight >= scrollHeight - SCROLL_LOAD_THRESHOLD_PX) {
            loadMore();
          }
        };

        const onResize = () => {
          if (!isAlive() || loadError) return;
          if (resizeTimer) clearTimeout(resizeTimer);
          resizeTimer = setTimeout(() => {
            if (!isAlive()) return;
            const newSize = calcViewportPageSize(problemTabs.includes(getActiveTab()));
            if (newSize !== pageSize) {
              pageSize = newSize;
              const currentTab = getActiveTab();
              if (currentTab === 'total' && totalAllRows.length > 0 && !isLoading) {
                const displayCount = Math.min(Math.max(pageSize, totalDisplayCount), totalAllRows.length);
                const slice = totalAllRows.slice(0, displayCount);
                const tableHtml = renderTotalRankTable(slice, isTeamRanking);
                const savedScroll = contentEl.scrollTop;
                contentEl.innerHTML = tableHtml;
                contentEl.scrollTop = savedScroll;
                totalDisplayCount = displayCount;
              } else {
                loadRanking(false);
              }
            }
          }, 300);
        };

        function updateClock() {
          if (!isAlive() || !isVisible) return;
          if (timeEl) {
            timeEl.textContent = formatServerTime(currentOffset);
          }
        }

        function scheduleRefresh() {
          if (refreshTimer) clearTimeout(refreshTimer);
          refreshTimer = setTimeout(() => {
            if (!isAlive()) return;
            if (isVisible) {
              loadRanking(false);
            } else {
              scheduleRefresh();
            }
          }, REFRESH_INTERVAL_MS);
        }

        function scheduleRecalibrate() {
          if (recalibrateTimer) clearTimeout(recalibrateTimer);
          recalibrateTimer = setTimeout(async () => {
            if (!isAlive()) return;
            if (isVisible) {
              const offset = await fetchServerTimeOffset();
              if (isAlive() && offset !== null) currentOffset = offset;
            }
            if (isAlive()) scheduleRecalibrate();
          }, SERVER_TIME_RECALIBRATE_MS);
        }

        function updateLastUpdateTime() {
          if (lastUpdateEl) {
            lastUpdateEl.textContent = '上次更新：' + formatServerTime(currentOffset);
          }
        }

        function replaceScreenLocation(tab, query) {
          history.replaceState(
            null,
            '',
            buildContestScreenLocationUrl(location.href, tab, query)
          );
        }

        function syncProblemSearchUi() {
          const visible = problemTabs.includes(getActiveTab());
          if (rankingSearchEl) rankingSearchEl.hidden = !visible;
          if (rankingSearchInput) rankingSearchInput.value = visible ? problemSearchQuery : '';
          if (rankingSearchClear) rankingSearchClear.hidden = !visible || !problemSearchQuery;
        }

        function resetProblemRankingLoadState() {
          problemHasMore = false;
          problemLoadedCount = 0;
          problemNextPage = 1;
          problemTestcases = [];
          isLoadingMore = false;
          isLoading = false;
          loadSeq++;
        }

        function showRankingLoading(tab) {
          if (!contentEl) return;
          contentEl.setAttribute('aria-labelledby', `cs-tab-${safeTabId(tab)}`);
          contentEl.innerHTML = '<div class="cs-loading" role="status">加载中…</div>';
          contentEl.scrollTop = 0;
          contentEl.setAttribute('aria-busy', 'true');
        }

        function applyProblemSearch(value) {
          const currentTab = getActiveTab();
          if (!problemTabs.includes(currentTab)) return;
          problemSearchQuery = normalizeProblemRankingSearch(value);
          replaceScreenLocation(currentTab, problemSearchQuery);
          syncProblemSearchUi();
          showRankingLoading(currentTab);
          resetProblemRankingLoadState();
          loadRanking();
        }

        async function loadRanking(resetScroll = true, force = false) {
          if (!isAlive()) return;
          isLoadingMore = false;
          if (isLoading) return;

          const currentTab = getActiveTab();

          isLoading = true;
          const thisSeq = ++loadSeq;

          try {
            let tableHtml = '';

            if (currentTab === 'total') {
              // 封榜/关闭排行榜占位（评审清单 1）：后端已屏蔽排名数据，
              // 大屏给出明确解释而非空表（赛末颁奖场景恰是使用高峰）。
              // [评审 A-P3-7] 与后端角色豁免刻意不一致：大屏面向观众显示设备，
              // 即使 contest_screen 管理角色操作也不放行真实排名（后端对该角色
              // 本可提供）——产品确认维持"大屏 = 观众视角"语义
              // tableHtml 由下方共享尾部统一应用
              if (isRankingHidden(contest)) {
                tableHtml = '<div class="cs-empty" role="status">排行榜已关闭</div>';
              } else if (isRankingFrozen(contest)) {
                tableHtml = '<div class="cs-empty" role="status">封榜中，赛事结束后公开</div>';
              } else {
              const stats = await api(`/api/submissions/contest/${apiContestId}/stats`);
              if (!isAlive() || thisSeq !== loadSeq) return;
              const statsRows = Array.isArray(stats) ? stats : [];
              totalAllRows = normalizeRankRows(statsRows, rankingMode);
              isTeamRanking = String(contest?.organization_mode || '').trim() === 'huawei_team'
                || String(contest?.organization_mode || '').trim() === 'gitcode_team'
                || totalAllRows.some((item) => Boolean(item?.team));
              const minDisplay = resetScroll ? pageSize : Math.max(pageSize, totalDisplayCount);
              totalDisplayCount = Math.min(minDisplay, totalAllRows.length);
              const visibleRows = totalAllRows.slice(0, totalDisplayCount);
              tableHtml = renderTotalRankTable(visibleRows, isTeamRanking);
              }
            } else {
              // 封榜/关闭排行榜占位（评审 P1-6）：题目页签与总榜同款遮蔽——
              // 大屏是面向观众的显示设备，封榜期间不应在任一页签泄露排名
              if (isRankingHidden(contest)) {
                tableHtml = '<div class="cs-empty" role="status">排行榜已关闭</div>';
              } else if (isRankingFrozen(contest)) {
                tableHtml = '<div class="cs-empty" role="status">封榜中，赛事结束后公开</div>';
              } else {
              if (!resetScroll && !force && problemLoadedCount > pageSize) {
                return;
              }
              const problemId = currentTab;
              const data = await api(buildProblemRankingRequestPath(
                problemId,
                1,
                pageSize,
                problemSearchQuery
              ));
              if (!isAlive() || thisSeq !== loadSeq) return;
              const list = Array.isArray(data) ? data : (Array.isArray(data?.rows) ? data.rows : []);
              if (Array.isArray(data?.testcases)) problemTestcases = data.testcases;
              if (!isTeamRanking && list.some((item) => Boolean(item?.team))) {
                isTeamRanking = true;
              }
              problemLoadedCount = list.length;
              problemNextPage = 2;
              problemHasMore = data?.total != null
                ? problemLoadedCount < data.total
                : list.length >= pageSize;
              tableHtml = renderProblemRankTable(
                list,
                isTeamRanking,
                problemTestcases,
                problemSearchQuery,
                problems.find((problem) => String(problem?._id || problem?.id || '') === String(problemId))?.ranking_submission_mode
              );
              }
            }

            if (isAlive() && thisSeq === loadSeq && contentEl) {
              const savedScroll = resetScroll ? 0 : contentEl.scrollTop;
              contentEl.innerHTML = tableHtml;
              contentEl.scrollTop = savedScroll;
              contentEl.setAttribute('aria-busy', 'false');
              updateLastUpdateTime();
            }
          } catch (e) {
            if (isAlive() && thisSeq === loadSeq && contentEl) {
              if (resetScroll || force) {
                contentEl.innerHTML = `<div class="cs-error" role="alert">${escapeHtml(e?.message || '加载失败')}</div>`;
                contentEl.setAttribute('aria-busy', 'false');
              } else {
                console.warn('[contest-screen] auto-refresh failed:', e);
              }
            }
          } finally {
            if (thisSeq === loadSeq) isLoading = false;
            if (isAlive()) scheduleRefresh();
          }
        }

        async function loadMore() {
          if (!isAlive() || isLoadingMore) return;
          const currentTab = getActiveTab();

          if (currentTab === 'total') {
            if (totalDisplayCount >= totalAllRows.length) return;
            isLoadingMore = true;
            try {
              const batch = totalAllRows.slice(totalDisplayCount, totalDisplayCount + pageSize);
              const html = renderTotalRankRows(batch, totalDisplayCount, isTeamRanking);
              const tbody = contentEl.querySelector('tbody');
              if (tbody) {
                tbody.insertAdjacentHTML('beforeend', html);
                totalDisplayCount += batch.length;
              }
            } finally {
              isLoadingMore = false;
            }
          } else {
            if (!problemHasMore) return;
            isLoadingMore = true;
            const thisSeq = ++loadSeq;
            const colspan = (isTeamRanking ? 5 : 4) + problemTestcases.length;
            const tbody = contentEl.querySelector('tbody');
            const oldError = tbody?.querySelector('.cs-load-error');
            if (oldError) oldError.remove();
            const loadingRow = document.createElement('tr');
            loadingRow.className = 'cs-loading-more';
            loadingRow.innerHTML = `<td colspan="${colspan}" role="status">加载中…</td>`;
            if (tbody) tbody.appendChild(loadingRow);
            try {
              const data = await api(buildProblemRankingRequestPath(
                currentTab,
                problemNextPage,
                pageSize,
                problemSearchQuery
              ));
              if (loadingRow.parentNode) loadingRow.remove();
              if (!isAlive() || thisSeq !== loadSeq) return;
              const rows = Array.isArray(data) ? data : (Array.isArray(data?.rows) ? data.rows : []);
              if (rows.length) {
                const html = renderProblemRankRows(rows, problemLoadedCount, isTeamRanking, problemTestcases);
                if (tbody) {
                  tbody.insertAdjacentHTML('beforeend', html);
                  problemLoadedCount += rows.length;
                  problemNextPage++;
                  problemHasMore = data?.total != null
                    ? problemLoadedCount < data.total
                    : rows.length >= pageSize;
                }
              } else {
                problemHasMore = false;
              }
            } catch (e) {
              console.warn('[contest-screen] loadMore error:', e);
              if (loadingRow.parentNode) loadingRow.remove();
              if (isAlive() && thisSeq === loadSeq && tbody) {
                const errorRow = document.createElement('tr');
                errorRow.className = 'cs-load-error';
                errorRow.innerHTML = `<td colspan="${colspan}" role="alert">加载失败，请滚动重试</td>`;
                tbody.appendChild(errorRow);
                const errorTimer = setTimeout(() => { cleanupTimers.delete(errorTimer); if (errorRow.parentNode) errorRow.remove(); }, 3000);
                cleanupTimers.add(errorTimer);
              }
            }
            finally {
              if (loadingRow.parentNode) loadingRow.remove();
              if (thisSeq === loadSeq) isLoadingMore = false;
            }
          }
        }

        function getActiveTab() {
          return activeTabCache;
        }

        function switchTab(tab) {
          if (!isAlive()) return;
          if (tab === activeTabCache) return;
          problemSearchQuery = '';
          replaceScreenLocation(tab, problemSearchQuery);
          activeTabCache = tab;
          pageSize = calcViewportPageSize(problemTabs.includes(tab));
          tabEls.forEach((el) => {
            const elTab = el.dataset.csTab;
            const isActive = elTab === tab;
            el.classList.toggle('active', isActive);
            el.setAttribute('aria-selected', isActive ? 'true' : 'false');
            el.setAttribute('tabindex', isActive ? '0' : '-1');
          });
          syncProblemSearchUi();
          showRankingLoading(tab);
          resetProblemRankingLoadState();
          loadRanking();
        }

        // Start clock
        if (!loadError) {
          updateClock();
          clockTimer = setInterval(updateClock, 1000);

          // Start recalibration
          scheduleRecalibrate();
        }

        // Tab click handlers
        tabEls.forEach((el) => {
          el.addEventListener('click', (event) => {
            event.preventDefault();
            const tab = el.dataset.csTab;
            if (tab) switchTab(tab);
          });
        });

        if (rankingSearchForm) {
          rankingSearchForm.addEventListener('submit', (event) => {
            event.preventDefault();
            if (!isAlive()) return;
            applyProblemSearch(rankingSearchInput?.value || '');
          });
        }
        if (rankingSearchClear) {
          rankingSearchClear.addEventListener('click', () => {
            if (!isAlive()) return;
            applyProblemSearch('');
            rankingSearchInput?.focus();
          });
        }

        // Tab keyboard navigation (ARIA roving tabindex)
        const onTablistKeydown = (e) => {
          if (!isAlive()) return;
          const tabArr = Array.from(tabEls);
          if (!tabArr.length) return;
          const currentIdx = tabArr.findIndex((el) => el.getAttribute('aria-selected') === 'true');
          if (currentIdx === -1) return;
          let newIdx = null;
          if (e.key === 'ArrowRight' || e.key === 'ArrowDown') {
            newIdx = (currentIdx + 1) % tabArr.length;
          } else if (e.key === 'ArrowLeft' || e.key === 'ArrowUp') {
            newIdx = (currentIdx - 1 + tabArr.length) % tabArr.length;
          } else if (e.key === 'Home') {
            newIdx = 0;
          } else if (e.key === 'End') {
            newIdx = tabArr.length - 1;
          }
          if (newIdx != null) {
            e.preventDefault();
            tabArr[newIdx].focus();
            const tab = tabArr[newIdx].dataset.csTab;
            if (tab) switchTab(tab);
          }
        };
        if (tablistEl) {
          tablistEl.addEventListener('keydown', onTablistKeydown);
        }

        // Refresh button
        if (refreshBtn) {
          refreshBtn.addEventListener('click', () => {
            if (!isAlive() || isLoading) return;
            if (loadError) {
              location.reload();
              return;
            }
            refreshBtn.disabled = true;
            loadRanking(false, true).finally(() => {
              if (isAlive()) refreshBtn.disabled = false;
            });
          });
        }

        // Close button
        if (closeBtn) {
          closeBtn.addEventListener('click', () => {
            if (!isAlive()) return;
            closeScreen();
          });
        }

        // Theme toggle (default: light, moon icon; dark: sun icon)
        const csPage = app.querySelector('.cs-page');
        const onThemeToggle = () => {
          if (!isAlive() || !csPage) return;
          const isDark = !csPage.classList.contains('light');
          if (isDark) {
            csPage.classList.add('light');
            if (themeToggleBtn) themeToggleBtn.setAttribute('aria-pressed', 'false');
            try { localStorage.setItem('cs-theme', 'light'); } catch { /* ignore */ }
          } else {
            csPage.classList.remove('light');
            if (themeToggleBtn) themeToggleBtn.setAttribute('aria-pressed', 'true');
            try { localStorage.setItem('cs-theme', 'dark'); } catch { /* ignore */ }
          }
        };
        if (themeToggleBtn) {
          themeToggleBtn.addEventListener('click', onThemeToggle);
        }

        // Visibility API
        document.addEventListener('visibilitychange', onVisibilityChange);

        // Scroll to load more
        contentEl.addEventListener('scroll', onScroll);

        // Resize to recalc pageSize
        window.addEventListener('resize', onResize);

        // Escape to close
        window.addEventListener('keydown', onKeydown);

        // Initial load
        if (!loadError) {
          const rawInitialQuery = String(ctx.query?.q ?? '');
          if (rawInitialQuery !== problemSearchQuery) {
            replaceScreenLocation(activeTabCache, problemSearchQuery);
          }
          syncProblemSearchUi();
          loadRanking();
        }
      }
    };
  }

  return { renderContestScreen };
}
