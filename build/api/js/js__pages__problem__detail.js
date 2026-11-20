import { rankIdentity, renderRankIdentityCell } from '../../core/shared.js';
import {
  buildProblemRankingPageQuery,
  normalizeProblemRankingSearch,
  problemRankingDisplayRank,
  problemRankingEmptyMessage,
  problemRankingSubmitterLabel
} from '../contest-screen-search.js';
import {
  renderSubmissionBanAction,
  renderSubmissionBanModal,
  bindSubmissionBanModal
} from '../submission-ban.js';
import { cannlabRequest, buildCannlabConnectUrl, cannlabErrorMessage } from './cannlab-flow.js';

export function renderProblemRankTbestCell({
  label,
  submissionId,
  canManage,
  href,
  renderChip,
  escapeHtml
}) {
  const normalizedLabel = String(label || '-');
  const chip = renderChip(normalizedLabel, 'better');
  if (
    !canManage
    || normalizedLabel === '-'
    || !String(submissionId || '').trim()
    || !String(href || '').trim()
  ) {
    return chip;
  }
  const esc = escapeHtml || ((v) => String(v ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c])));
  return `<a class="open-problem-rank-tbest-link" href="${esc(href)}" aria-label="查看最佳时间 ${esc(normalizedLabel)} 对应的提交">${chip}</a>`;
}

