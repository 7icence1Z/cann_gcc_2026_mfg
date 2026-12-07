import foundation from '../foundation.js';
import { rankIdentity } from '../core/shared.js';
import {
  renderSubmissionBanAction,
  renderSubmissionBanModal,
  bindSubmissionBanModal
} from './submission-ban.js';
import { maybeShowContestDeadlineRemind } from '../services/contest-deadline-remind.js';
import { resolveContestAwardListTab } from '../services/contest-award-list.js';
import { createContestSubmissionsTab } from './contest-submissions.js';
import { renderRankIdentityCell } from '../core/shared.js';

// 首页趋势图 ECharts 实例与 resize 监听（跨 render 存活，重复进首页先销毁旧实例）
let activeTrendChart = null;
let activeTrendChartResize = null;

export function createOpenPages(extraDeps = {}) {
  const deps = { ...foundation, ...extraDeps };
  const {
    app,
    state,
    renderProblemListTitle,
    problemTemplateTagLabel,
    normalizeDateInputValue,
    navTo,
    compact,
    problemSortLabel,
    sortProblemsLexicographically,
    preferredProblemToken,
    pathSeg,
    contestGroupId,
    contestPath,
    problemPath,
    problemSubmissionPath,
    hashPath,
    assetPath,
    escapeHtml,
    fmtDate,
    fmtScore,
    shellDefault,
    pagination,
    isWebsiteAdminLocal,
    renderFrontPager,
    showToast,
    mustLogin,
    statusKey,
    openStatusChip,
    cleanOpenDesc,
    api,
    getGroup,
    getContest,
    getContestStats,
    getPublicGroupCached,
    listPublicGroupContests,
    detectContestStatus,
    isRankingFrozen,
    isRankingHidden,
    rankingViewMaskStatus,
    problemStatusMeta,
    contestProblemMetricLabel,
    contestSignupButtonMeta,
    applySignupRefresh,
    renderContestSignupButton,
    isContestScreenAdminRole,
    isGroupManagerLocal,
    isGroupAdminLocal,
    clearContestStatsCache,
    openOverlayModal,
    closeOverlayModal,
    renderProblemDescriptionMarkdown
  } = deps;

  // 提交记录页签共享模块（开放赛事详情用）
  const contestSubmissionsTab = createContestSubmissionsTab({
    app,
    api,
    state,
    escapeHtml,
    fmtDate,
    hashPath,
    navTo,
    showToast,
    compact,
    normalizeDateInputValue,
    preferredProblemToken,
    problemSubmissionPath,
    renderFrontPager,
    openStatusChip,
    openOverlayModal,
    closeOverlayModal,
    clearContestStatsCache
  });

async function renderHome(ctx) {
  const publicGroup = await getPublicGroupCached();
  const isLoggedIn = Boolean(state.user);

  // 首屏数据并行拉取（我的统计 / 赛事 / 今日 / 趋势 / 公告），减少串行往返
  const [myStat, contests, todayStatsRes, trendRes, announcements] = await Promise.all([
    isLoggedIn ? api('/api/stats/me').catch(() => null) : Promise.resolve(null),
    publicGroup ? listPublicGroupContests().catch(() => []) : Promise.resolve([]),
    api('/api/stats/today').catch(() => null),
    api('/api/stats/trend').catch(() => null),
    api('/api/announcements', { query: { limit: 15, meta: 1 } }).catch(() => [])
  ]);
  // 首页「进行中的赛事」：与 /contests?filter=active 同口径（时间上进行中，排除长期题单 ongoing=true），
  // home_display_order 越大越靠前（默认 -1 排后，同值保持接口原序），取前 6
  const ongoing = contests
    .filter((contest) => detectContestStatus(contest) === 'active')
    .sort((a, b) => Number(b?.home_display_order ?? -1) - Number(a?.home_display_order ?? -1))
    .slice(0, 6);
  const upcoming = contests
    .filter((contest) => detectContestStatus(contest) === 'upcoming')
    .sort((a, b) => new Date(a.start_time || 0) - new Date(b.start_time || 0))
    .slice(0, 3);

  const signupCounts = new Map();
  await Promise.all(
    ongoing.map(async (contest) => {
      const contestId = String(contest?._id || contest?.id || '').trim();
      if (!contestId) return;
      // 复用 services/shared.js 的 30s 客户端缓存，避免首页每次渲染都触发赛事聚合
      const summary = await getContestStats(contestId, 'summary', null);
      signupCounts.set(contestId, Number(summary?.participantCount ?? 0) || 0);
    })
  );

  const ICON_CLOCK =
    '<svg width="16" height="16" viewBox="0 0 16 16" fill="none" aria-hidden="true"><circle cx="8" cy="8" r="7" stroke="rgb(164,164,164)" stroke-width="1"/><path d="M8 4.5V8l2.5 1.5" stroke="rgb(164,164,164)" stroke-width="1" stroke-linecap="round" stroke-linejoin="round"/></svg>';
  const ICON_CHECK =
    '<svg width="16" height="16" viewBox="0 0 16 16" fill="none" aria-hidden="true"><path d="M3 8.5l3.5 3.5L13 5" stroke="rgb(109,212,1)" stroke-width="2" fill="none" stroke-linecap="round" stroke-linejoin="round"/></svg>';
  const ICON_ROCKET =
    '<svg width="24" height="24" viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M12 2c3 2.2 5 5.6 5 9l-2.6 2.6h-4.8L7 11c0-3.4 2-6.8 5-9z" fill="rgb(31,32,33)"/><circle cx="12" cy="9" r="2" fill="#fff"/><path d="M8.6 13.6L6.5 18l3.2-1M15.4 13.6l2.1 4.4-3.2-1" stroke="rgb(31,32,33)" stroke-width="1.5" fill="none" stroke-linejoin="round"/><path d="M11 16.4h2L12 20z" fill="rgb(232,83,17)"/></svg>';
  const ICON_CHECKBOX =
    '<svg width="14" height="14" viewBox="0 0 14 14" fill="none" aria-hidden="true"><rect x="0.5" y="0.5" width="13" height="13" rx="3.5" stroke="#fff"/><path d="M4 7.2l2 2 4-4.4" stroke="#fff" stroke-width="1.4" fill="none" stroke-linecap="round" stroke-linejoin="round"/></svg>';
  const ICON_EMPTY_DOC =
    '<svg width="72" height="72" viewBox="0 0 72 72" fill="none" aria-hidden="true"><ellipse cx="36" cy="66" rx="26" ry="3" fill="rgb(235,235,235)"/><path d="M18 8h30l10 10v44a4 4 0 0 1-4 4H18a4 4 0 0 1-4-4V12a4 4 0 0 1 4-4z" fill="rgb(213,214,214)"/><path d="M48 8l10 10h-8a2 2 0 0 1-2-2V8z" fill="rgb(154,154,155)"/><rect x="22" y="26" width="24" height="3" rx="1.5" fill="rgb(154,154,155)"/><rect x="22" y="34" width="28" height="3" rx="1.5" fill="rgb(234,234,234)"/><rect x="22" y="42" width="20" height="3" rx="1.5" fill="rgb(234,234,234)"/><circle cx="26" cy="14" r="2" fill="rgb(213,214,214)"/></svg>';
  const ICON_EMPTY_CLOCK =
    '<svg width="72" height="72" viewBox="0 0 72 72" fill="none" aria-hidden="true"><ellipse cx="36" cy="66" rx="26" ry="3" fill="rgb(235,235,235)"/><circle cx="36" cy="32" r="22" fill="rgb(213,214,214)"/><circle cx="36" cy="32" r="17" fill="rgb(234,234,234)"/><path d="M36 22v10l7 4" stroke="rgb(154,154,155)" stroke-width="3" stroke-linecap="round" stroke-linejoin="round" fill="none"/><path d="M36 6v4M56 32h4M12 32h4M50 18l3-3M19 18l-3-3" stroke="rgb(154,154,155)" stroke-width="2" stroke-linecap="round"/></svg>';
  const ICON_CLOSE =
    '<svg width="24" height="24" viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18" stroke="rgb(0,0,0)" stroke-width="1.4" stroke-linecap="round"/></svg>';

  const fmtMinute = (value) => {
    const text = fmtDate(value);
    return text === '-' ? '-' : text.slice(0, 16);
  };
  const orgBadge = (contest) =>
    String(contest?.organization_mode || 'individual') === 'individual'
      ? '<span class="home-contest-tag individual">个人赛</span>'
      : '<span class="home-contest-tag team">团队赛</span>';
  const contestHref = (contest) =>
    hashPath(contestPath(String(contest?.group_id || publicGroup?._id || publicGroup?.id || ''), contest));

  const heroChecks = [
    '个人做题记录与通过率',
    '积分与排名',
    '赛事参赛与历史成绩',
    '创建/加入学习小组',
    '提交热力图与趋势图'
  ];

  // 今日数据与趋势图（数据已在函数开头并行拉取）
  const fmtStatNum = (value) => {
    const num = Number(value);
    return Number.isFinite(num) ? num.toLocaleString() : '—';
  };
  const todayStats = [
    { label: '今日活跃', value: fmtStatNum(todayStatsRes?.activeUsers), cls: 'active', metric: 'activeUsers' },
    { label: '今日提交', value: fmtStatNum(todayStatsRes?.submissions), cls: 'submit', metric: 'submissions' },
    { label: '今日通过', value: fmtStatNum(todayStatsRes?.accepted), cls: 'pass', metric: 'accepted' }
  ];

  // 趋势图（近 7 天单线，默认提交量，点击今日数据卡片可切换指标；ECharts 渲染，文件缺失/加载失败时显示空态）
  const trendDays = Array.isArray(trendRes?.days) ? trendRes.days.slice(-7) : [];
  const TREND_METRICS = {
    activeUsers: { name: '活跃', color: 'rgb(234,88,11)', area: 'rgba(234,88,11,0.08)' },
    submissions: { name: '提交', color: 'rgb(0,98,220)', area: 'rgba(0,98,220,0.08)' },
    accepted: { name: '通过', color: 'rgb(109,212,1)', area: 'rgba(109,212,1,0.12)' }
  };
  const mountTrendChart = async (container, metric = 'submissions') => {
    const metricMeta = TREND_METRICS[metric] || TREND_METRICS.submissions;
    try {
      // 与 Monaco 同款本地 vendor 引用方式（CSP: script-src 'self'，禁 CDN）
      const echartsUrl = new URL('../../vendor/echarts/home-trend.min.js', import.meta.url);
      await import(echartsUrl.href);
      if (!container.isConnected) return;
      const echarts = globalThis.echarts;
      if (!echarts) throw new Error('echarts 未挂载到全局');
      if (activeTrendChart) {
        activeTrendChart.dispose();
        activeTrendChart = null;
      }
      if (activeTrendChartResize) {
        window.removeEventListener('resize', activeTrendChartResize);
        activeTrendChartResize = null;
      }
      const chart = echarts.init(container);
      activeTrendChart = chart;
      chart.setOption({
        grid: { left: 8, right: 12, top: 12, bottom: 4, containLabel: true },
        tooltip: { trigger: 'axis' },
        xAxis: {
          type: 'category',
          boundaryGap: false,
          data: trendDays.map((day) => String(day?.date || '').slice(5)),
          axisLine: { lineStyle: { color: 'rgb(223,229,239)' } },
          axisTick: { show: false },
          axisLabel: { color: 'rgb(90, 101, 120)', fontSize: 11 }
        },
        yAxis: {
          type: 'value',
          minInterval: 1,
          splitLine: { lineStyle: { color: 'rgb(242,245,250)' } },
          axisLabel: { color: 'rgb(90, 101, 120)', fontSize: 11 }
        },
        series: [{
          type: 'line',
          name: metricMeta.name,
          smooth: true,
          symbol: 'none',
          data: trendDays.map((day) => Number(day?.[metric]) || 0),
          lineStyle: { width: 2, color: metricMeta.color },
          itemStyle: { color: metricMeta.color },
          areaStyle: { color: metricMeta.area }
        }]
      });
      activeTrendChartResize = () => chart.resize();
      window.addEventListener('resize', activeTrendChartResize);
    } catch {
      if (container.isConnected) container.innerHTML = '<div class="home-chart-empty">趋势暂不可用，请稍后重试</div>';
    }
  };

  // 公告（已在函数开头并行拉取；首页仅展示 15 条，增删改在超级后台）

  // create_time → 相对时间文案（刚刚/N分钟前/N小时前/N天前/MM-DD）
  const formatNoticeTime = (value) => {
    const time = new Date(value).getTime();
    if (!Number.isFinite(time)) return '';
    const diff = Date.now() - time;
    if (diff < 60 * 1000) return '刚刚';
    if (diff < 60 * 60 * 1000) return `${Math.max(1, Math.floor(diff / 60000))}分钟前`;
    if (diff < 24 * 60 * 60 * 1000) return `${Math.floor(diff / 3600000)}小时前`;
    if (diff < 7 * 24 * 60 * 60 * 1000) return `${Math.floor(diff / 86400000)}天前`;
    const d = new Date(time);
    const mm = String(d.getMonth() + 1).padStart(2, '0');
    const dd = String(d.getDate()).padStart(2, '0');
    return d.getFullYear() === new Date().getFullYear() ? `${mm}-${dd}` : `${d.getFullYear()}-${mm}-${dd}`;
  };

  const noticeRowHtml = (item) =>
    `<div class="home-notice-row" role="button" tabindex="0" data-id="${escapeHtml(String(item._id || ''))}" data-action="ann-view" title="查看公告内容">
      <span class="home-notice-type ${item.type === '活动' ? 'activity' : 'info'}">[${escapeHtml(item.type)}]</span>
      <span class="home-notice-text">${escapeHtml(item.title)}</span>
      <span class="home-notice-time">${escapeHtml(formatNoticeTime(item.create_time))}</span>
    </div>`;
  const noticeListHtml = (list) =>
    Array.isArray(list) && list.length
      ? list.map((item) => noticeRowHtml(item)).join('')
      : '<div class="home-notice-empty">暂无公告</div>';

  const ICON_ARROW_LINK =
    '<svg width="10" height="10" viewBox="0 0 10 10" fill="none" aria-hidden="true"><path d="M3 1l4 4-4 4" stroke="rgb(25,25,25)" stroke-width="1.4" fill="none" stroke-linecap="round" stroke-linejoin="round"/></svg>';

  const statCards = [
    { icon: '/data/exports/top_card_1.png', label: '已挑战题目', value: String(myStat?.problemCount ?? 0), action: '继续刷题', href: '#/problems' },
    { icon: '/data/exports/top_card_2.png', label: '参加赛事', value: String(myStat?.contestCount ?? 0), action: '查看赛事', href: '#/contests' },
    { icon: '/data/exports/top_card_3.png', label: '加入小组', value: String(myStat?.joinedGroupCount ?? 0), action: '查看小组', href: '#/groups' }
  ];

  const heroHtml = isLoggedIn
    ? `<div class="home-stat-cards">
        ${statCards
          .map(
            (card) => `<a class="home-stat-card" href="${card.href}">
              <span class="home-stat-icon"><img src="${assetPath(card.icon)}" alt="" /></span>
              <span class="home-stat-text">
                <span class="home-stat-label">${card.label}</span>
                <span class="home-stat-row">
                  <span class="home-stat-value">${card.value}</span>
                  <span class="home-stat-link">${card.action}${ICON_ARROW_LINK}</span>
                </span>
              </span>
            </a>`
          )
          .join('')}
      </div>`
    : `<div class="home-unlock-card">
        <div class="home-unlock-main">
          <div class="home-unlock-head">
            ${ICON_ROCKET}
            <span class="home-unlock-title">解锁你的专属数据</span>
          </div>
          <p class="home-unlock-desc">登录后即可追踪刷题进度、查看积分变化、参与赛事排名、加入小组一起成长。</p>
          <ul class="home-unlock-checks">
            ${heroChecks.map((text) => `<li>${ICON_CHECK}<span>${text}</span></li>`).join('')}
          </ul>
        </div>
        <a class="home-unlock-login" href="#/auth/login">${ICON_CHECKBOX}<span>立即登录</span></a>
      </div>`;

  const html = shellDefault(
    `<main class="home-page${isLoggedIn ? ' logged-in' : ''}">
      <div class="home-container">
        <section class="home-hero" aria-label="首页欢迎区">
          <h1 class="home-hero-title">欢迎来到CANNJudge</h1>
          ${heroHtml}
        </section>

        <div class="home-main">
          <div class="home-col-left">
            <section aria-label="进行中的赛事">
              <header class="home-sec-head">
                <h2>进行中的赛事</h2>
                <a class="home-sec-link" href="#/contests?filter=active&size=20"><span>查看更多</span>${ICON_ARROW_LINK}</a>
              </header>
              ${
                ongoing.length
                  ? `<div class="home-ongoing-grid">${ongoing
                      .map((contest) => {
                        const contestId = String(contest?._id || contest?.id || '').trim();
                        const descText = cleanOpenDesc(contest.desc || '');
                        return `<a class="home-ongoing-card" href="${contestHref(contest)}">
                          <div class="home-ongoing-top">
                            ${orgBadge(contest)}
                            <h4>${escapeHtml(contest.title || contest.name || '')}</h4>
                          </div>
                          <p class="home-ongoing-desc">${escapeHtml(descText)}</p>
                          <div class="home-ongoing-meta">
                            <span class="home-ongoing-time">${ICON_CLOCK}<span>${fmtMinute(contest.start_time)} ~ ${fmtMinute(contest.end_time)}</span></span>
                            <span>${signupCounts.get(contestId) || 0}人参赛</span>
                          </div>
                        </a>`;
                      })
                      .join('')}</div>`
                  : `<div class="home-empty">
                      ${ICON_EMPTY_DOC}
                      <p class="home-empty-title">目前暂无进行中的赛事</p>
                      <p class="home-empty-sub">不妨先去开放题库练手，或者看看历史排行榜</p>
                    </div>`
              }
            </section>

            <section aria-label="即将开始">
              <header class="home-sec-head">
                <h2>即将开始</h2>
                <a class="home-sec-link" href="#/contests?filter=upcoming&size=20"><span>查看更多</span>${ICON_ARROW_LINK}</a>
              </header>
              ${
                upcoming.length
                  ? `<div class="home-upcoming-grid">${upcoming
                      .map(
                        (contest) => `<a class="home-upcoming-card" href="${contestHref(contest)}">
                          <h4>${escapeHtml(contest.title || contest.name || '')}</h4>
                          <div class="home-upcoming-meta">
                            ${ICON_CLOCK}<span>${fmtMinute(contest.start_time)} ~ ${fmtMinute(contest.end_time)}</span>
                          </div>
                        </a>`
                      )
                      .join('')}</div>`
                  : `<div class="home-empty">
                      ${ICON_EMPTY_CLOCK}
                      <p class="home-empty-title">目前暂无即将开始的比赛</p>
                      <p class="home-empty-sub">新赛事筹备中，订阅通知第一时间获取</p>
                    </div>`
              }
            </section>
          </div>

          <aside class="home-col-right">
            <section aria-label="今日数据">
              <header class="home-sec-head">
                <h2>今日数据</h2>
              </header>
              <div class="home-today-card">
                <div class="home-today-chips">
                  ${todayStats
                    .map(
                      (item) => `<button type="button" class="home-today-chip ${item.cls}${item.metric === 'submissions' ? ' selected' : ''}" data-metric="${item.metric}">
                        <span class="home-today-chip-label">${item.label}</span>
                        <span class="home-today-chip-value">${item.value}</span>
                      </button>`
                    )
                    .join('')}
                </div>
                <div class="home-chart">
                  <div class="home-chart-canvas-wrap">
                    ${trendDays.length ? '<div class="home-chart-canvas" id="home-trend-chart"></div>' : '<div class="home-chart-empty">暂无趋势数据</div>'}
                  </div>
                </div>
              </div>
            </section>

            <section aria-label="最新公告">
              <header class="home-sec-head">
                <h2>最新公告</h2>
              </header>
              <div class="home-notice-card" id="home-notice-list">
                ${noticeListHtml(announcements)}
              </div>
            </section>
          </aside>
        </div>
      </div>

      <div class="home-modal-mask" id="home-ann-view-modal" hidden>
        <div class="home-ann-view-modal" role="dialog" aria-modal="true" aria-label="公告详情">
          <button class="home-modal-close" type="button" data-action="ann-view-close" aria-label="关闭">${ICON_CLOSE}</button>
          <div class="home-ann-view-head">
            <span class="home-notice-type" data-ann-view-type></span>
            <span class="home-ann-view-title" data-ann-view-title></span>
          </div>
          <div class="home-ann-view-body" data-ann-view-content></div>
        </div>
      </div>

    </main>`,
    { top: 'home' }
  );

  return {
    html,
    bind() {
      // --- 趋势图（ECharts 挂载，DOM 就绪后异步渲染；点击卡片切换 7 天指标） ---
      // 每次重新查询当前节点，避免加载失败替换 outerHTML 后仍持有已脱离文档的旧节点
      const mountTrend = (metric) => {
        const el = app.querySelector('#home-trend-chart');
        if (el) mountTrendChart(el, metric);
      };
      mountTrend();
      const trendChips = app.querySelectorAll('.home-today-chip[data-metric]');
      trendChips.forEach((chip) => {
        chip.addEventListener('click', () => {
          if (chip.classList.contains('selected')) return;
          trendChips.forEach((item) => item.classList.toggle('selected', item === chip));
          mountTrend(chip.dataset.metric);
        });
      });

      // --- 公告管理已迁移至超级后台（#/admin/announcements），首页仅展示 ---
      const annViewModal = app.querySelector('#home-ann-view-modal');
      const annViewTypeEl = annViewModal?.querySelector('[data-ann-view-type]');
      const annViewTitleEl = annViewModal?.querySelector('[data-ann-view-title]');
      const annViewContentEl = annViewModal?.querySelector('[data-ann-view-content]');
      let lastFocusedNotice = null;
      let noticeOverflow = null;
      const closeAnnViewModal = () => {
        if (annViewModal) annViewModal.hidden = true;
        if (noticeOverflow !== null) document.body.style.overflow = noticeOverflow;
        noticeOverflow = null;
        if (lastFocusedNotice && typeof lastFocusedNotice.focus === 'function') {
          try { lastFocusedNotice.focus(); } catch { /* ignore */ }
        }
        lastFocusedNotice = null;
      };
      const noticeListEl = app.querySelector('#home-notice-list');
      noticeListEl?.addEventListener('click', async (event) => {
        const row = event.target.closest('[data-action="ann-view"]');
        if (!row || event.target.closest('button[data-action]')) return;
        if (!annViewModal) return;
        const item = announcements.find((it) => String(it?._id) === (row.dataset.id || ''));
        if (!item) return;
        if (annViewTypeEl) {
          annViewTypeEl.textContent = `[${item.type}]`;
          annViewTypeEl.className = `home-notice-type ${item.type === '活动' ? 'activity' : 'info'}`;
        }
        if (annViewTitleEl) annViewTitleEl.textContent = item.title || '';
        if (annViewContentEl) annViewContentEl.textContent = item.content || '加载中…';
        lastFocusedNotice = document.activeElement;
        noticeOverflow ??= document.body.style.overflow;
        document.body.style.overflow = 'hidden';
        annViewModal.hidden = false;
        annViewModal.querySelector('[data-action="ann-view-close"]')?.focus();
        // 列表用 meta 投影（不含 content），点开时按需取详情
        if (annViewContentEl && !item.content) {
          const detail = await api(`/api/announcements/${encodeURIComponent(String(item._id || ''))}`).catch(() => null);
          annViewContentEl.textContent = (detail && detail.content) || '暂无详细内容';
        }
      });
      noticeListEl?.addEventListener('keydown', (event) => {
        if (event.key !== 'Enter' && event.key !== ' ') return;
        const row = event.target.closest('[data-action="ann-view"]');
        if (!row) return;
        event.preventDefault();
        row.click();
      });
      annViewModal?.addEventListener('click', (event) => {
        // 点遮罩空白或关闭/我知道啦按钮关闭
        if (event.target === annViewModal || event.target.closest('[data-action="ann-view-close"]')) {
          closeAnnViewModal();
        }
      });
      const onAnnViewKeydown = (event) => {
        if (!annViewModal || annViewModal.hidden) return;
        if (event.key === 'Escape') {
          closeAnnViewModal();
          return;
        }
        if (event.key === 'Tab') {
          const focusables = annViewModal.querySelectorAll('button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])');
          if (!focusables.length) return;
          const first = focusables[0];
          const last = focusables[focusables.length - 1];
          if (event.shiftKey && document.activeElement === first) {
            event.preventDefault();
            last.focus();
          } else if (!event.shiftKey && document.activeElement === last) {
            event.preventDefault();
            first.focus();
          }
        }
      };
      document.addEventListener('keydown', onAnnViewKeydown);

      // 离开首页时释放 ECharts 实例、resize 监听与弹窗键盘监听
      return () => {
        closeAnnViewModal();
        document.removeEventListener('keydown', onAnnViewKeydown);
        if (activeTrendChart) { activeTrendChart.dispose(); activeTrendChart = null; }
        if (activeTrendChartResize) {
          window.removeEventListener('resize', activeTrendChartResize);
          activeTrendChartResize = null;
        }
      };
    }
  };
}

async function renderOpenProblems(ctx) {
  const publicGroup = await getPublicGroupCached();
  const publicContests = publicGroup ? await listPublicGroupContests().catch(() => []) : [];
  const source = publicContests.filter((contest) => Boolean(contest?.ongoing));
  const q = String(ctx.query.q || '').trim().toLowerCase();
  const page = Math.max(1, Number(ctx.query.page || 1));
  const size = Math.min(50, Math.max(1, Number(ctx.query.size || 20)));
  const selectedTag = String(ctx.query.tag || '');
  const selectedDifficulty = /^[1-5]$/.test(String(ctx.query.difficulty || '')) ? String(ctx.query.difficulty) : '';
  const problemTags = (problem) => [...new Set([
    problemTemplateTagLabel(problem.code_template),
    ...(Array.isArray(problem.tags) ? problem.tags : [])
  ].map((tag) => String(tag).trim()).filter(Boolean))];
  const problemProgress = (submissions) => {
    if (!Array.isArray(submissions)) return { key: 'unknown', label: '暂不可用' };
    if (!submissions.length) return { key: 'untouched', label: '未作答' };
    const status = String(submissions[0]?.status || '').toLowerCase();
    if (['accepted', 'ac', 'success', 'ok', 'passed', 'pass'].includes(status)) return { key: 'passed', label: '已通过' };
    if (['running', 'waiting', 'pending', 'judging'].includes(status)) return { key: 'running', label: '评测中' };
    if (status === 'unjudged') return { key: 'unknown', label: '未评测完整' };
    if (['judge interrupted', 'preparation interrupted'].includes(status)) return { key: 'unknown', label: '评测中断' };
    return { key: 'attempted', label: status ? '未通过' : '已提交' };
  };
  const progressHtml = (progress) => `<span class="catalog-progress ${progress.key}"><span aria-hidden="true">${progress.key === 'passed' ? '✓' : progress.key === 'attempted' ? '×' : '○'}</span>${progress.label}</span>`;

  const mergedProblemMap = new Map();
  await Promise.all(
    source.map(async (contest) => {
      const contestId = String(contest?._id || contest?.id || '').trim();
      if (!contestId) return;
      const [problems, problemStats] = await Promise.all([
        api(`/api/problems/contest/${contestId}`, {
          query: {}
        }).catch(() => []),
        api(`/api/submissions/contest/${contestId}/stats`, { query: { group: 'problem' } }).catch(() => [])
      ]);
      const statMap = new Map(
        (Array.isArray(problemStats) ? problemStats : []).map((item) => [String(item?.problem_id || ''), item])
      );

      (Array.isArray(problems) ? problems : []).forEach((problem) => {
        const pid = String(problem?._id || problem?.id || '').trim();
        if (!pid) return;
        const st = statMap.get(pid);
        const passUserCount = Number(st?.passUserCount ?? 0) || 0;
        const attemptCount = Number(st?.attemptCount ?? 0) || 0;
        const existing = mergedProblemMap.get(pid);
        if (!existing) {
          mergedProblemMap.set(pid, {
            problem,
            contest,
            passUserCount,
            attemptCount,
            submissionCount: Number(st?.submissionCount ?? 0) || 0,
            createTime: problem?.create_time || contest?.create_time || null
          });
          return;
        }
        existing.passUserCount = Math.max(existing.passUserCount, passUserCount);
        existing.attemptCount = Math.max(existing.attemptCount, attemptCount);
        existing.submissionCount = Math.max(existing.submissionCount, Number(st?.submissionCount ?? 0) || 0);

        const existingContestLabel = String(existing?.contest?.title || existing?.contest?.name || '').trim();
        const nextContestLabel = String(contest?.title || contest?.name || '').trim();
        if (
          nextContestLabel &&
          (!existingContestLabel ||
            nextContestLabel.localeCompare(existingContestLabel, 'zh-Hans-CN', {
              numeric: true,
              sensitivity: 'variant'
            }) < 0)
        ) {
          existing.contest = contest;
        }
      });
    })
  );

  const mergedProblems = [...mergedProblemMap.values()].sort((a, b) => {
    const labelA = problemSortLabel(a.problem);
    const labelB = problemSortLabel(b.problem);
    const byLabel = labelA.localeCompare(labelB, 'zh-Hans-CN', { numeric: true, sensitivity: 'variant' });
    if (byLabel !== 0) return byLabel;
    const keyA = String(a?.problem?._id || a?.problem?.id || '');
    const keyB = String(b?.problem?._id || b?.problem?.id || '');
    return keyA.localeCompare(keyB);
  });

  const tags = [...new Set(mergedProblems.flatMap((item) => problemTags(item.problem)))].sort((a, b) => a.localeCompare(b, 'zh-CN'));
  const query = compact({ q: ctx.query.q || undefined, tag: selectedTag || undefined, difficulty: selectedDifficulty || undefined });
  const filterHref = (patch) => hashPath('/problems', compact({ ...query, size, ...patch }));
  const filtered = mergedProblems.filter((item) => {
    if (selectedTag && !problemTags(item.problem).includes(selectedTag)) return false;
    if (selectedDifficulty && Number(item.problem.difficulty) !== Number(selectedDifficulty)) return false;
    if (!q) return true;
    return [item?.problem?.title, item?.problem?.name, item?.problem?.ID, ...problemTags(item.problem)]
      .join(' ')
      .toLowerCase()
      .includes(q);
  });
  const pager = pagination(filtered, page, size);

  pager.rows.forEach((item) => {
    const problem = item?.problem;
    const contest = item?.contest;
    const pid = String(problem?._id || problem?.id || '').trim();
    if (!pid) return;
    const gid = String(publicGroup?._id || publicGroup?.id || contestGroupId(contest)).trim();
    const cid = String(contest?._id || contest?.id || '').trim();
    state.problemContextCache.set(pid, {
      groupId: gid,
      contestId: cid,
      problemId: pid,
      problemToken: preferredProblemToken(problem, contest || cid)
    });
  });

  const html = shellDefault(
    `<main class="open-catalog-page">
      <div class="open-catalog-inner">
        <header class="open-catalog-heading"><h1>开放题库</h1><p>边学边练，探索算子开发</p></header>
        <section class="catalog-filters" aria-label="题目筛选">
          <nav class="catalog-filter-line" aria-label="标签筛选"><span class="catalog-filter-label">标签</span><div class="catalog-filter-options">
            <a class="${!selectedTag ? 'active' : ''}" href="${escapeHtml(filterHref({ tag: undefined }))}"${!selectedTag ? ' aria-current="true"' : ''}>全部</a>
            ${tags.map((tag) => `<a class="${selectedTag === tag ? 'active' : ''}" href="${escapeHtml(filterHref({ tag }))}"${selectedTag === tag ? ' aria-current="true"' : ''}>${escapeHtml(tag)}</a>`).join('')}
          </div></nav>
          <nav class="catalog-filter-line" aria-label="难度筛选"><span class="catalog-filter-label">难度</span><div class="catalog-filter-options">
            <a class="${!selectedDifficulty ? 'active' : ''}" href="${escapeHtml(filterHref({ difficulty: undefined }))}">全部</a>
            ${[1, 2, 3, 4, 5].map((level) => `<a class="${selectedDifficulty === String(level) ? 'active' : ''}" href="${escapeHtml(filterHref({ difficulty: level }))}"${selectedDifficulty === String(level) ? ' aria-current="true"' : ''}>${level} 级</a>`).join('')}
          </div></nav>
        </section>
          <form id="open-problem-search" class="catalog-search" role="search">
            <span class="group-space-search-icon" aria-hidden="true"></span>
            <input type="search" name="q" aria-label="搜索题目" value="${escapeHtml(ctx.query.q || '')}" placeholder="搜索题目名称、ID 或标签" />
          </form>
        <p class="catalog-result-count">共筛选出 <strong>${filtered.length}</strong> 道题目${state.user ? ' <span>|</span> 本页已通过 <strong data-page-passed>-</strong> 题' : ''}</p>
        <div class="catalog-table-scroll" tabindex="0" role="region" aria-label="题目列表">
          <table class="catalog-problem-table">
            <thead><tr><th>题目ID</th><th>题名</th><th>状态</th><th>标签</th><th>难度</th><th>提交次数</th><th>通过率</th></tr></thead>
            <tbody>
              ${
                pager.rows
                  .map((item, index) => {
                    const problem = item?.problem || {};
                    const contest = item?.contest || {};
                    const gid = String(publicGroup?._id || publicGroup?.id || contestGroupId(contest)).trim();
                    const passRate = item?.attemptCount
                      ? `${((Number(item.passUserCount || 0) / Number(item.attemptCount || 0)) * 100).toFixed(2)}%`
                      : '-';
                    const level = Number(problem.difficulty);
                    const displayId = problem.ID ?? ((pager.current - 1) * pager.size + index + 1);
                    return `<tr>
                      <td>${escapeHtml(displayId)}</td>
                      <td><a class="catalog-problem-link" href="${escapeHtml(hashPath(problemPath(gid, contest, problem, 'content')))}">${escapeHtml(problem.title || problem.name || '-')}</a></td>
                      <td data-problem-progress="${escapeHtml(String(problem._id || problem.id))}" title="最近一次提交状态">${progressHtml({ key: 'unknown', label: state.user ? '加载中' : '未登录' })}</td>
                      <td><div class="catalog-tags">${problemTags(problem).map((tag) => `<a href="${escapeHtml(filterHref({ tag }))}">${escapeHtml(tag)}</a>`).join('')}</div></td>
                      <td><span class="catalog-difficulty level-${Number.isInteger(level) && level >= 1 && level <= 5 ? level : 0}">${Number.isInteger(level) && level >= 1 && level <= 5 ? `${level} 级` : '-'}</span></td>
                      <td>${escapeHtml(item.submissionCount)}</td>
                      <td title="通过人数 / 尝试人数">${passRate}</td>
                    </tr>`;
                  })
                  .join('') || '<tr><td colspan="7" class="empty">暂无题目</td></tr>'
              }
            </tbody>
          </table>
        </div>

        ${renderFrontPager(pager, '/problems', query)}
      </div>
    </main>`,
    { top: 'problems' }
  );

  return {
    html,
    bind() {
      // Fetch this page's progress in one request; no submission history is needed.
      const userId = state.user?._id;
      const progressCells = [...app.querySelectorAll('[data-problem-progress]')];
      const passedCount = app.querySelector('[data-page-passed]');
      if (userId && passedCount) {
        let passed = 0;
        let unavailable = false;
        const loadProgress = async () => {
          if (!progressCells.length) return;
          const ids = progressCells.map(cell => cell.dataset.problemProgress).join(',');
          const result = await api(`/api/submissions/user/${userId}/problem-progress?problemIds=${encodeURIComponent(ids)}`).catch(() => null);
          for (const cell of progressCells) {
            const rows = result?.[cell.dataset.problemProgress] ?? null;
            if (!cell.isConnected || state.user?._id !== userId) return;
            const progress = problemProgress(rows);
            cell.innerHTML = progressHtml(progress);
            if (progress.key === 'passed') passed++;
            if (progress.key === 'unknown') unavailable = true;
          }
        };
        loadProgress().then(() => {
          if (passedCount.isConnected && state.user?._id === userId) passedCount.textContent = unavailable ? '-' : String(passed);
        });
      }
      const form = app.querySelector('#open-problem-search');
      if (form) {
        form.addEventListener('submit', (event) => {
          event.preventDefault();
          const qValue = form.q.value.trim();
          navTo('/problems', { ...query, q: qValue, page: 1, size });
        });
      }

      const field = app.querySelector('#open-problem-search input');
      if (field) {
        field.addEventListener('keydown', (event) => {
          if (event.key === 'Enter') {
            event.preventDefault();
            if (form) form.dispatchEvent(new Event('submit'));
          }
        });
      }
    }
  };
}

async function renderOpenContests(ctx) {
  const publicGroup = await getPublicGroupCached();
  const [all, featuredResponse] = await Promise.all([
    publicGroup ? listPublicGroupContests().catch(() => []) : Promise.resolve([]),
    api('/api/contests/featured').catch(() => null)
  ]);
  const filterRaw = String(ctx.query.filter || 'all');
  const filter = ['all', 'upcoming', 'active', 'ended'].includes(filterRaw) ? filterRaw : 'all';
  const q = String(ctx.query.q || '').trim().toLowerCase();
  const page = Math.max(1, Number(ctx.query.page || 1));
  const size = Math.max(1, Number(ctx.query.size || 20));
  const fmtMinute = (value) => {
    const text = fmtDate(value);
    return text === '-' ? '-' : text.slice(0, 16);
  };

  const source = all
    .map((contest, index) => ({ contest, index }))
    .filter(({ contest }) => detectContestStatus(contest) !== 'ongoing');
  const priority = (contest) => Number.isFinite(Number(contest?.home_display_order)) ? Number(contest.home_display_order) : -1;
  const featured = Array.isArray(featuredResponse) ? featuredResponse : [...source]
    .sort((a, b) => priority(b.contest) - priority(a.contest) || a.index - b.index)
    .slice(0, 3)
    .map(({ contest }) => contest);
  // 排列顺序：进行中 → 即将开始 → 已结束；同状态内按 home_display_order 降序（-1 排后），再保持原序
  const contestStatusRank = ({ contest }) => {
    const status = detectContestStatus(contest);
    return status === 'active' ? 0 : status === 'upcoming' ? 1 : 2;
  };
  const filtered = source
    .filter(({ contest }) => {
      const status = detectContestStatus(contest);
      if (filter !== 'all' && status !== filter) return false;
      if (!q) return true;
      return [contest.title, contest.name, cleanOpenDesc(contest.desc || '')].join(' ').toLowerCase().includes(q);
    })
    .sort((a, b) => contestStatusRank(a) - contestStatusRank(b)
      || (Number(b.contest?.home_display_order ?? -1) - Number(a.contest?.home_display_order ?? -1))
      || a.index - b.index)
    .map(({ contest }) => contest);
  const pager = pagination(filtered, page, size);

  const summaryMap = new Map();
  const groupMap = new Map();
  await Promise.all(
    [...new Map([...featured, ...pager.rows].map((contest) => [String(contest._id), contest])).values()].map(async (contest) => {
      const [summary, group] = await Promise.all([
        getContestStats(String(contest._id), 'summary', { problemCount: contest.problemCount ?? contest.problems?.length ?? 0, participantCount: 0, submissionCount: 0 }),
        contest.group
          ? Promise.resolve(contest.group)
          : publicGroup && String(contest.group_id) === String(publicGroup._id)
          ? Promise.resolve(publicGroup)
          : contest.group_id
            ? getGroup(contest.group_id).catch(() => null)
            : Promise.resolve(null)
      ]);
      summaryMap.set(String(contest._id), summary);
      groupMap.set(String(contest._id), group);
    })
  );

  const statusMeta = (status) => {
    if (status === 'upcoming') return { text: '未开始', cls: 'upcoming' };
    if (status === 'active') return { text: '进行中', cls: 'active' };
    return { text: '已结束', cls: 'ended' };
  };

  const contestHref = (contest) => hashPath(contestPath(
    groupMap.get(String(contest._id)) || String(contest.group_id || publicGroup?._id || ''), contest
  ));
  const metrics = (contest) => {
    const summary = summaryMap.get(String(contest._id)) || {};
    return `<div class="catalog-contest-metrics">
      <span><i class="metric-icon i-problem" aria-hidden="true"></i>${escapeHtml(contestProblemMetricLabel(contest, summary, { canPreviewBeforeStart: isWebsiteAdminLocal() }))}</span>
      <span><i class="metric-icon i-member" aria-hidden="true"></i>${Number(summary.participantCount ?? 0) || 0} 人答题</span>
      <span><i class="metric-icon i-submit" aria-hidden="true"></i>${Number(summary.submissionCount ?? 0) || 0} 次提交</span>
    </div>`;
  };
  const organizationBadge = (contest) => `<span class="catalog-contest-kind ${contest.organization_mode === 'individual' || !contest.organization_mode ? 'individual' : 'team'}">${contest.organization_mode === 'individual' || !contest.organization_mode ? '个人赛' : '团队赛'}</span>`;
  const signupLink = (contest) => {
    const signup = contestSignupButtonMeta(contest, { from: 'contests' });
    if (!signup.visible || detectContestStatus(contest) === 'ended') return '';
    if (['registered', 'signup_closed'].includes(signup.mode)) return `<span class="catalog-signup-state">${escapeHtml(signup.label)}</span>`;
    // Informational signup modes continue through the existing contest detail workflow.
    return `<a class="btn primary" href="${escapeHtml(signup.url || contestHref(contest))}">${signup.mode === 'internal_form' ? escapeHtml(signup.label) : '立即报名'}</a>`;
  };

  const html = shellDefault(
    `<main class="open-catalog-page">
      <div class="open-catalog-inner">
        <header class="open-catalog-heading"><h1>开放赛事</h1><p>参与算子开发竞赛，与开发者同台竞技</p></header>
        ${featured.length ? `<section class="catalog-featured-grid" aria-label="热门赛事">${featured.map((contest, index) => `
          <article class="catalog-featured-card tone-${index + 1}" data-contest-id="${escapeHtml(String(contest._id))}">
            <span class="catalog-featured-label">热门赛事</span>
            <h2><a href="${escapeHtml(contestHref(contest))}">${escapeHtml(contest.title || contest.name)}</a></h2>
            <p class="catalog-contest-desc">${escapeHtml(cleanOpenDesc(contest.desc || ''))}</p>
            <p class="catalog-contest-time">${fmtMinute(contest.start_time)} ~ ${fmtMinute(contest.end_time)}</p>
            ${metrics(contest)}
            <div class="catalog-featured-actions">${signupLink(contest)}<a class="btn" href="${escapeHtml(contestHref(contest))}">查看详情</a></div>
            <span class="catalog-featured-symbol" aria-hidden="true">${['{}', '@', '&amp;'][index]}</span>
          </article>`).join('')}</section>` : ''}
        <section class="catalog-contest-list" aria-label="全部赛事">
          <div class="catalog-list-toolbar">
            <h2>全部赛事</h2>
            <div class="gs-scope-seg catalog-status-switch" role="group" aria-label="赛事状态">
              ${[['all', '全部'], ['active', '进行中'], ['upcoming', '未开始'], ['ended', '已结束']].map(([key, label]) => `<button type="button" data-contest-filter="${key}" class="${filter === key ? 'active' : ''}" aria-pressed="${filter === key}">${label}</button>`).join('')}
            </div>
          </div>
          <form id="contest-search" class="catalog-search" role="search">
            <span class="group-space-search-icon" aria-hidden="true"></span>
            <input type="search" name="q" aria-label="搜索赛事" placeholder="搜索赛事名称或简介" value="${escapeHtml(ctx.query.q || '')}" />
          </form>
          <p class="catalog-result-count">共筛选出 <strong>${filtered.length}</strong> 场赛事</p>
          <div class="catalog-contest-grid">
            ${pager.rows
              .map((contest) => {
                const status = detectContestStatus(contest);
                const meta = statusMeta(status);
                const descText = cleanOpenDesc(contest.desc || '');
                return `<article class="catalog-contest-card">
                  <div class="catalog-contest-title">
                    ${organizationBadge(contest)}
                    <h3><a href="${escapeHtml(contestHref(contest))}">${escapeHtml(contest.title || contest.name)}</a></h3>
                    <span class="contest-status ${meta.cls}">${meta.text}</span>
                  </div>
                  <p class="catalog-contest-desc">${escapeHtml(descText)}</p>
                  <div class="catalog-contest-bottom">
                    <p class="catalog-contest-time">${fmtMinute(contest.start_time)} ~ ${fmtMinute(contest.end_time)}</p>
                    ${metrics(contest)}
                  </div>
                </article>`;
              })
              .join('') || '<div class="empty">暂无符合条件的赛事</div>'}
          </div>

          ${renderFrontPager(pager, '/contests', { q: ctx.query.q || '', filter })}
        </section>
      </div>
    </main>`,
    { top: 'contests' }
  );

  return {
    html,
    bind() {
      app.querySelectorAll('[data-contest-filter]').forEach((button) => {
        button.addEventListener('click', () => navTo('/contests', {
          filter: button.dataset.contestFilter, q: ctx.query.q || '', page: 1, size
        }));
      });
      const form = app.querySelector('#contest-search');
      if (!form) return;
      form.addEventListener('submit', (event) => {
        event.preventDefault();
        navTo('/contests', {
          q: form.q.value.trim(),
          filter,
          page: 1,
          size
        });
      });

      form.q.addEventListener('keydown', (event) => {
        if (event.key === 'Enter') {
          event.preventDefault();
          form.dispatchEvent(new Event('submit'));
        }
      });
    }
  };
}

async function renderContestDetail(ctx) {
  const contestId = ctx.params.contestId;
  const tabRaw = ctx.query.tab || 'problems';

  const [contest, summary] = await Promise.all([
    getContest(contestId),
    api(`/api/submissions/contest/${contestId}/stats`, { query: { group: 'summary' } }).catch(() => ({}))
  ]);
  // 开放赛事的"我的/本队今日提交"配额（题库/私有组不请求、不渲染）
  // 用解析后的 ObjectId（路由 contestId 可能是 name token，my-submission-quota 只收 ObjectId）
  const contestObjectId = String(contest?._id || contest?.id || contestId || '');
  const myQuota = state.user && contest?.is_open_contest && contestObjectId
    ? await api(`/api/contests/${contestObjectId}/my-submission-quota`).catch(() => null)
    : null;
  // 截止提醒：进入赛事详情时按需弹窗（当天不再提醒走 localStorage）
  maybeShowContestDeadlineRemind(contest);
  const showTotalRanking = contest?.show_total_ranking !== false;
  const awardList = await resolveContestAwardListTab(contest, tabRaw, api);
  let tab = (tabRaw === 'rank' && !showTotalRanking)
    || (tabRaw === 'scoring-rules' && contest?.scoring_rules_enabled !== true)
    || (tabRaw === 'award-list' && !awardList.visible)
    ? 'problems'
    : (['problems', 'rank', 'submissions', 'scoring-rules', 'award-list'].includes(tabRaw) ? tabRaw : 'problems');
  const contestGroup =
    contest.group ||
    (contest.group_id ? await getGroup(contest.group_id).catch(() => null) : null);
  const contestGroupRef = contestGroup || contest.group_id || '';
  const contestKey = String(contest?._id || contest?.id || contestId || '').trim();
  const contestBasePath = contestPath(contestGroupRef, contest);
  const contestRoutePath = contestBasePath.startsWith('/public/')
    ? contestBasePath
    : `/contest/${pathSeg(contestKey || contestId)}`;
  const managePermission = state.user && contestKey
    ? await api(`/api/contests/${contestKey}/manage-permission`, {
        query: {}
      }).catch(() => null)
    : null;
  const canManageContest = Boolean(managePermission?.can_manage) && !contest.ongoing;
  // [产品决策·A1] 管理角色含助教：isGroupManagerLocal（组长+助教）替代 isGroupAdminLocal
  const canModerateSubmissions = isGroupManagerLocal(contestGroup) || isWebsiteAdminLocal() || Boolean(managePermission?.can_manage);
  // [评审 F-P2-1] 封禁是写操作（后端 banSubmission 不含助教）——拆分标志：
  // 助教可见列表（canModerate）但不可封禁（canBan 仅组长/超管/contest_admin）
  const canBanSubmissions = isGroupAdminLocal(contestGroup) || isWebsiteAdminLocal() || Boolean(managePermission?.can_manage);
  // [产品语义] 提交记录页签仅管理角色可见：普通用户在题目页可查自己的提交，
  // 无需浏览他人提交列表；非管理员直达 ?tab=submissions 回落到题目列表
  if (tab === 'submissions' && !canModerateSubmissions) {
    tab = 'problems';
  }
  // "关闭赛题排行榜"（永久封榜）：持续生效不受窗口约束，普通用户不展示赛事排名页签（管理员照常可见）
  const contestRankMask = rankingViewMaskStatus(contest, {
    canModerate: canManageContest,
    isGroupManager: isGroupManagerLocal(contestGroup),
    isWebsiteAdmin: isWebsiteAdminLocal()
  });
  const contestRankHidden = contestRankMask.hidden;
  const contestAdminHref = hashPath(`/contest-admin/${pathSeg(contestKey || contestId)}`);

  if (contest.ongoing) {
    const q = String(ctx.query.q || '').trim().toLowerCase();
    const page = Math.max(1, Number(ctx.query.page || 1));
    const size = Math.max(1, Number(ctx.query.size || 20));
    const [problems, problemStats] = await Promise.all([
      api(`/api/problems/contest/${contestId}`, {
        query: {}
      }).catch(() => []),
      api(`/api/submissions/contest/${contestId}/stats`, { query: { group: 'problem' } }).catch(() => [])
    ]);
    const contestGroupId = String(contest.group_id || contestGroup?._id || contestGroup?.id || '').trim();
    const statMap = new Map(problemStats.map((item) => [String(item.problem_id), item]));

    const orderedProblems = sortProblemsLexicographically(problems);
    const filtered = orderedProblems.filter((problem) => {
      if (q && ![problem?.title, problem?.name, problem?.ID].join(' ').toLowerCase().includes(q)) {
        return false;
      }
      return true;
    });
    const pager = pagination(filtered, page, size);

    pager.rows.forEach((problem) => {
      const pid = String(problem?._id || '');
      if (!pid) return;
      const problemToken = preferredProblemToken(problem, contestKey || String(contestId));
      state.problemContextCache.set(pid, {
        groupId: contestGroupId,
        contestId: contestKey || String(contestId),
        problemId: pid,
        problemToken
      });
    });

    const descText = cleanOpenDesc(contest.desc || '');

    const html = shellDefault(
      `<main class="page-main">
        <div class="open-problem-breadcrumb"><a class="breadcrumb-link" href="${hashPath('/problems')}">官网题库</a> / <strong>${escapeHtml(
          contest.title || contest.name
        )}</strong></div>

        <section class="card open-problemset-head-card">
          <div>
            <h2>${escapeHtml(contest.title || contest.name)}</h2>
            ${descText ? `<p>${escapeHtml(descText)}</p>` : ''}
          </div>
          <div class="open-problemset-head-metrics">
            <span>${escapeHtml(summary.problemCount ?? problems.length ?? 0)} 题</span>
            <span>${escapeHtml(summary.participantCount ?? 0)} 人答题</span>
            <span>${escapeHtml(summary.submissionCount ?? 0)} 次提交</span>
          </div>
        </section>

        <section class="card open-problemset-list-card">
          <div class="open-problemset-list-head">
            <h3>${escapeHtml(summary.problemCount ?? problems.length ?? 0)} 道题目</h3>
          </div>

          <div class="open-problemset-filter-row">
            <form id="contest-problem-search" class="open-problemset-search">
              <span class="group-space-search-icon" aria-hidden="true"></span>
              <input name="q" value="${escapeHtml(ctx.query.q || '')}" placeholder="搜索" />
            </form>
          </div>

          <div class="table-wrap open-problemset-table-wrap">
            <table class="open-problemset-table" id="contest-problem-tbody">
              <thead><tr><th>题目ID</th><th>题名</th><th>难度</th><th>通过率</th><th>通过人数</th><th>尝试人数</th><th>出题时间</th></tr></thead>
              <tbody>
                ${
                  pager.rows
                    .map((problem, index) => {
                      const pid = String(problem?._id || '');
                      const st = statMap.get(pid);
                      const passRate = st?.attemptCount ? `${Math.round((st.passUserCount / st.attemptCount) * 100)}%` : '-';
                      const displayId = (pager.current - 1) * pager.size + index + 1;
                      return `<tr>
                        <td>${displayId}</td>
                        <td class="problem-list-title-cell">${renderProblemListTitle(
                          problem,
                          hashPath(problemPath(contestGroupId, contest, problem, 'content'))
                        )}</td>
                        <td>${escapeHtml(problem.difficulty ?? '-')}</td>
                        <td>${passRate}</td>
                        <td>${escapeHtml(st?.passUserCount ?? 0)}</td>
                        <td>${escapeHtml(st?.attemptCount ?? 0)}</td>
                        <td>${fmtDate(problem.create_time || contest.create_time, false)}</td>
                      </tr>`;
                    })
                    .join('') || '<tr><td colspan="7" class="empty">暂无题目</td></tr>'
                }
              </tbody>
            </table>
          </div>

          ${renderFrontPager(pager, contestRoutePath, compact({ q: ctx.query.q || undefined }))}
        </section>
      </main>`,
      { top: 'problems' }
    );

    return {
      html,
      bind() {
        const searchForm = app.querySelector('#contest-problem-search');
        if (!searchForm) return;
        searchForm.addEventListener('submit', (event) => {
          event.preventDefault();
          navTo(contestRoutePath, compact({ q: searchForm.q.value.trim(), page: 1, size }));
        });
        searchForm.q.addEventListener('keydown', (event) => {
          if (event.key === 'Enter') {
            event.preventDefault();
            searchForm.dispatchEvent(new Event('submit'));
          }
        });
      }
    };
  }

  const contestProblemsHref = hashPath(contestRoutePath);
  const contestRankHref = contestBasePath.startsWith('/public/')
    ? hashPath(`${contestBasePath}/ranking`)
    : contestBasePath.startsWith('/contest/')
      ? hashPath(contestRoutePath, { tab: 'rank' })
      : hashPath(`${contestBasePath}/ranking`);
  const contestStatusHref = contestBasePath.startsWith('/public/')
    ? hashPath(`${contestBasePath}/status`)
    : contestBasePath.startsWith('/contest/')
      ? hashPath(contestRoutePath, { tab: 'submissions' })
      : hashPath(`${contestBasePath}/status`);
  const contestScoringRulesHref = contestBasePath.startsWith('/public/')
    ? hashPath(`${contestBasePath}/scoring-rules`)
    : contestBasePath.startsWith('/contest/')
      ? hashPath(contestRoutePath, { tab: 'scoring-rules' })
      : hashPath(`${contestBasePath}/scoring-rules`);

  const status = detectContestStatus(contest);
  const statusMeta =
    status === 'upcoming'
      ? { text: '即将举办', cls: 'upcoming' }
      : status === 'active'
        ? { text: '进行中', cls: 'active' }
        : { text: '已结束', cls: 'ended' };
  const contestTitle = String(contest.title || contest.name || '开放赛事');
  const contestDesc = cleanOpenDesc(contest.desc || '');
  const contestGroupId = String(contest.group_id || contestGroup?._id || contestGroup?.id || '').trim();
  const canPreviewBeforeStart = isWebsiteAdminLocal() || canManageContest;
  const contestNotStartedForViewer = status === 'upcoming' && !canPreviewBeforeStart;
  const metricProblemLabel = contestProblemMetricLabel(contest, summary, { canPreviewBeforeStart });
  const metricParticipantCount = Number(summary.participantCount ?? 0) || 0;
  const metricSubmissionCount = Number(summary.submissionCount ?? 0) || 0;
  const signupButton = contestSignupButtonMeta(contest, { from: 'contests' });
  const signupButtonHtml = signupButton.visible
    ? `<span data-contest-signup-actions class="is-inline-flex-center-gap6"><span data-contest-signup-cta>${renderContestSignupButton(signupButton, escapeHtml)}</span>${
        signupButton.refreshable
          ? '<button class="btn small" type="button" data-action="refresh-signup" aria-label="刷新报名状态" title="刷新报名状态"><span aria-hidden="true" class="is-rotate-90">↻</span></button>'
          : ''
      }</span>`
    : '';
  const page = Math.max(1, Number(ctx.query.page || 1));
  const size = Math.max(1, Number(ctx.query.size || 20));

  let body = '<section class="card contest-detail-card"><div class="empty">暂无数据</div></section>';
  let bindHandlers = () => {};

  if (tab === 'problems') {
    if (contestNotStartedForViewer) {
      body = `<section class="card contest-detail-card">
        <div class="contest-detail-card-head">
          <h3>比赛未开始</h3>
        </div>
        <div class="empty">比赛未开始</div>
      </section>`;
      bindHandlers = () => {};
    } else {
      const q = String(ctx.query.q || '').trim().toLowerCase();
      const [problems, problemStats] = await Promise.all([
        api(`/api/problems/contest/${contestId}`, {
          query: {}
        }).catch(() => []),
        api(`/api/submissions/contest/${contestId}/stats`, { query: { group: 'problem' } }).catch(() => [])
      ]);
      const statMap = new Map(problemStats.map((item) => [String(item.problem_id), item]));
      // 题目状态排序（实现已抽取到 services/shared.js problemStatusMeta）
      const orderedProblems = sortProblemsLexicographically(problems)
        .sort((a, b) => problemStatusMeta(a, contest).rank - problemStatusMeta(b, contest).rank);
      const filtered = orderedProblems.filter((problem) => {
        if (!q) return true;
        return [problem.title, problem.name, problem.ID].join(' ').toLowerCase().includes(q);
      });
      const pager = pagination(filtered, page, size);

      pager.rows.forEach((problem) => {
        const pid = String(problem?._id || '');
        if (!pid) return;
        const problemToken = preferredProblemToken(problem, String(contestId));
        state.problemContextCache.set(pid, {
          groupId: contestGroupId,
          contestId: String(contestId),
          problemId: pid,
          problemToken
        });
      });

      body = `<section class="card contest-detail-card">
        <div class="contest-detail-card-head">
          <h3>${pager.total} 道题目</h3>
        </div>
        <div class="contest-detail-problem-filter">
          <div class="contest-detail-filter-placeholder"></div>
          <form id="contest-problem-search" class="contest-search">
            <span class="contest-search-icon" aria-hidden="true"></span>
            <input name="q" value="${escapeHtml(ctx.query.q || '')}" placeholder="搜索" />
          </form>
        </div>
        <div class="table-wrap contest-detail-table-wrap">
          <table class="contest-detail-table contest-detail-problem-table">
            <thead>
              <tr>
                <th>题目ID</th>
                <th>题名</th>
                <th>状态</th>
                <th>难度</th>
                <th>通过率</th>
                <th>通过人数</th>
                <th>尝试人数</th>
              </tr>
            </thead>
            <tbody>
              ${
                pager.rows
                  .map((problem, index) => {
                    const pid = String(problem?._id || '');
                    const st = statMap.get(pid);
                    const attemptCount = Number(st?.attemptCount || 0);
                    const passUserCount = Number(st?.passUserCount || 0);
                    const passRate = attemptCount ? `${Math.round((passUserCount / attemptCount) * 100)}%` : '-';
                    const displayId = (pager.current - 1) * pager.size + index + 1;
                    const statusMeta = problemStatusMeta(problem, contest);
                    return `<tr>
                      <td>${displayId}</td>
                      <td class="problem-list-title-cell">${renderProblemListTitle(
                        problem,
                        hashPath(problemPath(contestGroupId, contest, problem, 'content'))
                      )}</td>
                      <td><span class="contest-status ${statusMeta.key}">${statusMeta.text}</span></td>
                      <td>${escapeHtml(problem.difficulty ?? '-')}</td>
                      <td>${passRate}</td>
                      <td>${passUserCount}</td>
                      <td>${attemptCount}</td>
                    </tr>`;
                  })
                  .join('') || '<tr><td colspan="7" class="empty">暂无题目</td></tr>'
              }
            </tbody>
          </table>
        </div>
        ${renderFrontPager(pager, contestRoutePath, compact({ q: ctx.query.q || undefined }))}
      </section>`;

      bindHandlers = () => {
        const form = app.querySelector('#contest-problem-search');
        if (!form) return;
        form.addEventListener('submit', (event) => {
          event.preventDefault();
          navTo(contestRoutePath, compact({ q: form.q.value.trim(), page: 1, size }));
        });
        form.q.addEventListener('keydown', (event) => {
          if (event.key === 'Enter') {
            event.preventDefault();
            form.dispatchEvent(new Event('submit'));
          }
        });
      };
    }
  } else if (tab === 'rank') {
    if (contestRankHidden) {
      body = `<section class="card contest-detail-card">
        <div class="empty is-empty-frozen">
          <p class="is-frozen-title">🔒 排行榜已关闭</p>
          <p class="is-color-muted">该赛事已关闭赛题排行榜，仅可查看自己的提交记录</p>
        </div>
      </section>`;
    } else {
      const rankingFrozen = contestRankMask.frozen;
      if (rankingFrozen) {
        body = `<section class="card contest-detail-card">
          <div class="empty is-empty-frozen">
            <p class="is-frozen-title">🔒 排行榜已封榜</p>
            <p class="is-color-muted">赛事结束后公开</p>
          </div>
        </section>`;
      } else {
      const stats = await api(`/api/submissions/contest/${contestId}/stats`).catch(() => []);
      const rankingMode = contest?.ranking_mode === 'num' ? 'num' : 'score';
      const rankRows = stats
        .map((item) => {
          const scoreRaw = Number(item?.score);
          const score = Number.isFinite(scoreRaw) ? scoreRaw : 0;
          return { ...item, score };
        })
        .sort((a, b) => {
          if (rankingMode === 'num') {
            return b.passCount - a.passCount || b.score - a.score || a.submissionCount - b.submissionCount;
          }
          return b.score - a.score || b.passCount - a.passCount || a.submissionCount - b.submissionCount;
        });
      const isTeamRanking = String(contest?.organization_mode || '').trim() === 'team' || String(contest?.organization_mode || '').trim() === 'huawei_team'
        || String(contest?.organization_mode || '').trim() === 'gitcode_team'
        || rankRows.some((item) => Boolean(item?.team));
      const pager = pagination(rankRows, page, size);

      body = `<section class="card contest-detail-card">
        <div class="contest-detail-card-head">
          <h3>赛事排名</h3>
          <p class="contest-detail-card-sub">排名按照${rankingMode === 'num' ? '通过题数' : '总分'}排名</p>
        </div>
        <div class="table-wrap contest-detail-table-wrap">
          <table class="contest-detail-table contest-detail-rank-table">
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
              ${
                pager.rows
                  .map((item, idx) => {
                    const ranking = (pager.current - 1) * pager.size + idx + 1;
                    const user = item.submitter || item.user || null;
                    const identity = isTeamRanking
                      ? item.team?.team_name || item.team?.name || item.team?.team_id || '-'
                      : rankIdentity(user);
                    const submitterId = item.submitter_id || user?._id || item.user_id;
                    const isSelf = state.user && String(state.user._id) === String(submitterId);
                    return `<tr class="${isSelf ? 'self' : ''}">
                      <td>${ranking}${isSelf ? '<span class="open-self-tag">我</span>' : ''}</td>
                      <td>${renderRankIdentityCell(identity, escapeHtml, 'contest-detail-rank-identity')}</td>
                      <td>${escapeHtml(item.passCount ?? 0)}</td>
                      <td>${escapeHtml(fmtScore(item.score, 2))}</td>
                      ${isTeamRanking ? `<td>${escapeHtml(item.attemptCount ?? 0)}</td><td>${escapeHtml(item.submissionCount ?? 0)}</td>` : ''}
                    </tr>`;
                  })
                  .join('') || `<tr><td colspan="${4 + 0 + (isTeamRanking ? 2 : 0)}" class="empty">暂无排行数据</td></tr>`
              }
            </tbody>
          </table>
        </div>
        ${renderFrontPager(
          pager,
          contestBasePath.startsWith('/public/') ? `${contestBasePath}/ranking` : contestRoutePath,
          contestBasePath.startsWith('/public/') ? {} : { tab: 'rank' }
        )}
      </section>`;
      }
    }
  } else if (tab === 'scoring-rules' || tab === 'award-list') {
    const heading = tab === 'award-list' ? '获奖名单' : '评分规则';
    const content = tab === 'award-list' ? awardList.content : String(contest.scoring_rules_content || '').trim();
    body = `<section class="card contest-detail-card">
      <div class="contest-detail-card-head">
        <h3>${heading}</h3>
      </div>
      <div class="open-problem-markdown">
        ${renderProblemDescriptionMarkdown(content, `暂无${heading}`)}
      </div>
    </section>`;
    bindHandlers = () => {};
  } else {
    // [评审 F-P3-4] 原 contestRankHidden/submissionsFrozen 占位面板已删除：方案A 后
    // 提交记录页签仅管理角色可达（tab 归一化把非管理员回落到题目列表），而管理角色
    // 恒豁免封榜/关闭排行榜遮蔽——两块面板不可达（与 group.js 同分支口径对齐）
    if (tab === 'submissions') {
      // 提交记录页签（共享模块，评审/产品决策：仅管理角色可见——普通用户在题目页
      // 可查自己的提交，无需浏览他人提交列表；tab 归一化已把非管理员回落到题目列表）
      // [占位符口径] /contest/:contestId 直达路径可服务私有组赛事（非仅公开组）：
      // 按赛事所属组动态判定（getGroup 走缓存），失败向隐藏方向失败（不虚标）
      let openContestGroup = null;
      if (contestGroupId) {
        openContestGroup = await getGroup(String(contestGroupId)).catch(() => null);
      }
      const submissionsResult = await contestSubmissionsTab.render({
        ctx,
        contestId,
        contestGroupId,
        contest,
        hasGroupNickname: Boolean(openContestGroup) && !openContestGroup.is_public,
        canModerate: canModerateSubmissions,
        canBan: canBanSubmissions,
        makeNav: (extra) => ({
          path: contestBasePath.startsWith('/public/') ? `${contestBasePath}/status` : contestRoutePath,
          query: compact({
            ...(contestBasePath.startsWith('/public/') ? {} : { tab: 'submissions' }),
            ...extra
          })
        })
      });
      body = submissionsResult.body;
      bindHandlers = submissionsResult.bindHandlers;
    }
  }

  const html = shellDefault(
    `<main class="contest-page contest-detail-page">
      <section class="contest-hero contest-detail-hero">
        <div class="contest-inner contest-detail-inner">
          <div class="open-problem-breadcrumb contest-detail-breadcrumb"><a class="breadcrumb-link" href="${hashPath(
            '/contests'
          )}">赛事</a> / <strong>${escapeHtml(contestTitle)}</strong></div>
	          <div class="contest-detail-head">
	            <div class="contest-detail-main">
	              <div class="contest-detail-title-row">
		                <h2>${escapeHtml(contestTitle)}</h2>
		                <span class="contest-status ${statusMeta.cls}">${statusMeta.text}</span>
                    ${signupButtonHtml}
	                  ${canManageContest ? `<a class="btn small" href="${contestAdminHref}">进入赛事后台</a>` : ''}
	                  ${isContestScreenAdminRole(managePermission?.role) ? `<a class="btn small" href="${hashPath(`/contest/${pathSeg(contestKey || contestId)}/screen`)}" target="_blank" rel="noopener noreferrer">全屏排行榜</a>` : ''}
		              </div>
	              ${contestDesc ? `<p class="contest-detail-desc">${escapeHtml(contestDesc)}</p>` : ''}
	              <div class="contest-detail-meta-row">
	                <div class="contest-detail-time-line">
	                  <span>开始时间：<strong>${fmtDate(contest.start_time, true)}</strong></span>
	                  <span>结束时间：<strong>${fmtDate(contest.end_time, true)}</strong></span>
	                </div>
	                <div class="contest-card-metrics contest-detail-metrics">
	                  <span><i class="metric-icon i-problem"></i>${metricProblemLabel}</span>
	                  <span><i class="metric-icon i-member"></i>${metricParticipantCount} 人答题</span>
	                  <span><i class="metric-icon i-submit"></i>${metricSubmissionCount} 次提交</span>
	                  ${(contest.is_open_contest && myQuota && myQuota.ledger === 'contest' && myQuota.enrolled !== false && (!contest.end_time || new Date(contest.end_time).getTime() > Date.now()))
	                    ? `<span><i class="metric-icon i-quota" aria-hidden="true"></i>${myQuota.unit === 'team' ? '本队' : '本人'}今日提交 ${Number(myQuota.used || 0)}/${Number(myQuota.limit != null ? myQuota.limit : 50)}</span>`
	                    : ''}
	                </div>
	              </div>
	            </div>
	          </div>
	        </div>
	      </section>

      <section class="contest-list-bg contest-detail-bg">
        <div class="contest-inner">
          <nav class="contest-detail-tabs">
            <a class="${tab === 'problems' ? 'active' : ''}" ${tab === 'problems' ? 'aria-current="page"' : ''} href="${contestProblemsHref}">题目列表</a>
            ${showTotalRanking && !contestRankHidden ? `<a class="${tab === 'rank' ? 'active' : ''}" ${tab === 'rank' ? 'aria-current="page"' : ''} href="${contestRankHref}">赛事排名</a>` : ''}
            ${contest.scoring_rules_enabled === true ? `<a class="${tab === 'scoring-rules' ? 'active' : ''}" ${tab === 'scoring-rules' ? 'aria-current="page"' : ''} href="${contestScoringRulesHref}">评分规则</a>` : ''}
            ${awardList.visible ? `<a class="${tab === 'award-list' ? 'active' : ''}" ${tab === 'award-list' ? 'aria-current="page"' : ''} href="${hashPath(contestRoutePath, { tab: 'award-list' })}">获奖名单</a>` : ''}
            ${canModerateSubmissions ? `<a class="${tab === 'submissions' ? 'active' : ''}" ${tab === 'submissions' ? 'aria-current="page"' : ''} href="${contestStatusHref}">提交记录</a>` : ''}
          </nav>
          ${body}
        </div>
      </section>
    </main>`,
    { top: 'contests' }
  );

	  return {
	    html,
	    bind() {
	      bindHandlers();
      const signupActions = app.querySelector('[data-contest-signup-actions]');
      if (signupActions) {
        signupActions.addEventListener('click', (event) => {
          const signupInfoBtn = event.target?.closest?.('[data-action="contest-signup-info"]');
          if (!signupInfoBtn) return;
          showToast('请填写报名信息');
        });
      }
      const refreshSignupBtn = signupActions?.querySelector('[data-action="refresh-signup"]');
      if (refreshSignupBtn) {
        refreshSignupBtn.addEventListener('click', async () => {
          if (!mustLogin()) return;
          refreshSignupBtn.disabled = true;
          try {
            const refreshUrl = String(contest.organization_mode || '').trim() === 'gitcode_team'
              ? `/api/contests/${contestId}/gitcode-signup/refresh`
              : `/api/contests/${contestId}/huawei-signup/refresh`;
            const refreshResult = await api(refreshUrl, {
              method: 'POST'
            });
            const updatedContest = applySignupRefresh(contest, refreshResult);
            [contestId, updatedContest._id, updatedContest.name]
              .map((value) => String(value || '').trim())
              .filter(Boolean)
              .forEach((key) => state.contestCache.set(key, updatedContest));
            const signupCta = signupActions.querySelector('[data-contest-signup-cta]');
            if (signupCta) {
              signupCta.innerHTML = renderContestSignupButton(
                contestSignupButtonMeta(updatedContest),
                escapeHtml
              );
            }
            // [第八轮] 差异化提示（未晋级/人数不足）是用户需读完后去外部平台操作的
            // 指引，默认 3.2s 转瞬即逝——带 message 时延长展示
            showToast(refreshResult?.signed_up === true
              ? '已报名'
              : (refreshResult?.message || (String(contest.organization_mode || '').trim() === 'gitcode_team'
                ? '暂未报名，请先前往 GitCode 赛事平台报名'
                : '暂未报名，请先前往 Huawei 赛事平台报名')),
              '', refreshResult?.signed_up === true || !refreshResult?.message ? 3200 : 8000);
            refreshSignupBtn.disabled = false;
          } catch (error) {
            refreshSignupBtn.disabled = false;
            showToast(error?.message || '刷新报名状态失败', 'error');
          }
        });
      }
    }
  };
}

  return {
    renderHome,
    renderOpenProblems,
    renderOpenContests,
    renderContestDetail
  };
}