export function createProblemDetailPages(deps) {
  let prevModalEsc = null;
  let prevFocusTrap = null;
  const popupCleanups = new Set();
  // CANNLab 专用清理集合：与 GitCode 弹窗流程的 popupCleanups 分离，
  // 避免 GitCode 提交/关闭弹窗时 clear() 连带停掉 CANNLab 轮询与面板监听
  const cannlabCleanups = new Set();
  let submitAbortController = null;
  let claAbortController = null;
  const {
    state,
    resolveProblemBaselineEnabled,
    renderProblemMetaTags,
    preferredProblemToken,
    isPublicGroupRef,
    groupPath,
    contestPath,
    problemPath,
    problemSubmissionPath,
    groupContestScopedPath,
    groupProblemScopedPath,
    groupProblemSubmissionScopedPath,
    hashPath,
    navTo,
    escapeHtml,
    fmtDate,
    fmtScore,
    shellDefault,
    pagination,
    renderFrontPager,
    isPassStatus,
    openStatusChip,
    cleanOpenDesc,
    plainBlockText,
    renderProblemDescriptionMarkdown,
    parseProblemSections,
    testcaseTimeLabel,
    compareAgainstBaselineTone,
    renderProblemRankTimeChip,
    api,
    apiPath,
    assetPath,
    getContestStats,
    clearContestStatsCache,
    getGroup,
    getContest,
    isRankingFrozen,
    isRankingHidden,
    problemStartDisabledMeta,
    rankingViewMaskStatus,
    isGroupManagerLocal,
    isGroupAdminLocal,
    isWebsiteAdminLocal,
    openOverlayModal,
    closeOverlayModal,
    lockBodyForModal,
    unlockBodyForModal,
    showToast
  } = deps;

async function renderProblemDetail(ctx) {
  const problemId = String(ctx.params.problemId || '').trim();
  const tab = String(ctx.query.tab || 'content') === 'rank' ? 'rank' : 'content';
  const page = Math.max(1, Number(ctx.query.page || 1));
  const size = Math.max(1, Number(ctx.query.size || 20));
  const rankSearchQuery = tab === 'rank' ? normalizeProblemRankingSearch(ctx.query.q) : '';
  // [评审 F-P3-2] 后端身份只认签名 cookie，userId query 参数无人消费（死参数）
  const query = {};

  let problem;
  try {
    problem = await api(`/api/problems/${problemId}`, { query });
  } catch (err) {
    if (err.status === 404) return { html: shellDefault('<p>题目不存在</p>') };
    if (err.status === 403) return { html: shellDefault('<p>您无权限查看此题目</p>') };
    return { html: shellDefault('<p>加载题目失败，请稍后重试</p>') };
  }
  const isTheoryProblem = String(problem.code_template || '') === 'theory_question';
  const contest = await getContest(problem.contest_id);
  const group = await getGroup(contest.group_id).catch(() => null);
  const problemVersions = tab === 'rank'
    ? await api(`/api/problems/${problem._id || problemId}/versions`, { query }).catch(() => [])
    : [];
  const normalizeProblemTestcases = (items) => {
    if (!Array.isArray(items)) return [];
    return items
      .map((item) => {
        const testcase = item?.testcase_id && typeof item.testcase_id === 'object'
          ? item.testcase_id
          : item;
        const testcaseId = String(testcase?._id || testcase?.id || item?.testcase_id || '').trim();
        if (!testcaseId) return null;
        return {
          _id: testcaseId,
          id: testcaseId,
          ID: testcase?.ID ?? item?.ID,
          baseline: testcase?.baseline ?? item?.baseline,
          tbest: testcase?.tbest ?? item?.tbest,
          tbest_submission_id: testcase?.tbest_submission_id ?? item?.tbest_submission_id,
          ranking_excluded: testcase?.ranking_excluded ?? item?.ranking_excluded,
          unavailable: testcase?.unavailable ?? item?.unavailable,
          type: testcase?.type || item?.type || 'default'
        };
      })
      .filter(Boolean);
  };
  const problemTestcaseRows = normalizeProblemTestcases(problem.testcases);
  let totalTestcaseCount = Number(problem.total_testcase_count ?? problemTestcaseRows.length);

  // [BUG修复] 此前仅在 content 页签获取——排名页签的 KPI"已提交"恒显示 0 次。
  // 本人提交列表与页签无关（两个页签都渲染该 KPI），移除 tab 条件
  const userSubmissions =
    state.user
      ? await api(`/api/submissions/user/${state.user._id}/problem/${problemId}`).catch(() => [])
      : [];

  const contestId = String(contest?._id || contest?.id || '');
  const groupId = String(group?._id || contest.group_id || contest.group?._id || '');
  const problemObjectId = String(problem?._id || problem?.id || problemId);
  const contestRefId = contestId || String(contest?.contest_id || '');
  const urlSlug = String(ctx.params.problemName || '').trim() || problemId;
  const problemRouteRef = urlSlug || problem || problemObjectId;
  const problemToken = isTheoryProblem ? urlSlug : (urlSlug || preferredProblemToken(problem, contestRefId));
  const versionRouteToken = (version) => {
    const name = String(version?.name || '').trim();
    const canonicalName = String(version?.canonical_name || problem?.canonical_name || problem?.name || '').trim();
    const versionNo = Number(version?.version_no || 1);
    if (canonicalName && Number.isInteger(versionNo) && versionNo > 0 && (!name || name === canonicalName)) {
      return `${canonicalName}__v${versionNo}`;
    }
    return name || canonicalName;
  };
  const groupRef = group || contest.group || contest.group_id || '';
  const contextCache = state.problemContextCache.get(problemObjectId) || {};
  const contextGroupId = String(ctx.query.groupId || contextCache.groupId || groupId || '').trim();
  const contextContestId = String(ctx.query.contestId || contextCache.contestId || contestRefId || '').trim();
  const contextGroupRef = group || contextGroupId || groupRef;
  const contextContestRef = contest || contextContestId || contestRefId;
  const inGroupSpace = Boolean(contextGroupId) && !isPublicGroupRef(contextGroupId);

  state.problemContextCache.set(problemObjectId, {
    groupId,
    contestId: contestRefId,
    problemId: problemObjectId,
    problemToken
  });

  const problemStatsRows = contestId
    ? await getContestStats(contestId, 'problem')
    : [];
  const problemStats = (Array.isArray(problemStatsRows) ? problemStatsRows : []).find(
    (item) => String(item?.problem_id || item?._id || '').trim() === problemObjectId
  );
  const passUsersRaw = Number(problemStats?.passUserCount ?? problemStats?.passCount);
  const attemptUsersRaw = Number(problemStats?.attemptCount);
  // 封榜/关闭排行榜期间参与度计数保持下发（方案b：后端 stats/计数端点返回首次
  // 请求的快照值，本身恒定）——评审 F-P3-4：原"保持真实"注释已随快照落地失实；
  // 排行榜数据（名次/逐人时间/tbest）由排行榜端点与提交详情端点另行屏蔽
  const passUsers = Number.isFinite(passUsersRaw) ? passUsersRaw : 0;
  const attemptUsers = Number.isFinite(attemptUsersRaw) ? attemptUsersRaw : 0;
  const passRate = Number(attemptUsers) ? `${Math.round((Number(passUsers) / Number(attemptUsers)) * 100)}%` : '-';

  const sections = parseProblemSections(problem.desc || '');
  const sectionText = (key, fallback) => plainBlockText((sections[key] || []).join('\n'), fallback);
  const problemDesc = cleanOpenDesc(problem.desc || '');
  const descriptionText = isTheoryProblem
    ? (problemDesc || '暂无试卷介绍')
    : sectionText('description', problemDesc || '暂无题目描述');
  const descriptionHtml = renderProblemDescriptionMarkdown(descriptionText, isTheoryProblem ? '暂无试卷介绍' : '暂无题目描述');

  const problemTitle = String(problem.title || problem.name || '题目详情');
  const problemTimeKpis = [
    problem.start_time
      ? `<div class="open-problem-kpi open-problem-time-kpi"><span>题目开始：</span><strong>${escapeHtml(
          fmtDate(problem.start_time, true)
        )}</strong></div>`
      : '',
    problem.end_time
      ? `<div class="open-problem-kpi open-problem-time-kpi"><span>题目结束：</span><strong>${escapeHtml(
          fmtDate(problem.end_time, true)
        )}</strong></div>`
      : ''
  ].join('');
  const problemTimeRow = problemTimeKpis
    ? `<div class="open-problem-time-row">${problemTimeKpis}</div>`
    : '';
  const contestTitle = String(contest.title || contest.name || '开放题库');
  const groupTitle = String(
    group?.title
      || group?.name
      || (contextGroupRef && typeof contextGroupRef === 'object'
        ? contextGroupRef.title || contextGroupRef.name
        : '')
      || '小组'
  );
  const topNav = inGroupSpace ? 'groups' : contest.ongoing ? 'problems' : 'contests';
  const isOpenProblemDetail = !inGroupSpace && Boolean(contest.ongoing);
  const breadcrumbRoot = contest.ongoing ? '开放题库' : '赛事';
  const breadcrumbRootPath = inGroupSpace ? groupPath(contextGroupRef) : contest.ongoing ? '/problems' : '/contests';
  const breadcrumbContestPath = inGroupSpace
    ? groupContestScopedPath(contextGroupRef, contextContestRef)
    : contestPath(groupRef, contestRefId);
  const resolveProblemHref = (mode) =>
    inGroupSpace
      ? groupProblemScopedPath(contextGroupRef, contextContestRef, problemRouteRef, mode)
      : problemPath(groupRef, contestRefId, problemRouteRef, mode);
  const resolveSubmissionHref = (sid) =>
    inGroupSpace
      ? groupProblemSubmissionScopedPath(contextGroupRef, contextContestRef, problemRouteRef, sid)
      : problemSubmissionPath(groupRef, contestRefId, problemRouteRef, sid);

  const contentHref = hashPath(resolveProblemHref('content'));
  const rankHref = hashPath(resolveProblemHref('ranking'));
  const submitHref = hashPath(resolveProblemHref('submit')) + (isOpenProblemDetail ? '?from=home' : '');
  // 题目/赛事时间窗：已结束/未开始禁止进入答题（仅限非题单赛事，与后端
  // canSubmitCodeProblem/canSubmitProblem 的 !contest.ongoing 判定对齐；
  // 题单中超出时间窗的题目后端允许继续提交，按钮保持可用。
  // 网站管理员后端直接放行（canSubmitProblem 的 admin 分支），前端同样豁免
  // 置灰判定提取到 services/shared.js 纯函数（评审 B1：原内联闭包零测试，
  // 优先级链/管理员豁免/题单豁免的回归无护栏）
  const startBtnDisabledMeta = problemStartDisabledMeta(contest, problem, {
    isWebsiteAdmin: isWebsiteAdminLocal()
  });
  const breadcrumbHtml = inGroupSpace
    ? `<a class="breadcrumb-link" href="${hashPath(breadcrumbRootPath)}">${escapeHtml(
        groupTitle
      )}</a> / <a class="breadcrumb-link" href="${hashPath(breadcrumbContestPath)}">${escapeHtml(
        contestTitle
      )}</a> / <strong>${escapeHtml(problemTitle)}</strong>`
    : isOpenProblemDetail
      ? `<a class="breadcrumb-link" href="${hashPath(breadcrumbRootPath)}">${escapeHtml(
          breadcrumbRoot
        )}</a> / <strong>${escapeHtml(problemTitle)}</strong>`
      : `<a class="breadcrumb-link" href="${hashPath(breadcrumbRootPath)}">${escapeHtml(
          breadcrumbRoot
        )}</a> / <a class="breadcrumb-link" href="${hashPath(breadcrumbContestPath)}">${escapeHtml(
          contestTitle
        )}</a> / <strong>${escapeHtml(problemTitle)}</strong>`;

  const contentPanelHtml = `<div class="open-problem-detail-layout">
      <section class="card open-problem-content-card">
        <div class="open-problem-content-head">${isTheoryProblem ? '试卷介绍' : '题目内容'}</div>
        ${isTheoryProblem ? `
        <article class="open-problem-section">
          <div class="open-problem-markdown">${descriptionHtml}</div>
        </article>
        ` : `
        <article class="open-problem-section">
          <h4>描述</h4>
          <div class="open-problem-markdown">${descriptionHtml}</div>
        </article>
        `}
      </section>
      <aside class="card open-problem-record-card">
        <h3>我的提交记录</h3>
        <div class="open-problem-record-list">
          ${
            (userSubmissions || [])
              .map((item) => {
                const sid = String(item?._id || '');
                if (sid) {
                  state.submissionContextCache.set(sid, {
                    groupId,
                    contestId: contestRefId,
                    problemId: problemObjectId,
                    problemToken,
                    submissionId: sid
                  });
                }
                const href = sid ? hashPath(resolveSubmissionHref(sid)) : '';
                const body = isTheoryProblem
                  ? `<time>${fmtDate(item.create_time)}</time><span class="open-problem-record-meta"><span class="open-problem-record-score">${escapeHtml(String(item.theory_score ?? 0))}分</span>${openStatusChip(item.status)}</span>`
                  : `<time>${fmtDate(item.create_time)}</time>${openStatusChip(item.status)}`;
                if (!href) return `<div class="open-problem-record-item">${body}</div>`;
                return `<a class="open-problem-record-item" href="${href}">${body}</a>`;
              })
              .join('') ||
            '<div class="open-problem-record-empty">暂无提交记录</div>'
          }
        </div>
      </aside>
    </div>`;

  const normalizeBaselineTime = (value) => {
    const baseline = Number(value);
    return Number.isFinite(baseline) && baseline > 0 ? baseline : null;
  };
  const rankScoreValue = (item) => {
    const score = Number(item?.score);
    return Number.isFinite(score) ? score : 0;
  };
  let rankPager = pagination([], page, size);
  let rankUserMap = new Map();
  let testcaseIdOrder = [];
  let testcaseBaselineMap = new Map();
  let testcaseTbestMap = new Map();
  let testcaseTbestSubmissionMap = new Map();
  let testcaseTypeMap = new Map();
  let hiddenTestcaseIds = new Set();
  let unrankedTestcaseIds = new Set();
  let rankedTestcaseIds = new Set();
  let rankBaselineEnabled = false;
  let rankEnriched = [];
  let rankManagePermission = null;
  let canModerateSubmissions = false;

  let rankFrozen = false;
  let rankingHiddenForUser = false;

  // 管理员判定在三种场景下需要：rank 页签自身（操作列/封榜绕过）、
  // 限时封榜的绕过判定、以及"关闭赛题排行榜"时对普通用户隐藏提交排名页签的判定
  if (tab === 'rank' || isRankingFrozen(contest) || isRankingHidden(contest)) {
    // [产品决策·A1] isGroupManagerLocal 含助教（与后端 allowAssistant 口径一致）
    if (isGroupManagerLocal(group) || isWebsiteAdminLocal()) {
      canModerateSubmissions = true;
    } else if (state.user && contestId && group?.is_public) {
      // [评审 F-P2-2] 仅公开组查询：私有组无 contest_admin 角色路径（后端仅公开组
      // 授予），can_manage 与本地判定等价——原注释"私有组 contest_admin"场景不存在；
      // 外层条件已限定（rank 页签或冻结/隐藏生效），仅这两种场景多付一次轻量查询
      rankManagePermission = await api(`/api/contests/${contestId}/manage-permission`).catch(() => null);
      canModerateSubmissions = rankManagePermission?.can_manage === true;
    }
  }
  // [评审 F-P2-1] 封禁是写操作（后端 banSubmission 不含助教）：排名页操作列/弹窗
  // 用独立标志——助教可见榜单（canModerate）但不可封禁（canBan 仅组长/超管/contest_admin）
  const canBanSubmissions = isGroupAdminLocal(group) || isWebsiteAdminLocal() || Boolean(rankManagePermission?.can_manage);
  // 遮蔽判定提取到 services/shared.js（评审 B1：三页统一豁免口径）
  const rankingMask = rankingViewMaskStatus(contest, {
    canModerate: canModerateSubmissions,
    isGroupManager: isGroupManagerLocal(group),
    isWebsiteAdmin: isWebsiteAdminLocal()
  });
  rankFrozen = rankingMask.frozen;
  // "关闭赛题排行榜"（永久封榜）：持续生效不受窗口约束，普通用户不展示提交排名页签（管理员照常可见）
  rankingHiddenForUser = rankingMask.hidden;

  if (tab === 'rank') {
    // [评审 U-P3-14/F-P3-7] hidden（关闭排行榜）与 frozen 是两个独立维度——此前取数
    // 门只挡 frozen，hidden 时仍发起注定为空的排名请求（后端对无管理角色用户返回
    // 空榜，仅浪费一次请求与富化计算），渲染层才丢弃数据
    if (rankFrozen || rankingHiddenForUser) {
      rankEnriched = [];
      rankPager = pagination([], page, size);
    } else {
      const rankingPayload = await api(`/api/problems/${problemId}/ranking`, {
        query: buildProblemRankingPageQuery(query, page, size, rankSearchQuery)
      }).catch(() => null);
      const rankingRows = Array.isArray(rankingPayload?.rows)
        ? rankingPayload.rows
        : Array.isArray(rankingPayload?.list)
          ? rankingPayload.list
          : [];
      const testcaseList = Array.isArray(rankingPayload?.testcases)
        ? rankingPayload.testcases
        : problemTestcaseRows;
      const testcaseRows = (Array.isArray(testcaseList) ? testcaseList : []).filter(item => item?.unavailable !== true);
      totalTestcaseCount = Number(rankingPayload?.total_testcase_count ?? problem.total_testcase_count ?? testcaseRows.length);
      unrankedTestcaseIds = new Set(testcaseRows.filter(item => item.ranking_excluded === true).map(item => String(item._id)));
      rankedTestcaseIds = new Set(testcaseRows.filter(item => item.ranking_excluded === false).map(item => String(item._id)));
      testcaseIdOrder = testcaseRows
        .map((testcase) => String(testcase?._id || testcase?.id || '').trim())
        .filter(Boolean);
      hiddenTestcaseIds = new Set(
        testcaseRows
          .filter((testcase) => testcase?.hidden === true)
          .map((testcase) => String(testcase?._id || testcase?.id || '').trim())
          .filter(Boolean)
      );
      testcaseBaselineMap = new Map(
        testcaseRows.map((testcase) => [
          String(testcase?._id || testcase?.id || '').trim(),
          normalizeBaselineTime(testcase?.baseline)
        ])
      );
      testcaseTbestMap = new Map(
        testcaseRows.map((testcase) => [
          String(testcase?._id || testcase?.id || '').trim(),
          normalizeBaselineTime(testcase?.tbest)
        ])
      );
      testcaseTbestSubmissionMap = new Map(
        testcaseRows.map((testcase) => [
          String(testcase?._id || testcase?.id || '').trim(),
          String(testcase?.tbest_submission_id || '').trim()
        ])
      );
      testcaseTypeMap = new Map(
        testcaseRows.map((testcase) => [
          String(testcase?._id || testcase?.id || '').trim(),
          String(testcase?.type || 'default')
        ])
      );
      const hasBaselineTimes = Array.from(testcaseBaselineMap.values()).some((baseline) => baseline !== null);
      const problemEnableBaseline = resolveProblemBaselineEnabled(problem);
      rankBaselineEnabled = problemEnableBaseline || hasBaselineTimes;

      rankUserMap = new Map(
        rankingRows
          .map((item) => [String(item?.user_id || '').trim(), item?.submitter || item?.user || null])
          .filter(([userId, user]) => Boolean(userId && user))
      );
      rankEnriched = rankingRows.map((item) => {
        const submission = item?.submission || {};
        const submissionId = String(item?.submission_id || submission?._id || item?._id || '').trim();
        const list = Array.isArray(item?.result) ? item.result : [];
        const resultMap = new Map(
          list.map((entry) => [String(entry?.testcase_id || '').trim(), entry]).filter(([id]) => Boolean(id))
        );
        const score = rankScoreValue(item);
        const passTimeList = list.filter((entry) => isPassStatus(entry?.testcase_status)).map((entry) => Number(entry?.time));
        const validPassTimes = passTimeList.filter((time) => Number.isFinite(time) && time > 0);
        const avgTime = validPassTimes.length
          ? validPassTimes.reduce((sum, time) => sum + time, 0) / validPassTimes.length
          : Number.MAX_SAFE_INTEGER;
        const pointEntries = testcaseIdOrder.length
          ? testcaseIdOrder.map((testcaseId) => {
              if (hiddenTestcaseIds.has(testcaseId)) {
                return { label: '*', tone: 'neutral' };
              }
              const testcase = resultMap.get(testcaseId);
              if (!isPassStatus(testcase?.testcase_status)) {
                return { label: '-', tone: 'neutral' };
              }
              if (testcaseTypeMap.get(testcaseId) === 'functional') {
                return { label: 'pass', tone: 'neutral' };
              }
              return {
                label: testcaseTimeLabel(testcase?.time),
                tone: rankBaselineEnabled
                  ? compareAgainstBaselineTone(
                      testcase?.testcase_status,
                      testcase?.time,
                      testcaseBaselineMap.get(testcaseId)
                    )
                  : 'neutral'
              };
            })
          : list.map((testcase) => {
              if (!isPassStatus(testcase?.testcase_status)) {
                return { label: '-', tone: 'neutral' };
              }
              if (String(testcase?.type || '').toLowerCase() === 'functional') {
                return { label: 'pass', tone: 'neutral' };
              }
              return {
                label: testcaseTimeLabel(testcase?.time),
                tone: 'neutral'
              };
            });
        return {
          ...item,
          _id: submissionId,
          user_id: item?.user_id || submission?.user_id,
          score,
          status: item?.status || submission?.status,
          create_time: item?.create_time || submission?.create_time,
          result: list,
          avgTime,
          pointEntries
        };
      });
      const rankTotal = Number(rankingPayload?.total ?? rankEnriched.length);
      const rankSize = Math.max(1, Number(rankingPayload?.size || size));
      const rankPages = Math.max(1, Number(rankingPayload?.pages || Math.ceil(rankTotal / rankSize)));
      const rankCurrent = Math.min(rankPages, Math.max(1, Number(rankingPayload?.current || rankingPayload?.page || page)));
      rankPager = {
        total: Number.isFinite(rankTotal) ? rankTotal : rankEnriched.length,
        pages: Number.isFinite(rankPages) ? rankPages : 1,
        current: Number.isFinite(rankCurrent) ? rankCurrent : page,
        size: rankSize,
        rows: rankEnriched
      };
    }
  }
  const isTeamRanking = String(contest?.organization_mode || '').trim() === 'huawei_team'
    || String(contest?.organization_mode || '').trim() === 'gitcode_team'
    || rankEnriched.some((item) => Boolean(item?.team));
  const testcaseColumnCount = isTheoryProblem
    ? 0
    : (testcaseIdOrder.length > 0
      ? testcaseIdOrder.length
      : rankEnriched.reduce(
          (max, item) => Math.max(max, Array.isArray(item.pointEntries) ? item.pointEntries.length : 0),
          0
        ));
  const showBaselineRow = rankBaselineEnabled && testcaseColumnCount > 0;
  const showTbestRow = testcaseColumnCount > 0;
  const testcaseHeadHtml = Array.from(
    { length: testcaseColumnCount },
    (_, index) => {
      const id = testcaseIdOrder[index];
      const excluded = unrankedTestcaseIds.has(id);
      const counted = rankedTestcaseIds.has(id);
      return `<th class="${excluded ? 'rank-case-excluded' : counted ? 'rank-case-counted' : ''}">测试点 ${index + 1}${excluded || counted ? `<span class="rank-case-label">${excluded ? '不计入排行' : '计入排行'}${hiddenTestcaseIds.has(id) ? ' · 隐藏' : ''}</span>` : ''}</th>`;
    }
  ).join('');
  const baselineHeadHtml = showBaselineRow
    ? `<tr class="open-problem-rank-baseline-row">
        <th class="open-problem-rank-baseline-label" colspan="${isTeamRanking ? 6 : 4}">Baseline时间</th>
        ${Array.from({ length: testcaseColumnCount }, (_, index) => {
          const testcaseId = testcaseIdOrder[index];
          const label = !testcaseId ? '-' : (hiddenTestcaseIds.has(testcaseId) ? '*' : testcaseTimeLabel(testcaseBaselineMap.get(testcaseId)));
          return `<th>${renderProblemRankTimeChip(label, 'baseline')}</th>`;
        }).join('')}
        ${canModerateSubmissions ? '<th></th>' : ''}
      </tr>`
    : '';
  const tbestHeadHtml = showTbestRow
    ? `<tr class="open-problem-rank-tbest-row">
        <th class="open-problem-rank-tbest-label" colspan="${isTeamRanking ? 6 : 4}">TBest时间</th>
        ${Array.from({ length: testcaseColumnCount }, (_, index) => {
          const testcaseId = testcaseIdOrder[index];
          if (testcaseId && hiddenTestcaseIds.has(testcaseId)) {
            return `<th>${renderProblemRankTimeChip('*', 'tbest')}</th>`;
          }
          const isFunctional = testcaseId && testcaseTypeMap.get(testcaseId) === 'functional';
          const label = testcaseId && !isFunctional
            ? testcaseTimeLabel(testcaseTbestMap.get(testcaseId))
            : '-';
          const submissionId = testcaseId
            ? testcaseTbestSubmissionMap.get(testcaseId) || ''
            : '';
          if (submissionId) {
            state.submissionContextCache.set(submissionId, {
              groupId,
              contestId: contestRefId,
              problemId: problemObjectId,
              problemToken,
              submissionId
            });
          }
          const href = submissionId ? hashPath(resolveSubmissionHref(submissionId)) : '';
          return `<th>${renderProblemRankTbestCell({
            label,
            submissionId,
            canManage: canModerateSubmissions,
            href,
            renderChip: renderProblemRankTimeChip,
            escapeHtml
          })}</th>`;
        }).join('')}
        ${canModerateSubmissions ? '<th></th>' : ''}
      </tr>`
    : '';
  const rankEmptyColspan = (isTeamRanking ? 6 : 4) + testcaseColumnCount + (canBanSubmissions ? 1 : 0);

  rankPager.rows.forEach((item) => {
    const sid = String(item?._id || '');
    if (!sid) return;
    state.submissionContextCache.set(sid, {
      groupId,
      contestId: contestRefId,
      problemId: problemObjectId,
      problemToken,
      submissionId: sid
    });
  });
  const rankPagerPath = resolveProblemHref('ranking');
  const rankRouteBaseQuery = rankPagerPath.startsWith('/problem/') ? { tab: 'rank' } : {};
  const rankPagerQuery = buildProblemRankingPageQuery(
    rankRouteBaseQuery,
    rankPager.current,
    rankPager.size,
    rankSearchQuery
  );

  const versionSelectHtml = Array.isArray(problemVersions) && problemVersions.length > 1
    ? `<select class="select is-select-version" id="problem-version-rank-select" aria-label="选择题目版本">
        ${problemVersions
          .map((version) => {
            const versionId = String(version?._id || version?.id || '').trim();
            const routeToken = versionRouteToken(version);
            const selected = versionId && versionId === problemObjectId ? 'selected' : '';
            const label = `${version?.version_label || `v${version?.version_no || 1}`} ${version?.start_time ? fmtDate(version.start_time, true) : ''}`;
            return `<option value="${escapeHtml(routeToken)}" data-problem-id="${escapeHtml(versionId)}" ${selected}>${escapeHtml(label.trim())}</option>`;
          })
          .join('')}
      </select>`
    : '';
  const rankPanelHtml = rankingHiddenForUser
    ? `<section class="card open-problem-rank-card">
        <div class="empty is-empty-frozen">
          <p class="is-frozen-title">🔒 排行榜已关闭</p>
          <p class="is-color-muted">该赛事已关闭赛题排行榜，仅可查看自己的提交记录</p>
        </div>
      </section>`
    : rankFrozen
    ? `<section class="card open-problem-rank-card">
        <div class="empty is-empty-frozen">
          <p class="is-frozen-title">🔒 排行榜已封榜</p>
          <p class="is-color-muted">赛事结束后公开</p>
        </div>
      </section>`
    : `<section class="card open-problem-rank-card">
      <div class="toolbar is-mb-12 open-problem-rank-toolbar">
        <h3 class="is-margin-0">提交排名</h3>
        ${totalTestcaseCount ? `<span class="rank-case-summary">共 ${totalTestcaseCount} 个测试点 · ${testcaseColumnCount - unrankedTestcaseIds.size} 个计入排行</span>` : ''}
        <div class="open-problem-rank-toolbar-actions">
          <form class="open-problem-rank-search" id="problem-ranking-search-form" role="search">
            <input class="field open-problem-rank-search-input" id="problem-ranking-search-input" type="search" maxlength="100" autocomplete="off" value="${escapeHtml(rankSearchQuery)}" placeholder="${escapeHtml(group && !group.is_public ? '搜索用户昵称、组内昵称、GitCode 用户名、Huawei 用户名或队伍名' : '搜索用户昵称、GitCode 用户名、Huawei 用户名或队伍名')}" aria-label="搜索提交排名" />
            <button class="btn small" type="submit">搜索</button>
            ${rankSearchQuery ? '<button class="btn small" id="problem-ranking-search-clear" type="button">清除</button>' : ''}
          </form>
          ${versionSelectHtml}
        </div>
      </div>
      <div class="table-wrap open-problem-rank-table-wrap">
        <table class="open-problem-rank-table">
          <thead>
            <tr>
              <th>排名</th>
              ${isTeamRanking ? `<th>队伍</th><th>${problemRankingSubmitterLabel(problem?.ranking_submission_mode)}</th>` : '<th>提交人</th>'}
              ${isTeamRanking ? '<th>状态</th><th>分数</th><th>提交时间</th>' : '<th>提交时间</th><th>分数</th>'}
              ${testcaseHeadHtml}
              ${canBanSubmissions ? '<th>操作</th>' : ''}
            </tr>
            ${tbestHeadHtml}
            ${baselineHeadHtml}
          </thead>
          <tbody>
            ${
              rankPager.rows
                .map((item, index) => {
                  const ranking = problemRankingDisplayRank(
                    item?.rank,
                    index,
                    rankPager.current,
                    rankPager.size
                  );
                  const user = item.submitter || rankUserMap.get(String(item.user_id));
                  const teamName = item.team?.team_name || item.team?.name || item.team?.team_id || '-';
                  // [口径统一] 身份标签与排名单元格同源：rankIdentity 只算一次
                  const identity = rankIdentity(user);
                  const targetLabel = identity !== '-' ? identity : String(item.user_id || '-');
                  const isSelf = state.user && String(state.user._id) === String(item.user_id);
                  const testcaseCells = Array.from({ length: testcaseColumnCount }, (_, caseIndex) => {
                    const entry = item.pointEntries?.[caseIndex];
                    const label = entry?.label || '-';
                    const id = testcaseIdOrder[caseIndex];
                    const cellClass = unrankedTestcaseIds.has(id) ? 'rank-case-excluded' : rankedTestcaseIds.has(id) ? 'rank-case-counted' : '';
                    if (!showBaselineRow) {
                      return `<td class="${cellClass}">${escapeHtml(label)}</td>`;
                    }
                    return `<td class="${cellClass}">${renderProblemRankTimeChip(label, entry?.tone || 'neutral')}</td>`;
                  }).join('');
                  return `<tr class="${isSelf ? 'self' : ''}">
                    <td>${ranking}${isSelf ? '<span class="open-self-tag">我</span>' : ''}</td>
                    ${
                      isTeamRanking
                        ? `<td>${renderRankIdentityCell(teamName, escapeHtml)}</td><td>${renderRankIdentityCell(rankIdentity(user), escapeHtml)}</td>`
                        : `<td>${renderRankIdentityCell(rankIdentity(user), escapeHtml)}</td>`
                    }
                    ${
                      isTeamRanking
                        ? `<td>${openStatusChip(item.status)}</td><td>${escapeHtml(isTheoryProblem ? String(Math.round(Number(item.score)) || 0) : fmtScore(item.score, 2))}</td><td>${fmtDate(item.create_time)}</td>`
                        : `<td>${fmtDate(item.create_time)}</td><td>${escapeHtml(isTheoryProblem ? String(Math.round(Number(item.score)) || 0) : fmtScore(item.score, 2))}</td>`
                    }
                    ${testcaseCells}
                    ${canBanSubmissions ? `<td>${renderSubmissionBanAction({
                      canManage: true,
                      submissionId: item?._id,
                      targetLabel,
                      escapeHtml
                    })}</td>` : ''}
                  </tr>`;
                })
                .join('') || `<tr><td colspan="${rankEmptyColspan}" class="empty">${escapeHtml(problemRankingEmptyMessage(rankSearchQuery))}</td></tr>`
            }
          </tbody>
        </table>
      </div>
      ${renderFrontPager(rankPager, rankPagerPath, rankPagerQuery)}
    </section>`;

  const showGitCodeSubmit = contest && contest.submit_enabled === true;
  // [产品语义·勿加时间窗口] "提交开源仓"与"开始答题"的时间窗语义不同，勿对齐：
  // 它是把已通过的解答贡献到赛事开源仓库的动作（主用途是赛后贡献），
  // submit_enabled 开关即唯一门禁——赛中、赛后、题单（ongoing，无"结束"概念）
  // 均显示且可点击。勿按 startBtnDisabledMeta/isContestEnded 置灰：
  // 评审曾多轮误判为"与开始答题状态机不一致"，两版"对齐"修复方向均与产品语义相反。
  // 赛中提交的解答可见性由赛事方自行管理仓库可见性承担。后端同口径注释见
  // getGitCodeSubmitStatus 与 services/GitCodeSubmit.ts。
  const gitCodeSubmitBtnHtml = showGitCodeSubmit
    ? '<button type="button" class="open-problem-start-btn gitcode-submit-btn" id="gitcode-submit-btn">提交开源仓</button>'
    : '';

  const html = shellDefault(
    `<main class="page-main">
      <div class="open-problem-breadcrumb">${breadcrumbHtml}</div>

      <section class="card open-problem-head-card">
        <div class="open-problem-head-main">
          <div class="open-problem-title-row">
            <h2>${escapeHtml(problemTitle)}</h2>
            ${renderProblemMetaTags(problem)}
          </div>
        </div>
        <div class="open-problem-head-side">
          <div class="open-problem-head-info">
            ${isTheoryProblem ? `
            <div class="open-problem-stat-row">
              <div class="open-problem-kpi"><span>题目数量：</span><strong>${escapeHtml(String(problem.theory_question_count ?? ((problem.theory_questions || []).length || (problem.theory_selection_rules || []).reduce((s, r) => s + (r.count || 0), 0))))}</strong></div>
              <div class="open-problem-kpi"><span>总分：</span><strong>${escapeHtml(String(problem.theory_total_score ?? 100))}</strong></div>
              <div class="open-problem-kpi"><span>通过线：</span><strong>${escapeHtml(String(problem.theory_pass_score ?? 60))}</strong></div>
            </div>
            <div class="open-problem-stat-row">
              <div class="open-problem-kpi"><span>提交配额：</span><strong>${escapeHtml(String(problem.theory_quota_days ?? 1))}日${escapeHtml(String(problem.theory_quota_limit ?? 50))}次</strong></div>
              <div class="open-problem-kpi"><span>已提交：</span><strong>${escapeHtml(String(userSubmissions?.length || 0))}次</strong></div>
            </div>
            ` : `
            <div class="open-problem-stat-row">
              <div class="open-problem-kpi"><span>通过率：</span><strong>${escapeHtml(passRate)}</strong></div>
              <div class="open-problem-kpi"><span>通过人数：</span><strong>${escapeHtml(passUsers)}</strong></div>
              <div class="open-problem-kpi"><span>尝试人数：</span><strong>${escapeHtml(attemptUsers)}</strong></div>
            </div>
            ${problemTimeRow}
            `}
          </div>
          ${startBtnDisabledMeta.disabled
            ? `<span class="open-problem-start-btn is-disabled" role="button" tabindex="0" aria-disabled="true" title="${startBtnDisabledMeta.title}" data-action="disabled-start-hint">开始答题</span>`
            : `<a class="open-problem-start-btn" href="${submitHref}">开始答题</a>`}
          ${gitCodeSubmitBtnHtml}
          ${problem?.enable_cannlab && !isTheoryProblem && state.user ? `<div class="repo-cloud-ide-hover"><div class="cloud-ide-beta"><button type="button" class="cannlab-btn" id="cannlab-btn" aria-label="CANNLab" aria-haspopup="menu" aria-expanded="false">
            <svg class="cannlab-icon" aria-hidden="true" viewBox="0 0 1024 1024"><path fill="#C7000B" d="M829.344 483.04h104.168c21.248 0 34.536-23.008 23.904-41.416L791.08 153.52a110.432 110.432 0 0 0-95.64-55.216H364.76c-21.248 0-34.536 23.008-23.904 41.416l52.08 90.208a55.216 55.216 0 0 0 47.816 27.608h210.576c9.864 0 18.976 5.264 23.912 13.808L781.52 455.432a55.216 55.216 0 0 0 47.824 27.6z"></path><path fill="#231716" d="M791.08 870.472l166.344-288.112c10.624-18.4-2.656-41.416-23.92-41.416h-104.16a55.232 55.232 0 0 0-47.824 27.608L683.2 738.856a55.208 55.208 0 0 1-47.808 27.6h-230.08a55.208 55.208 0 0 1-47.808-27.6L242.464 539.6a55.16 55.16 0 0 1 0-55.216l99.32-172.024a55.24 55.24 0 0 0 0-55.208l-52.08-90.216c-10.624-18.4-37.192-18.4-47.816 0l-167.36 289.84a110.472 110.472 0 0 0 0 110.432l175.096 303.264a110.448 110.448 0 0 0 95.64 55.216H695.44c39.456 0 75.904-21.048 95.64-55.216zM531.096 469.256L454.24 336.152c-5.312-9.2 1.328-20.704 11.96-20.704h151.68c9.88 0 18.992 5.256 23.92 13.8l76.848 133.104c5.312 9.2-1.328 20.704-11.952 20.704h-151.68a27.624 27.624 0 0 1-23.928-13.8z m-50.144 56.56L403.12 660.64c-5.312 9.2-18.592 9.2-23.912 0l-77.84-134.824a27.584 27.584 0 0 1 0-27.608l77.84-134.832c5.32-9.2 18.6-9.2 23.912 0l77.84 134.832a27.584 27.584 0 0 1 0 27.6z"></path></svg><span>C<span class="cloud-ide-cann-a">A</span>NNLab</span></button><div class="cloud-ide-beta__panel cann-beat" id="cannlab-panel" style="display:none"><button type="button" class="cloud-ide-beta__row" id="cannlab-trial-row">950尝鲜体验</button><div class="cloud-ide-beta__section"><div class="cloud-ide-beta__section-head"><span class="cloud-ide-beta__section-title" role="button" tabindex="0" id="cannlab-cloud-dev">云开发</span><button type="button" class="cloud-ide-beta__create" id="cannlab-create-env">新建环境</button></div><ul class="cloud-ide-beta__list" id="cannlab-env-list"></ul><p class="cloud-ide-beta__empty" id="cannlab-env-empty" style="display:none">暂无可连接的开发环境</p></div></div></div></div>` : ''}
        </div>
      </section>

      <nav class="open-problem-tabbar">
        <a class="${tab === 'content' ? 'active' : ''}" ${tab === 'content' ? 'aria-current="page"' : ''} href="${contentHref}">${isTheoryProblem ? '试卷介绍' : '题目内容'}</a>
        ${rankingHiddenForUser ? '' : `<a class="${tab === 'rank' ? 'active' : ''}" ${tab === 'rank' ? 'aria-current="page"' : ''} href="${rankHref}">提交排名</a>`}
      </nav>

      ${tab === 'rank' ? rankPanelHtml : contentPanelHtml}

      ${tab === 'rank' && canBanSubmissions ? renderSubmissionBanModal({ isTeamRanking }) : ''}

      ${showGitCodeSubmit ? `<div class="modal-mask gitcode-submit-modal" id="gitcode-submit-modal">
        <div class="gitcode-submit-dialog" role="dialog" aria-modal="true" aria-labelledby="gitcode-modal-title">
          <div class="gitcode-modal-header">
            <h3 id="gitcode-modal-title" class="gitcode-modal-title">提交开源仓</h3>
            <button type="button" id="gitcode-modal-close" aria-label="关闭" class="gitcode-close-btn">×</button>
          </div>
          <div id="gitcode-existing-pr-notice" role="alert" class="gitcode-pr-notice"></div>
          <div id="gitcode-modal-body" class="gitcode-dialog-body"></div>
        </div>
      </div>` : ''}
    </main>`,
    { top: topNav }
  );

  // [清理] 页面级 teardown：离开题目页（SPA 路由）时释放弹窗/监听/轮询/请求；
  // 由 app.js 的 disposeCurrentPage 调用，进入时也调用一次做兜底清理。
  const cleanupPage = () => {
    document.querySelectorAll('.gitcode-dynamic-popup').forEach(el => el.remove());
    document.querySelector('.cannlab-confirm-mask')?.remove();
    popupCleanups.forEach(fn => { try { fn(); } catch (_) {} });
    popupCleanups.clear();
    cannlabCleanups.forEach(fn => { try { fn(); } catch (_) {} });
    cannlabCleanups.clear();
    if (submitAbortController) { try { submitAbortController.abort(); } catch (_) {} submitAbortController = null; }
    if (claAbortController) { try { claAbortController.abort(); } catch (_) {} claAbortController = null; }
    unlockBodyForModal('gitcode-cla-popup');
    unlockBodyForModal('gitcode-progress-popup');
    unlockBodyForModal('gitcode-submit-modal');
    if (prevModalEsc) { document.removeEventListener('keydown', prevModalEsc); prevModalEsc = null; }
    if (prevFocusTrap) { document.removeEventListener('keydown', prevFocusTrap); prevFocusTrap = null; }
  };

  return {
    html,
    bind() {
      cleanupPage();

      const rankSearchForm = document.querySelector('#problem-ranking-search-form');
      const rankSearchInput = document.querySelector('#problem-ranking-search-input');
      const rankSearchClear = document.querySelector('#problem-ranking-search-clear');
      if (rankSearchForm) {
        rankSearchForm.addEventListener('submit', (event) => {
          event.preventDefault();
          navTo(
            rankPagerPath,
            buildProblemRankingPageQuery(
              rankRouteBaseQuery,
              1,
              rankPager.size,
              rankSearchInput?.value || ''
            )
          );
        });
      }
      if (rankSearchClear) {
        rankSearchClear.addEventListener('click', () => {
          navTo(
            rankPagerPath,
            buildProblemRankingPageQuery(rankRouteBaseQuery, 1, rankPager.size, '')
          );
        });
      }

      const versionSelect = document.querySelector('#problem-version-rank-select');
      if (versionSelect) {
        versionSelect.addEventListener('change', () => {
          const selectedOption = versionSelect.selectedOptions?.[0];
          const nextProblemToken = String(versionSelect.value || '').trim();
          const nextProblemId = String(selectedOption?.dataset?.problemId || '').trim();
          if (!nextProblemToken || nextProblemId === problemObjectId) return;
          const nextPath = inGroupSpace
            ? groupProblemScopedPath(contextGroupRef, contextContestRef, nextProblemToken, 'ranking')
            : problemPath(groupRef, contestRefId, nextProblemToken, 'ranking');
          navTo(nextPath);
        });
      }

      // 置灰的开始答题按钮：键盘/触屏用户聚焦或点击时提示禁用原因（title 仅 hover 可见）。
      // focus 仅在键盘导航（:focus-visible）时提示——鼠标点击会先触发 focus 再 click，
      // 若 focus 无条件提示会同 click 叠出两条相同 toast。
      // 键盘路径 focus 与 Enter/Space 也会连发两条：用短窗去抖，窗内重复提示只播一次
      const disabledStartBtn = document.querySelector('[data-action="disabled-start-hint"]');
      if (disabledStartBtn) {
        const hint = String(disabledStartBtn.getAttribute('title') || '');
        let lastHintAt = 0;
        const showHintOnce = () => {
          if (!hint) return;
          const now = Date.now();
          if (now - lastHintAt < 1500) return;
          lastHintAt = now;
          showToast(hint);
        };
        disabledStartBtn.addEventListener('click', showHintOnce);
        disabledStartBtn.addEventListener('focus', () => {
          if (hint && disabledStartBtn.matches(':focus-visible')) showHintOnce();
        });
        // span[role=button] 不自动派发 Enter/Space 的 click，补 keydown（Space 顺带阻止页面滚动）
        disabledStartBtn.addEventListener('keydown', (e) => {
          if (e.key === 'Enter' || e.key === ' ') {
            e.preventDefault();
            showHintOnce();
          }
        });
      }

      bindSubmissionBanModal({
        api,
        showToast,
        openOverlayModal,
        closeOverlayModal,
        onSuccess: () => {
          try { clearContestStatsCache(contestRefId); } catch {}
          navTo(rankPagerPath, rankPagerQuery, { replace: true });
        }
      });

      const cannlabBtn = document.querySelector('#cannlab-btn');
        const cannlabPanel = document.querySelector('#cannlab-panel');
        const cannlabEnvList = document.querySelector('#cannlab-env-list');
        const cannlabEnvEmpty = document.querySelector('#cannlab-env-empty');
        if (cannlabBtn && cannlabPanel) {
          let cannlabConfig = { environmentUrl: '', webideOrigin: '', vscodeEnv: '', trialUrl: '' };
          // OAuth 绑定/重新授权回调结果提示（读后清除 query，避免 SPA 重渲染重复提示）
          (() => {
            const params = new URLSearchParams(location.search);
            const bindResult = params.get('bindResult');
            if (!bindResult) return;
            const reason = params.get('reason') || '';
            // 冷却截止时间（北京时间，与后端同口径）；无 until 时兜底不带具体时长（冷却时长可配置）
            let cooldownUntilText = '';
            let cooldownProviderLabel = '该账号';
            if (reason === 'identity_cooldown') {
              const providerParam = (params.get('provider') || '').trim();
              cooldownProviderLabel = providerParam === 'gitcode' ? '该 GitCode 账号' : providerParam === 'huawei' ? '该华为帐号' : '该账号';
              const untilIso = params.get('until');
              const d = untilIso ? new Date(untilIso) : null;
              if (d && !Number.isNaN(d.getTime())) {
                const beijing = new Date(d.getTime() + 8 * 60 * 60 * 1000);
                cooldownUntilText = `，请于北京时间 ${beijing.toISOString().slice(0, 10)} ${beijing.toISOString().slice(11, 16)} 后再试`;
              } else {
                cooldownUntilText = '，请在冷却期结束后再试';
              }
            }
            const failureText = reason === 'gitcode_already_bound' ? '该 GitCode 已绑定其他账号'
              : reason === 'huawei_already_bound' ? '该华为帐号已绑定其他账号'
              : reason === 'gitcode_username_missing' ? '无法从 GitCode 获取用户名，绑定失败，请稍后重试'
              : reason === 'identity_cooldown' ? `${cooldownProviderLabel}近期从其他账号释放，处于冷却期，暂时无法绑定${cooldownUntilText}`
              : (reason === 'missing_user' || reason === 'user_not_found') ? '绑定失败，请重新登录后重试'
              : 'GitCode 绑定失败，请稍后重试';
            if (bindResult === 'success') showToast('GitCode 绑定成功');
            else showToast(failureText, 'error');
            params.delete('bindResult'); params.delete('reason'); params.delete('provider'); params.delete('until');
            const qs = params.toString();
            history.replaceState(null, '', `${location.pathname}${qs ? '?' + qs : ''}${location.hash}`);
          })();
          const loadCannlabConfig = async () => {
            const cfg = await cannlabRequest(api, '/config');
            cannlabConfig = cfg && typeof cfg === 'object' ? cfg : {};
            const trialRow = document.querySelector('#cannlab-trial-row');
            // [临时] 950尝鲜体验先隐藏（待链接性质/签名时效与 GitCode 确认后再放开）
            if (trialRow) trialRow.style.display = 'none';
          };
          let cannlabTimer = null;

        const cannlabOpenPanel = () => {
          clearTimeout(cannlabTimer);
          cannlabPanel.style.display = '';
          cannlabPanel.classList.add('cloud-ide-beta-fade-enter-active', 'cloud-ide-beta-fade-enter-from');
          requestAnimationFrame(() => requestAnimationFrame(() => {
            cannlabPanel.classList.remove('cloud-ide-beta-fade-enter-from');
            cannlabTimer = setTimeout(() => cannlabPanel.classList.remove('cloud-ide-beta-fade-enter-active'), 200);
          }));
          cannlabBtn.setAttribute('aria-expanded', 'true');
        };

        const cannlabClosePanel = () => {
          clearTimeout(cannlabTimer);
          cannlabPanel.classList.add('cloud-ide-beta-fade-leave-active', 'cloud-ide-beta-fade-leave-to');
          cannlabTimer = setTimeout(() => {
            cannlabPanel.style.display = 'none';
            cannlabPanel.classList.remove('cloud-ide-beta-fade-leave-active', 'cloud-ide-beta-fade-leave-to');
          }, 150);
          cannlabBtn.setAttribute('aria-expanded', 'false');
          stopCannlabPolling(); // 面板关闭后停止环境轮询
        };

        // ================= CANNLab 云开发面板（按 GitCode 业务逻辑实现） =================

        const WEBIDE_ICON_URL = assetPath('/cannlab-web-ide.svg');
        const VSCODE_ICON_URL = assetPath('/cannlab-vscode.svg');

        // ---------- 字段归一化: 资源根对象 → instance_info → resource_info → resource_config → repo_info ----------
        const cannlabPick = (res, field) => {
          for (const source of [res, res?.instance_info, res?.resource_info, res?.resource_config, res?.repo_info]) {
            const value = source?.[field];
            if (value !== undefined && value !== null && value !== '') return value;
          }
          return undefined;
        };

        // ---------- 状态归一化: running / stopped / opening / stopping / unknown ----------
        // OpenAPI 文档: 判断实例状态以 status_code 为准; 未识别的状态码按处理中(opening)对待
        const normalizeCannlabStatusKey = (value) => String(value ?? '').trim().toLowerCase().replace(/-/g, '_');
        const CANNLAB_STATUS_LOOKUP = {
          '2': 'running', running: 'running', processing: 'running',
          '3': 'opening', opening: 'opening', booting: 'opening', starting: 'opening',
          '4': 'stopped', stopped: 'stopped', shutdown: 'stopped', shut_down: 'stopped',
          '5': 'stopping', stopping: 'stopping', shutting_down: 'stopping', 'shutting down': 'stopping',
          '9': 'unknown', unknown: 'unknown', exception: 'unknown', error: 'unknown'
        };
        const resolveCannlabStatus = (res) => {
          const codeKey = normalizeCannlabStatusKey(cannlabPick(res, 'status_code'));
          if (CANNLAB_STATUS_LOOKUP[codeKey]) return CANNLAB_STATUS_LOOKUP[codeKey];
          const statusKey = normalizeCannlabStatusKey(cannlabPick(res, 'status'));
          if (CANNLAB_STATUS_LOOKUP[statusKey]) return CANNLAB_STATUS_LOOKUP[statusKey];
          const eventKey = normalizeCannlabStatusKey(cannlabPick(res, 'res_operate_event'));
          if (eventKey === 'devenv_start') return 'opening';
          if (eventKey === 'devenv_close') return 'stopping';
          return 'opening'; // 未识别状态码(创建中/删除中等中间态)按处理中对待
        };

        // ---------- 环境记录构建(只展示能够取得有效实例标识的环境) ----------
        const buildCannlabRecord = (res) => {
          if (!res || typeof res !== 'object') return null;
          const key = cannlabPick(res, 'instance_key') ?? cannlabPick(res, 'id') ?? cannlabPick(res, 'instance_id');
          if (!key) return null;
          return {
            key: String(key),
            name: String(cannlabPick(res, 'instance_name') ?? cannlabPick(res, 'name') ?? key),
            pairId: cannlabPick(res, 'pair_id') || null,
            spec: String(cannlabPick(res, 'spec_name') ?? '').trim(),
            specCategory: String(cannlabPick(res, 'spec_category') ?? '').trim().toLowerCase(),
            status: resolveCannlabStatus(res),
            repoPath: String(cannlabPick(res, 'repo_path') ?? '').trim(),
            workspaceFolder: String(cannlabPick(res, 'workspace_folder') ?? '').trim(),
            devstageId: cannlabPick(res, 'devstage_id') ?? cannlabPick(res, 'dev_stage_id') ?? null,
            repoUrl: String(cannlabPick(res, 'repo_url') ?? '').trim(),
            repoBranch: String(cannlabPick(res, 'repo_branch') ?? '').trim(),
            repoName: String(cannlabPick(res, 'repo_name') ?? '').trim(),
            repoLang: String(cannlabPick(res, 'repo_lang') ?? '').trim(),
            openType: String(cannlabPick(res, 'open_type') ?? '').trim(),
            utmSource: String(cannlabPick(res, 'utm_source') ?? '').trim(),
            utmAdplace: String(cannlabPick(res, 'utm_adplace') ?? '').trim(),
            raw: res
          };
        };

        // ---------- 设备标签: 950 / NPU A3 / NPU A2 / CPU ----------
        const cannlabDeviceTag = (record) => {
          const haystack = [record.specCategory, String(cannlabPick(record.raw, 'resource_type') ?? ''), record.spec].join(' ').toLowerCase();
          if (haystack.includes('a5') || haystack.includes('950')) return '950';
          if (haystack.includes('a3') || haystack.includes('910c')) return 'NPU A3';
          if (haystack.includes('a2') || haystack.includes('910b') || haystack.includes('npu')) return 'NPU A2';
          return 'CPU';
        };

        // ---------- CPU/NPU 配对环境合并: 相同 pair_id + 至少一个 npu 成员 + 至少一个非 npu 成员 ----------
        const mergeCannlabPairs = (records) => {
          const paired = new Map();
          const singles = [];
          for (const record of records) {
            if (!record.pairId) { singles.push(record); continue; }
            if (!paired.has(record.pairId)) paired.set(record.pairId, []);
            paired.get(record.pairId).push(record);
          }
          const merged = [];
          for (const members of paired.values()) {
            const npuMembers = members.filter((m) => m.specCategory === 'npu');
            const cpuMembers = members.filter((m) => m.specCategory !== 'npu');
            if (npuMembers.length && cpuMembers.length) {
              const cpu = cpuMembers[0]; // 配对行的开关机和连接对象为 CPU 成员
              const npu = npuMembers[0];
              const segments = String(members[0].name).split('_');
              merged.push({
                ...cpu,
                name: segments.length > 1 ? segments.slice(0, -1).join('_') : String(members[0].name),
                pairTag: cannlabDeviceTag(npu) || cannlabDeviceTag(cpu),
                pairSpec: [npu.spec, cpu.spec].filter(Boolean).join('；')
              });
            } else {
              merged.push(...members);
            }
          }
          return [...merged, ...singles];
        };

        // ---------- 开关机乐观状态(最长保留 2 分钟) ----------
        const cannlabOptimistic = new Map();
        const effectiveCannlabStatus = (record) => {
          const overlay = cannlabOptimistic.get(record.key);
          if (!overlay) return record.status;
          if (record.status === overlay.target || Date.now() > overlay.until) {
            cannlabOptimistic.delete(record.key);
            return record.status;
          }
          return overlay.target === 'running' ? 'opening' : 'stopping';
        };

        // ---------- WebIDE / VSCode 工作目录 ----------
        // ---------- 列表提取: 兼容数组 / content / list / items / records / data ----------
        const extractCannlabArray = (data) => Array.isArray(data) ? data
          : ['content', 'list', 'items', 'records', 'data'].map((k) => data?.[k]).find(Array.isArray) || [];

        const showCannlabEnvMessage = (text) => {
          if (cannlabEnvList) { cannlabEnvList.innerHTML = ''; cannlabEnvList.style.display = 'none'; }
          if (cannlabEnvEmpty) { cannlabEnvEmpty.textContent = text; cannlabEnvEmpty.style.display = ''; }
        };

        // ---------- 环境列表渲染 ----------
        const renderCannlabEnvs = (records) => {
          if (!cannlabEnvList || !cannlabEnvEmpty) return;
          // 列表渲染成功 → 清掉可能残留的"绑定/重新授权"引导链接
          cannlabPanel.querySelector('#cannlab-connect-result')?.remove();
          if (!Array.isArray(records) || records.length === 0) {
            showCannlabEnvMessage('暂无可连接的开发环境');
            return;
          }
          cannlabEnvEmpty.style.display = 'none';
          cannlabEnvList.style.display = '';
          cannlabEnvList.innerHTML = '';
          for (const record of records) {
            const status = effectiveCannlabStatus(record);
            const running = status === 'running'; // 只有 running 状态可以连接
            const switchOn = status === 'running' || status === 'opening';
            const switchLocked = status === 'opening' || status === 'stopping' || status === 'unknown';
            const switching = status === 'opening' || status === 'stopping';

            const li = document.createElement('li');
            li.className = 'cloud-ide-beta__item';

            // 左侧: 环境名 + 设备标签 / 规格
            const left = document.createElement('div');
            left.className = 'cloud-ide-beta__item-left';
            const title = document.createElement('div');
            title.className = 'cloud-ide-beta__item-title';
            const nameSpan = document.createElement('span');
            nameSpan.className = 'cloud-ide-beta__item-name';
            nameSpan.setAttribute('role', 'button');
            nameSpan.textContent = record.name;
            nameSpan.title = String(cannlabPick(record.raw, 'instance_name') ?? '').trim() || record.name;
            if (running) {
              nameSpan.setAttribute('tabindex', '0');
              nameSpan.setAttribute('aria-disabled', 'false');
              const openWebIde = () => connectCannlabWebIDE(record);
              nameSpan.addEventListener('click', openWebIde); // 点击运行中环境名称默认通过 WebIDE 连接
              nameSpan.addEventListener('keydown', (e) => { if (e.key === 'Enter') openWebIde(); }); // 支持 Enter 键
            } else {
              nameSpan.classList.add('is-disabled');
              nameSpan.setAttribute('tabindex', '-1');
              nameSpan.setAttribute('aria-disabled', 'true');
            }
            const tagText = record.pairTag || cannlabDeviceTag(record);
            const tagEm = document.createElement('em');
            tagEm.className = `cloud-ide-beta__item-tag${tagText === 'CPU' ? '' : ' cloud-ide-beta__item-tag--npu'}`;
            tagEm.textContent = tagText;
            title.append(nameSpan, tagEm);
            left.append(title);
            const specText = record.pairSpec || record.spec; // 规格为空时不展示
            if (specText) {
              const specSpan = document.createElement('span');
              specSpan.className = 'cloud-ide-beta__item-spec';
              specSpan.textContent = specText; // 单行省略, 悬停展示完整内容
              specSpan.title = specText;
              left.append(specSpan);
            }

            // 右侧: 开关机 Switch + WebIDE / VSCode 连接按钮
            const actions = document.createElement('div');
            actions.className = 'cloud-ide-beta__item-actions';
            const powerSwitch = document.createElement('button');
            powerSwitch.type = 'button';
            powerSwitch.setAttribute('role', 'switch');
            powerSwitch.setAttribute('aria-checked', switchOn ? 'true' : 'false');
            powerSwitch.className = `cloud-ide-beta__switch${switchOn ? ' is-checked' : ''}${switching ? ' is-loading' : ''}`;
            powerSwitch.disabled = switchLocked;
            powerSwitch.title = { running: '关机', stopped: '开机', opening: '开机中…', stopping: '关机中…' }[status] || '电源';
            const thumb = document.createElement('span');
            thumb.className = 'cloud-ide-beta__switch-thumb';
            powerSwitch.appendChild(thumb);
            powerSwitch.addEventListener('click', (e) => {
              // 阻止冒泡: 重绘会摘除本按钮, 冒泡到 document 会被误判为外点导致面板关闭
              e.stopPropagation();
              requestCannlabPowerSwitch(record, status);
            });

            const webideBtn = document.createElement('button');
            webideBtn.type = 'button';
            webideBtn.className = 'cloud-ide-beta__action';
            webideBtn.setAttribute('aria-label', 'Web IDE');
            webideBtn.title = 'Web IDE'; // 悬停展示连接方式提示
            webideBtn.disabled = !running;
            webideBtn.innerHTML = `<img src="${WEBIDE_ICON_URL}" alt="" aria-hidden="true">`;
            webideBtn.addEventListener('click', () => connectCannlabWebIDE(record));

            const vscodeBtn = document.createElement('button');
            vscodeBtn.type = 'button';
            vscodeBtn.className = 'cloud-ide-beta__action';
            vscodeBtn.setAttribute('aria-label', 'Visual Studio Code（本地）');
            vscodeBtn.title = 'Visual Studio Code（本地）';
            vscodeBtn.disabled = !running;
            vscodeBtn.innerHTML = `<img src="${VSCODE_ICON_URL}" alt="" aria-hidden="true">`;
            vscodeBtn.addEventListener('click', () => connectCannlabVSCode(record));

            actions.append(powerSwitch, webideBtn, vscodeBtn);
            li.append(left, actions);
            cannlabEnvList.appendChild(li);
          }
        };

        // ---------- 开关机入口(先校验, 再二次确认) ----------
        const requestCannlabPowerSwitch = (record, status) => {
          if (!state.user?.ID) { showToast('请先登录后再操作', 'error'); return; } // 操作时再次校验登录
          if (!record.key) return;
          if (['opening', 'stopping', 'unknown'].includes(status)) return; // 开机中/关机中/未知状态不可操作
          if (status === 'stopped') { openCannlabConfirm({ mode: 'start', record }); return; } // 只有 stopped 可以申请开机
          if (status === 'running') { openCannlabConfirm({ mode: 'stop', record }); return; } // 只有 running 可以申请关机
        };

        const showCannlabLink = (url, label) => {
          let box = cannlabPanel.querySelector('#cannlab-connect-result');
          if (!box) {
            box = document.createElement('div');
            box.id = 'cannlab-connect-result';
            cannlabPanel.appendChild(box);
          }
          box.textContent = '';
          const link = document.createElement('a');
          link.href = url;
          link.target = '_blank';
          link.rel = 'noopener noreferrer';
          link.textContent = label;
          box.appendChild(link);
        };

        const connectCannlab = async (record, ide) => {
          if (!state.user?.ID) { showToast('请先登录后再操作', 'error'); return; }
          // [防弹窗拦截] 仅 WebIDE：在用户点击手势内先同步开一个空白页；await /prepare 之后再导航到目标地址，
          // 避免"异步之后调用 window.open"被浏览器弹窗拦截。VS Code 走本地协议(vscode://)，无需新标签页。
          const pendingTab = ide === 'webide' ? window.open('about:blank', '_blank') : null;
          if (pendingTab) { try { pendingTab.opener = null; } catch (_) { /* ignore */ } }
          try {
            const result = await cannlabRequest(api, '/prepare', {
              method: 'POST',
              data: { problemId: problemObjectId, instanceKey: record.key, ide,
                requestId: crypto.randomUUID() }
            });
            if (result.status !== 'ready') {
              if (pendingTab) pendingTab.close();
              showToast('准备请求已提交，完成状态尚未确认，请稍后刷新环境', 'info');
              return;
            }
            const url = buildCannlabConnectUrl(cannlabConfig, ide, record.key, result.folder,
              result.devStageId || record.devstageId, record);
            if (ide === 'webide') {
              if (pendingTab) pendingTab.location.href = url;
              else window.open(url, '_blank', 'noopener'); // 极少数禁用新窗口场景兜底
            } else {
              // VS Code：交给本地协议处理，不新开标签页（否则残留 about:blank）
              const anchor = document.createElement('a');
              anchor.href = url;
              anchor.style.display = 'none';
              document.body.appendChild(anchor);
              anchor.click();
              anchor.remove();
            }
          } catch (error) {
            if (pendingTab) pendingTab.close();
            showToast(cannlabErrorMessage(error), 'error');
            const code = error?.payload?.code;
            if (code === 'GITCODE_BIND_REQUIRED' && state.user?.ID) {
              // 未绑定：引导去"账号设置"手工绑定
              showCannlabLink(apiPath('/me/settings'), '前往账号设置绑定 GitCode');
            } else if (code === 'GITCODE_REAUTH_REQUIRED' && state.user?.ID) {
              // 已绑定但失效：就地重新授权，完成后回到当前题目页
              const params = new URLSearchParams({ scene: 'bind', userId: String(state.user.ID),
                returnUrl: `${location.pathname}${location.search}${location.hash}` });
              showCannlabLink(`${apiPath('/api/users/oauth/gitcode/authorize')}?${params}`, '重新授权 GitCode');
            } else if (code === 'CANNLAB_INSTANCE_UNAVAILABLE' && state.user?.ID) {
              showCannlabLink(apiPath('/me/settings'), '查看已绑定账号');
            }
          }
        };
        const connectCannlabWebIDE = (record) => connectCannlab(record, 'webide');
        const connectCannlabVSCode = (record) => connectCannlab(record, 'vscode');

        // ---------- 操作门面(代理自动注入凭证, 无需前端令牌) ----------
        const cannlabOps = () => {
          const resource = (key) => `/api/v5/cann/resources/${encodeURIComponent(key)}`;
          return {
            list: () => cannlabRequest(api, '/api/v5/cann/resources?type=cann&page=1&per_page=100'),
            start: (key) => cannlabRequest(api, `${resource(key)}/start?type=cann`, { method: 'POST' }),
            stop: (key) => cannlabRequest(api, `${resource(key)}/stop?type=cann`, { method: 'POST' })
          };
        };

        // ---------- 环境列表查询与轮询 ----------
        let cannlabRecords = [];
        let cannlabQueryInFlight = false;
        let cannlabPollTimer = null;
        let cannlabRetryAt = 0;

        const stopCannlabPolling = () => {
          if (cannlabPollTimer) { clearInterval(cannlabPollTimer); cannlabPollTimer = null; }
        };

        const queryCannlabEnvs = async () => {
          if (cannlabQueryInFlight) return; // 同一时间只允许存在一个环境列表请求
          if (!cannlabPanel.isConnected) { stopCannlabPolling(); return; } // 页面已卸载（SPA 切页）：停止轮询
          if (cannlabPanel.style.display === 'none' || document.hidden || Date.now() < cannlabRetryAt) return;
          if (!state.user?.ID) { stopCannlabPolling(); showCannlabEnvMessage('暂无可连接的开发环境'); return; } // 用户退出登录后停止轮询
          cannlabQueryInFlight = true;
          try {
            const ops = cannlabOps();
            const data = await ops.list();
            cannlabRecords = mergeCannlabPairs(extractCannlabArray(data).map(buildCannlabRecord).filter(Boolean));
            renderCannlabEnvs(cannlabRecords);
          } catch (err) {
            // [CANNLab 适配] GitCode 凭证失效: 停止轮询并提示重新授权
            const code = err?.payload?.code;
            if (code === 'GITCODE_BIND_REQUIRED' || code === 'GITCODE_REAUTH_REQUIRED') {
              stopCannlabPolling();
              showCannlabEnvMessage(cannlabErrorMessage(err));
              if (state.user?.ID) {
                if (code === 'GITCODE_BIND_REQUIRED') {
                  // 未绑定：引导去"账号设置"手工绑定
                  showCannlabLink(apiPath('/me/settings'), '前往账号设置绑定 GitCode');
                } else {
                  // 已绑定但失效：就地重新授权，完成后回到当前题目页
                  const params = new URLSearchParams({ scene: 'bind', userId: String(state.user.ID),
                    returnUrl: `${location.pathname}${location.search}${location.hash}` });
                  showCannlabLink(`${apiPath('/api/users/oauth/gitcode/authorize')}?${params}`, '重新授权 GitCode');
                }
              }
              return;
            }
            if (err?.status === 429) cannlabRetryAt = Date.now() + Math.min(300, Math.max(1, Number(err.retryAfter) || 60)) * 1000;
            if (err?.status === 401 && !state.user) stopCannlabPolling();
            showCannlabEnvMessage(cannlabErrorMessage(err));
          } finally {
            cannlabQueryInFlight = false;
          }
        };

        const startCannlabPolling = () => {
          stopCannlabPolling();
          queryCannlabEnvs(); // 面板展开后立即查询一次
          cannlabPollTimer = setInterval(queryCannlabEnvs, 3000); // 面板保持展开期间每 3 秒轮询
        };
        cannlabCleanups.add(stopCannlabPolling); // 离开当前页面后停止轮询（独立集合，不受 GitCode 弹窗清理影响）

        // ---------- “我的环境”列表页跳转(携带 repoPath / branch / isFork) ----------
        const cannlabEnvironmentUrl = () => {
          const first = cannlabRecords.find((r) => r.repoPath);
          if (!cannlabConfig.environmentUrl) return '';
          if (!first) return cannlabConfig.environmentUrl;
          const params = new URLSearchParams({ repoPath: first.repoPath, isFork: 'false' });
          if (first.repoBranch) params.set('branch', first.repoBranch);
          return `${cannlabConfig.environmentUrl}?${params.toString()}`;
        };

        // ---------- 开关机二次确认弹窗 ----------
        const openCannlabConfirm = ({ mode, record }) => {
          const isStart = mode === 'start';
          document.querySelector('#cannlab-confirm')?.remove();
          const mask = document.createElement('div');
          mask.className = 'cannlab-confirm-mask';
          mask.id = 'cannlab-confirm';
          mask.innerHTML = `
            <div class="cannlab-confirm-dialog" role="dialog" aria-modal="true" aria-labelledby="cannlab-confirm-title">
              <button type="button" class="cannlab-confirm-close" aria-label="关闭">×</button>
              <h3 class="cannlab-confirm-title" id="cannlab-confirm-title">${isStart ? '启动实例' : '关机实例'}</h3>
              <p class="cannlab-confirm-text">确认${isStart ? '启动' : '关机'}实例「${escapeHtml(record.name)}」吗？</p>
              <div class="cannlab-confirm-actions">
                <button type="button" class="cannlab-confirm-btn is-secondary">取消</button>
                <button type="button" class="cannlab-confirm-btn is-primary">${isStart ? '启动' : '关机'}</button>
              </div>
            </div>`;
          document.body.appendChild(mask);
          const closeBtn = mask.querySelector('.cannlab-confirm-close');
          const cancelBtn = mask.querySelector('.cannlab-confirm-btn.is-secondary');
          const confirmBtn = mask.querySelector('.cannlab-confirm-btn.is-primary');
          const closeDialog = () => mask.remove();
          closeBtn.addEventListener('click', closeDialog);
          cancelBtn.addEventListener('click', closeDialog);
          mask.addEventListener('click', (e) => { if (e.target === mask) closeDialog(); });
          confirmBtn.addEventListener('click', async () => {
            // 请求进行期间: 弹窗不可关闭、取消/关闭按钮禁用、确认按钮展示加载状态
            closeBtn.disabled = true;
            cancelBtn.disabled = true;
            confirmBtn.disabled = true;
            confirmBtn.classList.add('is-loading');
            confirmBtn.textContent = '处理中…';
            // 乐观状态: stopped→opening(目标 running) / running→stopping(目标 stopped)
            cannlabOptimistic.set(record.key, { target: isStart ? 'running' : 'stopped', until: Date.now() + 120000 });
            renderCannlabEnvs(cannlabRecords);
            try {
              const ops = cannlabOps();
              const result = await (isStart ? ops.start(record.key) : ops.stop(record.key));
              if (result && result.success === false) throw new Error('操作被拒绝');
              closeDialog();
              if (cannlabPanel.style.display !== 'none') queryCannlabEnvs(); // 面板仍展开则立即补查一次, 之后继续轮询
            } catch (e) {
              cannlabOptimistic.delete(record.key); // 失败: 删除乐观过渡记录, 恢复操作前状态
              renderCannlabEnvs(cannlabRecords);
              closeDialog();
              const resourceShortage = isStart && e?.payload?.code === 'CANNLAB_UPSTREAM_ERROR' && Number(e?.status) === 400;
              const detail = resourceShortage ? '当前CANNLab资源不足，请稍后重试'
                : (e?.error_message ?? e?.errorMessage ?? e?.detail ?? e?.message ?? e?.statusMessage);
              showToast(detail || (isStart ? '启动失败' : '关闭失败'), 'error');
            }
          });
        };

        // ---------- 事件绑定 ----------
        cannlabBtn.addEventListener('click', async () => {
          if (cannlabPanel.style.display === 'none') {
            cannlabOpenPanel();
            try {
              await loadCannlabConfig();
              if (cannlabPanel.style.display !== 'none') startCannlabPolling();
            } catch (error) {
              showCannlabEnvMessage(cannlabErrorMessage(error));
            }
          } else {
            cannlabClosePanel(); // 内部已停止轮询
          }
        });

        document.querySelector('#cannlab-trial-row')?.addEventListener('click', () => {
          if (!cannlabConfig.trialUrl) return;
          window.open(cannlabConfig.trialUrl, '_blank', 'noopener');
          cannlabClosePanel();
        });
        // 点击“云开发”标题: 新标签页打开“我的环境”列表页(整页加载)
        document.querySelector('#cannlab-cloud-dev')?.addEventListener('click', () => {
          const url = cannlabEnvironmentUrl();
          if (!url) { showToast('环境页面地址尚未配置', 'error'); return; }
          window.open(url, '_blank', 'noopener');
          cannlabClosePanel();
        });
        document.querySelector('#cannlab-create-env')?.addEventListener('click', () => {
          const url = cannlabEnvironmentUrl();
          if (!url) { showToast('环境页面地址尚未配置', 'error'); return; }
          window.open(url, '_blank', 'noopener');
          showToast('请在 GitCode 完成创建，返回本站后刷新环境列表');
          cannlabClosePanel();
        });

        const onCannlabDocClick = (e) => {
          if (cannlabPanel.style.display === 'none') return;
          if (e.target instanceof Element && e.target.closest('.repo-cloud-ide-hover, .cannlab-confirm-mask')) return;
          cannlabClosePanel();
        };
        const onCannlabDocKey = (e) => {
          if (e.key !== 'Escape') return;
          // 二次确认弹窗打开时，Esc 不关闭 CANNLab 面板（避免确认框残留）
          if (document.querySelector('.cannlab-confirm-mask')) return;
          if (cannlabPanel.style.display !== 'none') cannlabClosePanel();
        };
        document.addEventListener('click', onCannlabDocClick);
        document.addEventListener('keydown', onCannlabDocKey);
        cannlabCleanups.add(() => document.removeEventListener('click', onCannlabDocClick));
        cannlabCleanups.add(() => document.removeEventListener('keydown', onCannlabDocKey));
      }

      const gitcodeBtn = document.querySelector('#gitcode-submit-btn');
      const gitcodeModal = document.querySelector('#gitcode-submit-modal');
      const gitcodeModalBody = document.querySelector('#gitcode-modal-body');
      const gitcodeExistingPrNotice = document.querySelector('#gitcode-existing-pr-notice');
      const gitcodeModalClose = document.querySelector('#gitcode-modal-close');

      let gitcodeSubmitting = false;
      let gitcodeBtnOriginalText = '提交开源仓';

      const gitcodeFocusTrap = (e) => {
        if (!gitcodeModal || !gitcodeModal.isConnected) { document.removeEventListener('keydown', gitcodeFocusTrap); prevFocusTrap = null; return; }
        if (e.key !== 'Tab' || gitcodeModal.style.display === 'none') return;
        if (document.querySelector('.gitcode-dynamic-popup')) return;
        const focusable = [...new Set(Array.from(gitcodeModal.querySelectorAll(
          'button:not([disabled]), a[href]:not([tabindex="-1"]), input:not([disabled]):not([type="hidden"]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"]):not([disabled])'
        )).filter(el => el.offsetParent !== null))];
        if (focusable.length === 0) return;
        const first = focusable[0];
        const last = focusable[focusable.length - 1];
        if (e.shiftKey) {
          if (document.activeElement === first || !gitcodeModal.contains(document.activeElement)) {
            e.preventDefault();
            last.focus();
          }
        } else {
          if (document.activeElement === last || !gitcodeModal.contains(document.activeElement)) {
            e.preventDefault();
            first.focus();
          }
        }
      };

      const closeGitcodeModal = () => {
        if (gitcodeSubmitting) return;
        if (submitAbortController) { try { submitAbortController.abort(); } catch (_) {} submitAbortController = null; }
        if (claAbortController) { try { claAbortController.abort(); } catch (_) {} claAbortController = null; }
        closeOverlayModal(gitcodeModal, 'gitcode-submit-modal');
        if (gitcodeModalBody) gitcodeModalBody.innerHTML = '';
        if (gitcodeExistingPrNotice) gitcodeExistingPrNotice.style.display = 'none';
        popupCleanups.forEach(fn => { try { fn(); } catch (_) {} });
        popupCleanups.clear();
        document.removeEventListener('keydown', onModalEsc);
        document.removeEventListener('keydown', gitcodeFocusTrap);
        prevModalEsc = null;
        prevFocusTrap = null;
        if (gitcodeBtn) { gitcodeBtn.disabled = false; gitcodeBtn.removeAttribute('aria-busy'); gitcodeBtn.textContent = gitcodeBtnOriginalText; gitcodeBtn.focus(); }
      };

      const onModalEsc = (event) => { if (!gitcodeModal || !gitcodeModal.isConnected) { document.removeEventListener('keydown', onModalEsc); prevModalEsc = null; return; } if (event.key === 'Escape') { if (document.querySelector('.gitcode-dynamic-popup')) return; closeGitcodeModal(); } };

      if (gitcodeModalClose) {
        gitcodeModalClose.addEventListener('click', closeGitcodeModal);
      }
      const SLUG_RE = /^[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}$/;
      let claUrl = '';

      const buildSubmitFormHtml = (status, claUrl) => {
        const isTeam = Boolean(status.teamInfo && Array.isArray(status.teamInfo.members));
        const members = isTeam ? status.teamInfo.members.filter(m => m.user_id !== state.user?._id) : [];
        const userEmail = state.user?.email || '';
        const slugLabel = isTeam ? '队伍英文标识' : '个人英文标识';
        const slugPlaceholder = isTeam ? '如 op-pioneers' : '如 your-name';
        const slugHint = '用于提交代码创建目录，需保证与别人不重复，否则会冲突。短横线分隔';

        const memberRows = members.map((m, i) => `
          <div class="gitcode-member-row" data-member-index="${i}" data-gitcode-user="${escapeHtml(m.gitcode_username || '')}">
            <div class="gitcode-form-group">
              <label for="gitcode-member-cjuser-${i}" class="gitcode-form-label">CANNJudge 用户</label>
              <input type="text" id="gitcode-member-cjuser-${i}" class="gc-input" value="${escapeHtml(m.nickname || '')}" disabled />
            </div>
            <div class="gitcode-form-group">
              <label for="gitcode-member-name-${i}" class="gitcode-form-label">姓名</label>
              <input type="text" id="gitcode-member-name-${i}" class="gc-input gitcode-member-name" placeholder="姓名" maxlength="100" />
            </div>
            <div class="gitcode-form-group">
              <label for="gitcode-member-email-${i}" class="gitcode-form-label">邮箱</label>
              <input type="email" id="gitcode-member-email-${i}" class="gc-input gitcode-member-email" placeholder="如 xxxx@xxx.com" maxlength="254" />
              <div class="gitcode-hint-mt">请确认该邮箱已签署 CLA，未签署将报错</div>
            </div>
            <div class="gitcode-form-group">
              <label for="gitcode-member-role-${i}" class="gitcode-form-label">分工</label>
              <input type="text" id="gitcode-member-role-${i}" class="gc-input gitcode-member-role" placeholder="如 算子实现" maxlength="100" />
            </div>
          </div>
        `).join('');

        const teamNameVal = isTeam ? (status.teamInfo?.team_name || '') : '';

        return `
          <div class="gitcode-section">
            <div class="gitcode-section-title">个人信息</div>
            <div class="gitcode-section-body">
              <div class="gitcode-form-group">
                <label for="gitcode-cj-user" class="gitcode-form-label">CANNJudge 用户</label>
                <input type="text" id="gitcode-cj-user" class="gc-input" value="${escapeHtml(state.user?.nickname || '')}" disabled />
              </div>
              <div class="gitcode-form-group">
                <label for="gitcode-contact-name" class="gitcode-form-label">提交者姓名</label>
                <input type="text" id="gitcode-contact-name" class="gc-input" placeholder="提交者姓名" value="${escapeHtml(state.user?.nickname || '')}" maxlength="100" />
              </div>
              <div class="gitcode-form-group">
                <label for="gitcode-contact-email" class="gitcode-form-label">提交者邮箱</label>
                <input type="email" id="gitcode-contact-email" class="gc-input" placeholder="如 xxxx@xxx.com" value="${escapeHtml(userEmail)}" maxlength="254" />
                <div class="gitcode-hint-mt">请确认该邮箱已签署 CLA，未签署将报错</div>
              </div>
            </div>
          </div>
          <div class="gitcode-section">
            <div class="gitcode-section-title">提交信息</div>
            <div class="gitcode-section-body">
              <div class="gitcode-form-group">
                <label for="gitcode-identity" class="gitcode-form-label">身份</label>
                <select id="gitcode-identity" class="select is-width-auto">
                  <option value="student">学生</option>
                  <option value="employee">企业员工</option>
                </select>
              </div>
              <div class="gitcode-form-group">
                <label for="gitcode-org-code" id="gitcode-org-code-label" class="gitcode-form-label">学校代码缩写</label>
                <input type="text" id="gitcode-org-code" class="gc-input" placeholder="如 nju" maxlength="64" />
              </div>
              <div class="gitcode-form-group">
                <label for="gitcode-org-full" id="gitcode-org-full-label" class="gitcode-form-label">学校全称</label>
                <input type="text" id="gitcode-org-full" class="gc-input" placeholder="如 南京大学" maxlength="200" />
              </div>
              ${isTeam ? `<div class="gitcode-form-group"><label for="gitcode-team-name" class="gitcode-form-label">队伍名称</label><input type="text" id="gitcode-team-name" class="gc-input" value="${escapeHtml(teamNameVal)}" disabled /></div>` : ''}
              <div class="gitcode-form-group">
                <label for="gitcode-team-slug" class="gitcode-form-label">${escapeHtml(slugLabel)}</label>
                <input type="text" id="gitcode-team-slug" class="gc-input" placeholder="${escapeHtml(slugPlaceholder)}" maxlength="64" />
                <div class="gitcode-hint-mt">${escapeHtml(slugHint)}</div>
              </div>
              <div class="gitcode-form-group">
                <label for="gitcode-impl-description" class="gitcode-form-label">算子实现介绍</label>
                <textarea id="gitcode-impl-description" class="gc-input" rows="3" maxlength="10000" placeholder="如 使用单核实现，UB切分按32B对齐&#10;Tiling策略：totalLength对齐到BLOCK_SIZE的整数倍"></textarea>
              </div>
            </div>
          </div>
          ${members.length > 0 ? `<div class="gitcode-section"><div class="gitcode-section-title">团队成员</div><div class="gitcode-section-body">${memberRows}</div></div>` : ''}
          <div class="gitcode-section">
            <div class="gitcode-section-title"><label for="gitcode-pat">访问令牌</label></div>
            <div class="gitcode-section-body">
              <div class="gitcode-hint is-mb-6"><a href="https://gitcode.com/setting/token-classic" target="_blank" rel="noopener noreferrer" class="gitcode-link">GitCode → 设置 → 访问令牌 → 新建令牌</a>（勾选 write_repository 权限）</div>
              <input type="password" id="gitcode-pat" class="gc-input" placeholder="个人访问令牌" autocomplete="new-password" maxlength="256" />
            </div>
          </div>
          ${claUrl ? `<div class="gitcode-sign-link-row"><a href="${escapeHtml(claUrl)}" target="_blank" rel="noopener noreferrer" class="gitcode-link">前往签署 CLA &rarr;</a></div>` : ''}
          <div id="gitcode-form-error" class="gitcode-form-error" role="alert" aria-live="assertive"></div>
          <div class="gitcode-bottom-bar">
            <button type="button" id="gitcode-check-cla-btn" class="btn gitcode-check-cla-btn">检查 CLA</button>
            <div class="gitcode-bottom-right">
              <button type="button" id="gitcode-cancel-btn" class="btn gitcode-cancel-btn">取消</button>
              <button type="button" id="gitcode-do-submit-btn" class="btn gitcode-do-submit-btn">提交</button>
            </div>
          </div>
        `;
      };

      const showClaResultPopup = (results, allSigned, claUrl) => {
        const rows = (results || []).map(r => {
          const ok = r.signed && r.version_matched;
          const statusText = ok ? '✅ 已签署' : r.signed ? '⚠️ 版本不匹配' : '❌ 未签署';
          return `<div class="gitcode-cla-row">${escapeHtml(r.name || '未知')} (${escapeHtml(r.email)}) <span class="${ok ? 'gitcode-cla-status-ok' : 'gitcode-cla-status-fail'}">${statusText}</span></div>`;
        }).join('');
        const summary = allSigned
          ? `<div class="gitcode-cla-summary-ok">全部已签署 ✅</div>`
          : `<div class="gitcode-cla-summary-fail">存在未签署或版本不匹配成员，请先签署 CLA</div>${claUrl ? `<div class="gitcode-cla-sign-link-wrap"><a href="${escapeHtml(claUrl)}" target="_blank" rel="noopener noreferrer" class="gitcode-link">前往签署 CLA</a></div>` : ''}`;
        const popup = document.createElement('div');
        popup.className = 'modal-mask gitcode-dynamic-popup gitcode-cla-popup';
        popup.innerHTML = `
          <div role="dialog" aria-modal="true" aria-labelledby="gitcode-cla-popup-title" aria-live="polite" class="gitcode-cla-dialog">
            <div class="gitcode-popup-header">
              <h3 id="gitcode-cla-popup-title" class="gitcode-modal-title">CLA 检查结果</h3>
              <button type="button" class="gitcode-popup-close gitcode-close-btn" aria-label="关闭">×</button>
            </div>
            ${summary}
            ${rows}
          </div>
        `;
        document.body.appendChild(popup);
        lockBodyForModal('gitcode-cla-popup');
        const closePopup = () => {
          popup.remove();
          unlockBodyForModal('gitcode-cla-popup');
          document.removeEventListener('keydown', onEsc);
          document.removeEventListener('keydown', tabTrap);
          popupCleanups.delete(closePopup);
          const triggerBtn = document.querySelector('#gitcode-check-cla-btn');
          if (triggerBtn && !triggerBtn.disabled) triggerBtn.focus();
        };
        const onEsc = (event) => { if (event.key === 'Escape') closePopup(); };
        const tabTrap = (e) => {
          if (e.key !== 'Tab') return;
          const focusable = [...new Set(Array.from(popup.querySelectorAll('button:not([disabled]), a[href]:not([tabindex="-1"]), input:not([disabled]):not([type="hidden"])')).filter(el => el.offsetParent !== null))];
          if (focusable.length === 0) return;
          const first = focusable[0], last = focusable[focusable.length - 1];
          if (e.shiftKey) { if (document.activeElement === first || !popup.contains(document.activeElement)) { e.preventDefault(); last.focus(); } }
          else { if (document.activeElement === last || !popup.contains(document.activeElement)) { e.preventDefault(); first.focus(); } }
        };
        const closeBtn = popup.querySelector('.gitcode-popup-close');
        if (closeBtn) closeBtn.addEventListener('click', closePopup);
        popup.addEventListener('click', (event) => { if (event.target === popup) closePopup(); });
        document.addEventListener('keydown', onEsc);
        document.addEventListener('keydown', tabTrap);
        popupCleanups.add(() => document.removeEventListener('keydown', tabTrap));
        popupCleanups.add(closePopup);
        if (closeBtn) closeBtn.focus();
      };

      const showSubmitProgressPopup = () => {
        const popup = document.createElement('div');
        popup.className = 'modal-mask gitcode-dynamic-popup gitcode-progress-popup';
        popup.innerHTML = `
          <div role="dialog" aria-modal="true" aria-labelledby="gitcode-progress-popup-title" class="gitcode-progress-dialog">
            <div class="gitcode-progress-header">
              <h3 id="gitcode-progress-popup-title" class="gitcode-modal-title">提交进度</h3>
              <button type="button" id="gitcode-progress-close" aria-label="关闭" aria-disabled="true" disabled class="gitcode-progress-close-btn">×</button>
            </div>
            <div id="gitcode-progress-log" aria-live="polite" tabindex="-1" class="gitcode-progress-log"></div>
          </div>
        `;
        document.body.appendChild(popup);
        lockBodyForModal('gitcode-progress-popup');
        const progressLogEl = popup.querySelector('#gitcode-progress-log');
        if (progressLogEl) progressLogEl.focus();
        let canClose = false;
        const closeBtn = popup.querySelector('#gitcode-progress-close');
        const closePopup = () => {
          if (!canClose) return;
          if (!popup.isConnected) return;
          popup.remove();
          unlockBodyForModal('gitcode-progress-popup');
          document.removeEventListener('keydown', onEsc);
          document.removeEventListener('keydown', tabTrap);
          popupCleanups.delete(closePopup);
          const submitBtn = document.querySelector('#gitcode-do-submit-btn');
          if (submitBtn && !submitBtn.disabled) submitBtn.focus();
          else if (gitcodeModalClose) gitcodeModalClose.focus();
        };
        const onEsc = (event) => { if (event.key === 'Escape') closePopup(); };
        const tabTrap = (e) => {
          if (e.key !== 'Tab') return;
          const focusable = [...new Set(Array.from(popup.querySelectorAll('button:not([disabled]), a[href]:not([tabindex="-1"])')).filter(el => el.offsetParent !== null))];
          if (focusable.length === 0) return;
          const first = focusable[0], last = focusable[focusable.length - 1];
          if (e.shiftKey) { if (document.activeElement === first || !popup.contains(document.activeElement)) { e.preventDefault(); last.focus(); } }
          else { if (document.activeElement === last || !popup.contains(document.activeElement)) { e.preventDefault(); first.focus(); } }
        };
        if (closeBtn) closeBtn.addEventListener('click', closePopup);
        popup.addEventListener('click', (event) => { if (event.target === popup) closePopup(); });
        document.addEventListener('keydown', onEsc);
        document.addEventListener('keydown', tabTrap);
        popupCleanups.add(() => document.removeEventListener('keydown', onEsc));
        popupCleanups.add(() => document.removeEventListener('keydown', tabTrap));
        popupCleanups.add(closePopup);
        return {
          log: popup.querySelector('#gitcode-progress-log'),
          popup,
          close: closePopup,
          setCloseable: (v) => {
            canClose = v;
            if (closeBtn && closeBtn.isConnected) {
              closeBtn.disabled = !v;
              closeBtn.style.cursor = v ? 'pointer' : 'not-allowed';
              closeBtn.style.opacity = v ? '' : '0.4';
              closeBtn.setAttribute('aria-disabled', v ? 'false' : 'true');
            }
          },
        };
      };

      if (gitcodeBtn) {
        gitcodeBtn.addEventListener('click', async () => {
          if (!state.user) {
            showToast('请先登录', 'error');
            return;
          }
          if (gitcodeBtn.disabled) return;
          gitcodeBtn.disabled = true;
          gitcodeBtn.setAttribute('aria-busy', 'true');
          gitcodeBtnOriginalText = gitcodeBtn.textContent;
          gitcodeBtn.textContent = '加载中…';
          let modalOpened = false;
          try {
            submitAbortController = new AbortController();
            const status = await api(`/api/submissions/problem/${problemObjectId}/gitcode-submit-status`, { signal: submitAbortController.signal });
            if (!gitcodeBtn.isConnected) return;
            submitAbortController = null;
            if (!status.canSubmit) {
              if (status.reasonCode === 'GITCODE_NOT_BOUND') {
                if (gitcodeModalBody) gitcodeModalBody.innerHTML = `<p class="is-text-center">${escapeHtml(status.reason)}</p><div class="is-text-center"><a class="gitcode-bind-link" href="#/me/settings">前往绑定</a></div>`;
                openOverlayModal(gitcodeModal, 'gitcode-submit-modal');
                document.addEventListener('keydown', onModalEsc);
                document.addEventListener('keydown', gitcodeFocusTrap);
                prevModalEsc = onModalEsc;
                prevFocusTrap = gitcodeFocusTrap;
                const bindLink = gitcodeModalBody.querySelector('.gitcode-bind-link');
                if (bindLink) bindLink.addEventListener('click', () => closeGitcodeModal(), true);
                if (gitcodeModalClose) gitcodeModalClose.focus();
                modalOpened = true;
              } else {
                const hint = status.unboundMembers && status.unboundMembers.length > 0 ? '，请联系上述成员前往个人设置页' : '';
                showToast((status.reason || '无法提交') + hint, 'error');
              }
              return;
            }
            if (status.existingPr) {
              if (gitcodeExistingPrNotice) {
                gitcodeExistingPrNotice.style.display = 'block';
                const prUrl = status.existingPr.prUrl || '';
                const safeUrl = /^https?:\/\//.test(prUrl) ? prUrl : '';
                if (safeUrl) {
                  gitcodeExistingPrNotice.innerHTML = `已有 PR <a href="${escapeHtml(safeUrl)}" target="_blank" rel="noopener noreferrer" class="gitcode-link">#${escapeHtml(String(status.existingPr.prNumber))}</a>，本次提交将更新该 PR`;
                } else {
                  gitcodeExistingPrNotice.textContent = `已有 PR #${status.existingPr.prNumber}，本次提交将更新该 PR`;
                }
              }
            }
            const rawClaUrl = status.contestSubmitConfig?.cla_sign_url || '';
            claUrl = /^https?:\/\//.test(rawClaUrl) ? rawClaUrl : '';
            if (gitcodeModalBody) gitcodeModalBody.innerHTML = buildSubmitFormHtml(status, claUrl);
            openOverlayModal(gitcodeModal, 'gitcode-submit-modal');
            document.addEventListener('keydown', onModalEsc);
            document.addEventListener('keydown', gitcodeFocusTrap);
            prevModalEsc = onModalEsc;
            prevFocusTrap = gitcodeFocusTrap;
            if (gitcodeModalClose) gitcodeModalClose.focus();
            modalOpened = true;

            const formErrorEl = document.querySelector('#gitcode-form-error');
            const showFormError = (msg) => {
              if (!formErrorEl || !formErrorEl.isConnected) return;
              formErrorEl.textContent = msg;
              formErrorEl.style.display = msg ? 'block' : 'none';
              if (msg) { formErrorEl.scrollIntoView({ block: 'nearest', behavior: 'smooth' }); }
            };

            // 身份联动标签
            const identitySelect = document.querySelector('#gitcode-identity');
            const orgCodeLabel = document.querySelector('#gitcode-org-code-label');
            const orgFullLabel = document.querySelector('#gitcode-org-full-label');
            const orgCodeInput = document.querySelector('#gitcode-org-code');
            const orgFullInput = document.querySelector('#gitcode-org-full');
            const updateOrgLabels = () => {
              if (!identitySelect) return;
              const isStudent = identitySelect.value === 'student';
              if (orgCodeLabel) orgCodeLabel.textContent = isStudent ? '学校代码缩写' : '公司代码缩写';
              if (orgFullLabel) orgFullLabel.textContent = isStudent ? '学校全称' : '公司全称';
              if (orgCodeInput) orgCodeInput.placeholder = isStudent ? '如 nju' : '如 huawei';
              if (orgFullInput) orgFullInput.placeholder = isStudent ? '如 南京大学' : '如 华为技术有限公司';
            };
            if (identitySelect) {
              identitySelect.addEventListener('change', updateOrgLabels);
              updateOrgLabels();
            }

            // 从 localStorage 恢复
            try {
              const saved = JSON.parse(localStorage.getItem('gitcode_submit_identity_info') || '{}');
              if (typeof saved !== 'object' || saved === null) throw new Error('invalid');
              const currentIsTeam = Boolean(status.teamInfo && Array.isArray(status.teamInfo.members));
              if (saved.identity === 'student' || saved.identity === 'employee') { const el = document.querySelector('#gitcode-identity'); if (el) el.value = saved.identity; }
              if (typeof saved.orgCode === 'string') { const el = document.querySelector('#gitcode-org-code'); if (el) el.value = saved.orgCode; }
              if (typeof saved.orgFull === 'string') { const el = document.querySelector('#gitcode-org-full'); if (el) el.value = saved.orgFull; }
              if (typeof saved.teamSlug === 'string' && saved.isTeam === currentIsTeam) { const el = document.querySelector('#gitcode-team-slug'); if (el) el.value = saved.teamSlug; }
              if ((saved.identity === 'student' || saved.identity === 'employee') && identitySelect) updateOrgLabels();
            } catch (_) {}

            // CLA 检查
            let claPassed = false;
            let claCheckRequestId = 0;
            const claBtn = document.querySelector('#gitcode-check-cla-btn');
            const submitBtn = document.querySelector('#gitcode-do-submit-btn');

            const resetClaPassed = () => {
              claPassed = false;
              claCheckRequestId++;
            };
            const contactEmailEl = document.querySelector('#gitcode-contact-email');
            if (contactEmailEl) contactEmailEl.addEventListener('input', resetClaPassed);
            document.querySelectorAll('.gitcode-member-email').forEach(el => el.addEventListener('input', resetClaPassed));

            if (claBtn) {
              claBtn.addEventListener('click', async () => {
                showFormError('');
                const submitterName = document.querySelector('#gitcode-contact-name')?.value.trim() || '';
                const submitterEmail = document.querySelector('#gitcode-contact-email')?.value.trim() || '';
                if (!submitterEmail) { showFormError('请先填写提交者邮箱'); return; }
                if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(submitterEmail)) { showFormError('提交者邮箱格式不正确'); return; }

                const emails = [{ name: submitterName, email: submitterEmail }];
                const memberEls = document.querySelectorAll('.gitcode-member-row');
                let hasEmpty = false;
                memberEls.forEach(el => {
                  const name = el.querySelector('.gitcode-member-name')?.value.trim() || '';
                  const email = el.querySelector('.gitcode-member-email')?.value.trim() || '';
                  if (!name || !email) hasEmpty = true;
                  else if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) hasEmpty = true;
                  else emails.push({ name, email });
                });
                if (hasEmpty) { showFormError('请先填写所有团队成员的姓名和有效邮箱'); return; }

                const _emailSet = new Set();
                const _dupEmails = [];
                for (const e of emails) {
                  const lower = e.email.toLowerCase();
                  if (_emailSet.has(lower)) _dupEmails.push(lower);
                  else _emailSet.add(lower);
                }
                if (_dupEmails.length > 0) { showFormError('存在重复邮箱: ' + _dupEmails.join(', ')); return; }

                claBtn.disabled = true;
                claBtn.textContent = '检查中…';
                const requestId = ++claCheckRequestId;
                if (claAbortController) { try { claAbortController.abort(); } catch (_) {} }
                claAbortController = new AbortController();
                try {
                  const claStatus = await api('/api/submissions/check-cla', { method: 'POST', data: { problemId: problemObjectId, emails: emails.map(e => e.email) }, signal: claAbortController.signal });
                  if (requestId !== claCheckRequestId) return;
                  if (claStatus.unavailable) {
                    resetClaPassed();
                    showToast('CLA 服务暂不可用，请稍后重试', 'error');
                    return;
                  }
                  const results = emails.map((e) => {
                    const r = claStatus.results?.find(r => r.email === e.email);
                    return {
                      name: e.name,
                      email: e.email,
                      signed: r?.signed ?? false,
                      version_matched: r?.version_matched ?? false,
                    };
                  });
                  const allSigned = results.every(r => r.signed && r.version_matched);
                  claPassed = allSigned;

                  showClaResultPopup(results, allSigned, claUrl);
                } catch (e) {
                  if (e?.name === 'AbortError') return;
                  claPassed = false;
                  showToast(e?.message || 'CLA 检查失败，请稍后重试', 'error');
                } finally {
                  if (claBtn) { claBtn.disabled = false; claBtn.textContent = '检查 CLA'; }
                }
              });
            }

            if (submitBtn) {
              submitBtn.addEventListener('click', async () => {
                if (!claPassed) { showFormError('请先检查 CLA'); return; }
                showFormError('');

                const contactName = document.querySelector('#gitcode-contact-name')?.value.trim() || '';
                const contactEmail = document.querySelector('#gitcode-contact-email')?.value.trim() || '';
                const identity = document.querySelector('#gitcode-identity')?.value || '';
                const orgCode = document.querySelector('#gitcode-org-code')?.value.trim() || '';
                const orgFull = document.querySelector('#gitcode-org-full')?.value.trim() || '';
                const teamSlug = document.querySelector('#gitcode-team-slug')?.value.trim() || '';
                const implDescription = document.querySelector('#gitcode-impl-description')?.value.trim() || '';
                const pat = document.querySelector('#gitcode-pat')?.value.trim() || '';
                const isTeam = Boolean(status.teamInfo && Array.isArray(status.teamInfo.members));
                const teamName = isTeam
                  ? (document.querySelector('#gitcode-team-name')?.value.trim() || orgFull)
                  : orgFull;

                if (!contactName) { showFormError('请填写提交者姓名'); return; }
                if (!contactEmail) { showFormError('请填写提交者邮箱'); return; }
                if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(contactEmail)) { showFormError('提交者邮箱格式不正确'); return; }
                if (!orgFull) { showFormError('请填写单位全称'); return; }
                if (!SLUG_RE.test(orgCode)) { showFormError('单位代码格式不合法'); return; }
                if (!SLUG_RE.test(teamSlug)) { showFormError(isTeam ? '队伍短名格式不合法' : '个人标识格式不合法'); return; }
                if (!pat) { showFormError('请输入 PAT'); return; }

                const memberEls = document.querySelectorAll('.gitcode-member-row');
                for (const el of memberEls) {
                  const mName = el.querySelector('.gitcode-member-name')?.value.trim() || '';
                  const mEmail = el.querySelector('.gitcode-member-email')?.value.trim() || '';
                  if (!mName || !mEmail) { showFormError('请填写所有团队成员的姓名和邮箱'); return; }
                  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(mEmail)) { showFormError('团队成员邮箱格式不正确'); return; }
                }

                {
                  const _allEmails = [contactEmail.toLowerCase()];
                  const _dupSet = new Set();
                  for (const el of memberEls) {
                    const mEmail = (el.querySelector('.gitcode-member-email')?.value.trim() || '').toLowerCase();
                    if (_allEmails.includes(mEmail)) _dupSet.add(mEmail);
                    else _allEmails.push(mEmail);
                  }
                  if (_dupSet.size > 0) { showFormError('存在重复邮箱: ' + [..._dupSet].join(', ')); return; }
                }

                const members = Array.from(memberEls).map(el => ({
                  name: el.querySelector('.gitcode-member-name')?.value.trim() || '',
                  gitcodeUser: el.dataset.gitcodeUser || '',
                  email: el.querySelector('.gitcode-member-email')?.value.trim() || '',
                  role: el.querySelector('.gitcode-member-role')?.value.trim() || '成员',
                }));

                const teamInfo = {
                  identity,
                  orgCode,
                  orgFull,
                  teamSlug,
                  teamName,
                  contactName,
                  contactEmail,
                  members: [{ name: contactName, gitcodeUser: status.gitcodeUsername || '', email: contactEmail, role: '提交者' }, ...members],
                  implDescription
                };

                submitBtn.disabled = true;
                submitBtn.textContent = '正在提交…';

                let progress;
                let logEl;
                const addLogLine = (text, cls, isHtml = false) => {
                  if (!logEl || !logEl.isConnected) return;
                  const line = document.createElement('div');
                  line.className = `gitcode-log-line${cls === 'ok' ? ' gitcode-log-line-ok' : cls === 'err' ? ' gitcode-log-line-err' : cls === 'dim' ? ' gitcode-log-line-dim' : ''}`;
                  if (isHtml) line.innerHTML = text;
                  else line.textContent = text;
                  logEl.appendChild(line);
                  const nearBottom = logEl.scrollHeight - logEl.scrollTop - logEl.clientHeight < 60;
                  if (nearBottom) logEl.scrollTop = logEl.scrollHeight;
                };

                let submitSuccess = false;
                try {
                  gitcodeSubmitting = true;
                  if (gitcodeModalClose) { gitcodeModalClose.setAttribute('aria-disabled', 'true'); gitcodeModalClose.disabled = true; gitcodeModalClose.style.opacity = '0.4'; gitcodeModalClose.style.cursor = 'not-allowed'; }
                  const cancelBtnEl = document.querySelector('#gitcode-cancel-btn');
                  if (cancelBtnEl) { cancelBtnEl.disabled = true; cancelBtnEl.setAttribute('aria-disabled', 'true'); }
                  popupCleanups.forEach(fn => { try { fn(); } catch (_) {} });
                  popupCleanups.clear();
                  progress = showSubmitProgressPopup();
                  logEl = progress.log;
                  addLogLine('正在提交到 GitCode，请稍候…', 'dim');

                  submitAbortController = new AbortController();
                  const result = await api('/api/submissions/submit-to-gitcode', {
                    method: 'POST',
                    data: { problemId: problemObjectId, gitcodeToken: pat, teamInfo },
                    signal: submitAbortController.signal
                  });

                  const savedIdentity = { identity, orgCode, orgFull, teamSlug, teamName, isTeam };
                  try { localStorage.setItem('gitcode_submit_identity_info', JSON.stringify(savedIdentity)); } catch (_) {}

                  addLogLine('✅ 提交完成', 'ok');
                  if (result.warning) addLogLine(result.warning, 'dim');
                  if (result.prUrl && /^https?:\/\//.test(result.prUrl)) {
                    addLogLine(`PR #${escapeHtml(String(result.prNumber))}: <a href="${escapeHtml(result.prUrl)}" target="_blank" rel="noopener noreferrer" class="gitcode-link">${escapeHtml(result.prUrl)}</a>`, 'ok', true);
                    const btnRow = document.createElement('div');
                    btnRow.className = 'gitcode-log-btn-row';
                    btnRow.innerHTML = `<a href="${escapeHtml(result.prUrl)}" target="_blank" rel="noopener noreferrer" class="btn primary">查看 PR</a>`;
                    logEl.appendChild(btnRow);
                    logEl.scrollTop = logEl.scrollHeight;
                    const prLink = btnRow.querySelector('a');
                    if (prLink) prLink.focus();
                  }
                  if (progress) progress.setCloseable(true);
                  submitSuccess = true;
                  submitBtn.disabled = true;
                  submitBtn.textContent = '已提交';
                } catch (e) {
                  const errMsg = e?.message || '提交失败';
                  addLogLine(`❌ ${errMsg}`, 'err');
                  if (progress) progress.setCloseable(true);
                } finally {
                  gitcodeSubmitting = false;
                  if (gitcodeModalClose) { gitcodeModalClose.removeAttribute('aria-disabled'); gitcodeModalClose.disabled = false; gitcodeModalClose.style.opacity = ''; gitcodeModalClose.style.cursor = ''; }
                  const cancelBtnEl2 = document.querySelector('#gitcode-cancel-btn');
                  if (cancelBtnEl2) { cancelBtnEl2.disabled = false; cancelBtnEl2.removeAttribute('aria-disabled'); }
                  if (!submitSuccess) {
                    submitBtn.disabled = false;
                    submitBtn.textContent = '提交';
                  }
                }
              });
            }

            const cancelBtn = document.querySelector('#gitcode-cancel-btn');
            if (cancelBtn) cancelBtn.addEventListener('click', closeGitcodeModal);
          } catch (e) {
            if (e?.name === 'AbortError') return;
            showToast(e?.message || '获取提交状态失败', 'error');
          } finally {
            gitcodeBtn.removeAttribute('aria-busy');
            gitcodeBtn.textContent = gitcodeBtnOriginalText;
            if (!modalOpened) {
              gitcodeBtn.disabled = false;
            }
          }
        });
      }
      return cleanupPage;
    }
  };
}

  return {
    renderProblemDetail
  };
}
