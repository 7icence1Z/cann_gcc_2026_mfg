import { soleAdminBlockedHint } from '../../core/shared.js';

export function createMeGroupPages(deps) {
  const {
    app,
    state,
    navTo,
    rerenderApp,
    compact,
    tokenMatchesEntity,
    tokenMatchesEntityStrict,
    preferredToken,
    groupPath,
    groupContestScopedPath,
    groupProblemScopedPath,
    hashPath,
    escapeHtml,
    fmtDate,
    clearUser,
    profileAvatar,
    groupMembership,
    isGroupManagerLocal,
    isWebsiteAdminLocal,
    normalizeObjectIdToken,
    ensureCurrentUserObjectId,
    ensureAuthedUserPage,
    listGroupContests,
    api,
    showToast,
    clearGroupCache,
    getUsersByObjectId,
    detectContestStatus,
    contestProblemMetricLabel,
    meProfileShell,
    bindMeProfileShell,
    mePager,
    formatInt,
    settle,
    failedBlock,
    listMyGroups,
    getMeOverview
  } = deps;

  // [性能] 有并发上限的 map（保持结果顺序），避免小组赛事多时一次性打爆接口（评审 C-A5/V6）
  async function mapLimit(items, limit, fn) {
    const results = new Array(items.length);
    let cursor = 0;
    const workers = Array.from({ length: Math.min(Math.max(1, limit), items.length) }, async () => {
      while (cursor < items.length) {
        const index = cursor;
        cursor += 1;
        results[index] = await fn(items[index]);
      }
    });
    await Promise.all(workers);
    return results;
  }

/**
 * 「我的小组」页签：以卡片列出全部已加入小组（分页），点击进入小组详情页签。
 * 旧实现无 ?group 参数时会自动回落到第一个小组的详情，导致「小组显示不全」。
 */
async function renderMyGroupCards(ctx) {
  const page = Math.max(1, Math.floor(Number(ctx?.query?.gpPage) || 1));
  const size = 9;
  // 服务端分页：只取当前页 9 个组，成员数/我的权限/题目计数都在同一个响应里，
  // 不再「拉全站小组 + 前端过滤 + 每卡一次 /counts」。
  // 评审 B2/D1：失败与空数据分开，失败给重试入口
  const [overviewResult, payloadResult] = await Promise.all([
    getMeOverview(),
    settle(api('/api/me/groups', { query: { page, size } }))
  ]);
  const overview = overviewResult.ok ? overviewResult.data : null;
  const payload = payloadResult.ok ? payloadResult.data : null;

  const rows = Array.isArray(payload?.items) ? payload.items : [];
  const total = Number(payload?.total || 0);

  const cards =
    !payloadResult.ok || (payload?.degraded === true && !total)
      ? failedBlock()
      : rows.length
      ? rows
          .map((group) => {
            const counts = group.counts || {};
            const memberCount = Number(group.memberCount || 0);
            // myPrivilege：0 管理员 / 1 助教 / 2 普通成员；null = 数据缺失（评审 B5）。
            // 防御方向：未知应判为「非管理」——Number(null)===0 会把缺失数据误标成「我管理的」
            const managed = isWebsiteAdminLocal()
              || (group.myPrivilege != null && Number(group.myPrivilege) <= 1);
            const token = preferredToken({ ID: group.ID, _id: group.groupId }, group.groupId);
            return `<article class="pf-camp">
            <div class="pf-camp-head">
              <img class="pf-camp-avatar" src="${escapeHtml(profileAvatar({ ID: group.ID || group.groupId }))}" alt="" />
              <a class="pf-camp-title" href="${hashPath('/me/groups', { group: token })}" title="${escapeHtml(
                group.title || group.name
              )}">${escapeHtml(group.title || group.name)}</a>
              <span class="pf-tag ${managed ? 'indigo' : 'gray'}">${managed ? '我管理的' : '我参与的'}</span>
            </div>
            <p class="pf-camp-desc">${escapeHtml(group.desc || '集结算力先锋，解密宇宙，加速未来！')}</p>
            <div class="pf-camp-meta">
              <span>${escapeHtml(formatInt(memberCount))} 名成员</span>
              <span>${group.countsDegraded ? '—' : escapeHtml(formatInt(counts.problem_count ?? 0)) + ' 题'}</span>
              <span>${group.countsDegraded ? '—' : escapeHtml(formatInt(counts.event_count ?? 0)) + ' 赛事'}</span>
              <span>${group.countsDegraded ? '—' : escapeHtml(formatInt(counts.problemset_count ?? 0)) + ' 题单'}</span>
            </div>
          </article>`;
          })
          .join('')
      : `<div class="pf-empty pf-empty-block">${Number(payload?.total || 0) > 0 ? '本页没有数据，请返回上一页' : `你还没有加入任何小组，去 <a href="${hashPath('/groups')}">小组空间</a> 看看吧`}</div>`;

  const content = `<section class="pf-card pf-block">
    <div class="pf-block-head">
      <h3>我的小组</h3>
      <span class="pf-block-meta">我加入的小组，点击进入</span>
    </div>
    <div class="pf-camp-list">${cards}</div>
    ${payloadResult.ok ? mePager({ total, page: payload?.page ?? page, size, unit: '个' }, '/me/groups', 'gp') : ''}
  </section>`;

  return {
    html: meProfileShell(content, 'groups', { overview }),
    bind() {
      bindMeProfileShell();
      (app || document).querySelectorAll('[data-action="me-retry"]').forEach((button) => {
        button.addEventListener('click', () => rerenderApp());
      });
    }
  };
}

async function renderMeGroups(ctx) {
  const auth = ensureAuthedUserPage();
  if (auth) return auth;

  // 无 group 参数 → 小组卡片总览（解决此前只显示第一个小组的「显示不全」问题）
  if (!String(ctx?.query?.group || '').trim()) {
    return renderMyGroupCards(ctx);
  }

  const tabRaw = String(ctx?.query?.tab || 'contests');
  const tab = ['contests', 'problems'].includes(tabRaw) ? tabRaw : 'contests';
  const myGroups = await listMyGroups();
  const groupTokenOf = (group) => String(group?._id || group?.id || '').trim();
  const requestedGroupToken = String(ctx?.query?.group || '').trim();
  const fallbackGroupToken = groupTokenOf(myGroups[0]);
  const selectedGroup = myGroups.find((group) => {
    const token = groupTokenOf(group);
    if (requestedGroupToken && token && token === requestedGroupToken) return true;
    if (requestedGroupToken && tokenMatchesEntityStrict(requestedGroupToken, group)) return true;
    if (requestedGroupToken && tokenMatchesEntity(requestedGroupToken, group)) return true;
    if (!requestedGroupToken && fallbackGroupToken && token === fallbackGroupToken) return true;
    return false;
  }) || myGroups[0] || null;
  const selectedGroupObjectId = groupTokenOf(selectedGroup);
  const selectedGroupRouteToken = selectedGroup
    ? preferredToken(selectedGroup, selectedGroupObjectId || requestedGroupToken || fallbackGroupToken)
    : '';
  const selectedGroupId = selectedGroupRouteToken || requestedGroupToken || fallbackGroupToken;
  const tabLink = (nextTab) =>
    hashPath(
      '/me/groups',
      compact({
        group: selectedGroupId || undefined,
        tab: nextTab
      })
    );
  const allContests = selectedGroupObjectId ? await listGroupContests(selectedGroupObjectId).catch(() => []) : [];
  const problemSets = allContests.filter((contest) => Boolean(contest?.ongoing));
  const eventContests = allContests.filter((contest) => !Boolean(contest?.ongoing));

  const contestSummaryMap = new Map();
  const contestProblemMap = new Map();
  await mapLimit(allContests, 4, async (contest) => {
      const [summary, problems] = await Promise.all([
        api(`/api/submissions/contest/${contest._id}/stats`, {
          query: { group: 'summary' }
        }).catch(() => ({ problemCount: contest.problems?.length || 0, participantCount: 0, submissionCount: 0 })),
        api(`/api/problems/contest/${contest._id}`, {
          query: {}
        }).catch(() => [])
      ]);
      contestSummaryMap.set(String(contest._id), summary);
      contestProblemMap.set(String(contest._id), problems);
  });

  const userSubmissionState = new Map();
  const problemRefs = [...contestProblemMap.entries()].flatMap(([contestId, problems]) =>
    problems.map(problem => ({ contestId, problemId: String(problem._id) })));
  const batches = [];
  for (let i = 0; i < problemRefs.length; i += 50) batches.push(problemRefs.slice(i, i + 50));
  let progressFailed = false;
  await mapLimit(batches, 4, async batch => {
    const progress = await api(`/api/submissions/user/${state.user._id}/problem-progress`, {
      query: { problemIds: batch.map(item => item.problemId).join(','), history: 1 }
    }).catch(() => { progressFailed = true; return {}; });
    batch.forEach(({ contestId, problemId }) => userSubmissionState.set(`${contestId}:${problemId}`, {
      tried: Boolean(progress[problemId]?.length),
      solved: progress[problemId]?.some(item => /^(pass|passed|accepted|ac|success|ok)$/i.test(item.status)) || false
    }));
  });
  if (progressFailed) showToast('部分做题进度加载失败，请刷新重试', 'error');

  // 仅拉取当前所选小组的权威题目数，避免为个人中心触发“全部可见小组”的全量聚合
  const selectedGroupCounts = selectedGroupObjectId
    ? await api(`/api/groups/${selectedGroupObjectId}/counts`).catch(() => null)
    : null;
  const totalSummary = allContests.reduce(
    (acc, contest) => {
      const summary = contestSummaryMap.get(String(contest._id)) || {};
      acc.participantCount += Number(summary.participantCount || 0);
      acc.submissionCount += Number(summary.submissionCount || 0);
      return acc;
    },
    {
      // 计数接口失败时回退到已拉取的赛事汇总，避免误显示 0
      problemCount: selectedGroupCounts
        ? Number(selectedGroupCounts.problem_count ?? 0)
        : allContests.reduce((sum, contest) => sum + Number((contestSummaryMap.get(String(contest._id)) || {}).problemCount || contest?.problemCount || contest?.problems?.length || 0), 0),
      participantCount: 0,
      submissionCount: 0
    }
  );
  // 指标“未知”才显示 —：题数按权威 /counts 是否成功判定；人答题/次提交按是否有赛事判定
  const hasContestData = allContests.length > 0;
  const problemDisplay = selectedGroupCounts ? Number(selectedGroupCounts.problem_count ?? 0) : '—';
  const participantDisplay = hasContestData ? totalSummary.participantCount : '—';
  const submissionDisplay = hasContestData ? totalSummary.submissionCount : '—';
  const withUnit = (value, unit) => (value === '—' ? '—' : `${value} ${unit}`);

  const managerMember = Array.isArray(selectedGroup?.users)
    ? selectedGroup.users.find((item) => Number(item?.privilege) === 0)
    : null;
  const managerMemberUserId = normalizeObjectIdToken(managerMember?.user_id ?? managerMember?.userId);
  // [性能] 后端已下发 manager_platform_nickname（详情/列表两路都有），仅在其缺失
  // （旧后端窗口期）时才回退逐个拉取用户信息
  const managerPlatformNickname = String(selectedGroup?.manager_platform_nickname || '').trim();
  const managerUserMap = (!managerPlatformNickname && managerMemberUserId)
    ? await getUsersByObjectId([managerMemberUserId])
    : new Map();
  const managerUser = managerMemberUserId ? managerUserMap.get(managerMemberUserId) : null;
  // [口径统一] 管理员对外展示位使用平台昵称（与小组概览页一致）：
  // manager_platform_nickname 优先，缺失时回退用户信息/创建者昵称
  // [隐私口径] 不使用 email 回退（与后端 listGroups 的"避免公开暴露邮箱"口径一致）
  const managerName =
    [managerPlatformNickname, managerUser?.nickname, selectedGroup?.creator_nickname]
      .map((value) => String(value || '').trim())
      .find(Boolean) || '-';
  // [可供性对齐] 唯一管理员预检前置到渲染（与概览页同款 aria-disabled 置灰按钮），
  // 点击拦截仅作兜底（后端 409 仍是权威）
  const previewUsers = Array.isArray(selectedGroup?.users) ? selectedGroup.users : [];
  const previewAdmins = previewUsers.filter((u) => Number(u?.privilege) === 0);
  const isSoleAdminPreview = !selectedGroup?.is_public
    && previewAdmins.length === 1
    && state.user
    && String(previewAdmins[0]?.user_id) === String(state.user._id);
  const soleAdminHintPreview = soleAdminBlockedHint(previewUsers.length);

  const fmtMinute = (value) => {
    const text = fmtDate(value);
    return text === '-' ? '-' : text.slice(0, 16);
  };
  const statusMeta = (status) => {
    if (status === 'upcoming') return { text: '即将举办', cls: 'upcoming' };
    if (status === 'active' || status === 'ongoing') return { text: '进行中', cls: 'active' };
    return { text: '已结束', cls: 'ended' };
  };
  const renderContestCards = (rows, kind) =>
    rows
      .map((contest) => {
        const status = detectContestStatus(contest);
        const meta = statusMeta(status);
        const summary = contestSummaryMap.get(String(contest._id)) || {};
        const canPreviewBeforeStart = Boolean(isWebsiteAdminLocal() || isGroupManagerLocal(selectedGroup));
        const problemMetric = contestProblemMetricLabel(contest, summary, { canPreviewBeforeStart });
        const problems = contestProblemMap.get(String(contest._id)) || [];
        const solved = [];
        const unsolved = [];
        problems.forEach((problem) => {
          const problemState = userSubmissionState.get(`${contest._id}:${problem._id}`) || {
            tried: false,
            solved: false
          };
          if (problemState.solved) {
            solved.push(problem);
          } else if (problemState.tried) {
            unsolved.push(problem);
          }
        });
        const detailHref = kind === 'problems'
          ? hashPath(
              `${groupPath(selectedGroup)}/problems`,
              compact({
                contest: preferredToken(contest, contest._id)
              })
            )
          : hashPath(groupContestScopedPath(selectedGroup, contest));
        return `<article class="me-mygroup-contest-card">
          <div class="me-mygroup-contest-top">
            <span class="me-home-contest-status ${meta.cls}">${meta.text}</span>
            <div class="me-home-contest-metrics">
              <span><i class="metric-icon i-problem"></i>${problemMetric}</span>
              <span><i class="metric-icon i-member"></i>${Number(summary.participantCount || 0)} 人答题</span>
              <span><i class="metric-icon i-submit"></i>${Number(summary.submissionCount || 0)} 次提交</span>
            </div>
          </div>
          <h4>${escapeHtml(contest.title || contest.name)}</h4>
          <p>${escapeHtml(contest.desc || '')}</p>
          <div class="me-home-contest-divider"></div>
          <div class="me-home-contest-bottom">
            <div><span>开始时间</span><strong>${fmtMinute(contest.start_time)}</strong></div>
            <div><span>结束时间</span><strong>${fmtMinute(contest.end_time)}</strong></div>
            <div><span>举办组织</span><strong>${escapeHtml(selectedGroup?.title || selectedGroup?.name || 'group_name')}</strong></div>
            <a class="btn small" href="${detailHref}">${kind === 'problems' ? '查看题单' : '查看详情'}</a>
          </div>
          <div class="me-mygroup-solved-line">已解决的问题（${solved.length}个）：${
            solved
              .map((problem) => `<a href="${hashPath(groupProblemScopedPath(selectedGroup, contest, problem, 'content'))}">${escapeHtml(
                  problem.title || problem.name
                )}</a>`)
              .join(' ') || '<span class="muted">暂无</span>'
          }</div>
          <div class="me-mygroup-solved-line">尝试但未解决的问题（${unsolved.length}个）：${
            unsolved
              .map((problem) => `<a href="${hashPath(groupProblemScopedPath(selectedGroup, contest, problem, 'content'))}">${escapeHtml(
                  problem.title || problem.name
                )}</a>`)
              .join(' ') || '<span class="muted">暂无</span>'
          }</div>
        </article>`;
      })
      .join('') || `<div class="empty">当前小组暂无${kind === 'problems' ? '题单' : '赛事'}</div>`;

  const overviewResult = await getMeOverview();
  const overview = overviewResult.ok ? overviewResult.data : null;

  const html = meProfileShell(
    `<div class="pf-subnav"><a href="${hashPath('/me/groups')}">‹ 返回我的小组</a></div>
    <section class="card section me-mygroup-summary-card">
      ${
        selectedGroup
          ? `<div class="me-mygroup-head">
          <div class="me-mygroup-head-main">
            <img src="${escapeHtml(profileAvatar({ ID: selectedGroup.ID || selectedGroup._id }))}" alt="group" />
            <div class="copy">
              <div class="title">${escapeHtml(selectedGroup.title || selectedGroup.name)}</div>
              <div class="desc">${escapeHtml(selectedGroup.desc || '集结算力先锋，解密宇宙，加速未来！')}</div>
              <div class="meta">管理员：${escapeHtml(
                managerName
              )} ｜ 加入时间：${fmtDate(groupMembership(selectedGroup, state.user._id)?.join_time || new Date(), true)}</div>
            </div>
          </div>
          <div class="me-mygroup-head-side">
            <div class="me-mygroup-head-metrics">
              <span><i class="metric-icon i-problem"></i>${withUnit(problemDisplay, '题')}</span>
              <span><i class="metric-icon i-member"></i>${withUnit(participantDisplay, '人答题')}</span>
              <span><i class="metric-icon i-submit"></i>${withUnit(submissionDisplay, '次提交')}</span>
            </div>
            <div class="buttons">
            <a class="btn primary" href="${hashPath(groupPath(selectedGroup))}">前往小组</a>
            ${isSoleAdminPreview
              ? `<button type="button" class="btn" aria-disabled="true" data-action="leave-my-group-blocked" data-group-id="${selectedGroupObjectId}" title="${escapeHtml(soleAdminHintPreview)}">退出小组</button>`
              : `<button type="button" class="btn" data-action="leave-my-group" data-group-id="${selectedGroupObjectId}">退出小组</button>`}
            </div>
          </div>
        </div>`
          : '<div class="empty">你还没有加入任何小组</div>'
      }
    </section>

    <section class="card section me-mygroup-main-card">
      <h3 class="pf-sr-only">小组赛事</h3>
      <div class="me-mygroup-tabs">
        <a href="${tabLink('contests')}" class="${tab === 'contests' ? 'active' : ''}"${tab === 'contests' ? ' aria-current="page"' : ''}>赛事</a>
        <a href="${tabLink('problems')}" class="${tab === 'problems' ? 'active' : ''}"${tab === 'problems' ? ' aria-current="page"' : ''}>题单</a>
      </div>
      ${
        tab === 'problems'
          ? `<div class="me-mygroup-contest-list">${renderContestCards(problemSets, 'problems')}</div>`
          : `<div class="me-mygroup-contest-list">${renderContestCards(eventContests, 'contests')}</div>`
      }
    </section>`,
    'groups',
    { groups: myGroups, groupId: selectedGroupObjectId, overview }
  );

  return {
    html,
    bind() {
      bindMeProfileShell();

      const leaveBlockedBtn = app.querySelector('[data-action="leave-my-group-blocked"]');
      if (leaveBlockedBtn) {
        leaveBlockedBtn.addEventListener('click', (event) => {
          event.preventDefault();
          showToast(soleAdminHintPreview, 'warning', 8000);
        });
      }
      const leaveBtn = app.querySelector('[data-action="leave-my-group"]');
      if (!leaveBtn) return;
      leaveBtn.addEventListener('click', async () => {
        // [口径对齐] 与小组概览页的退出处理一致：唯一管理员预检 + allow_join 提示 +
        // 连点禁用 + 成功后清组缓存（否则返回小组页仍显示已加入、再次退出报错）
        const leaveGroupId = String(leaveBtn.dataset.groupId || '');
        const memberUsers = Array.isArray(selectedGroup?.users) ? selectedGroup.users : [];
        const adminMembers = memberUsers.filter((u) => Number(u?.privilege) === 0);
        const isSoleAdmin = !selectedGroup?.is_public
          && adminMembers.length === 1
          && state.user
          && String(adminMembers[0]?.user_id) === String(state.user._id);
        if (isSoleAdmin) {
          // [文案对齐] 与后端 soleAdminBlockedMessage/group.js 同款双变体：
          // 单成员死局（无对象可移交）给出可操作指引
          showToast(soleAdminBlockedHint(memberUsers.length), 'warning', 8000);
          return;
        }
        const rejoinHint = selectedGroup?.allow_join === false
          ? '退出后需管理员邀请才能重新加入。'
          : '退出后可随时重新加入。';
        if (!confirm(`确认退出该小组？${rejoinHint}`)) return;
        leaveBtn.disabled = true;
        try {
          const operatorId = await ensureCurrentUserObjectId(api);
          if (!operatorId) {
            leaveBtn.disabled = false;
            showToast('登录信息失效，请重新登录', 'error');
            clearUser();
            navTo('/auth/login');
            return;
          }
          await api(`/api/groups/${leaveGroupId}/users/${operatorId}`, {
            method: 'DELETE',
            query: {}
          });
          showToast('已退出小组');
          if (leaveGroupId) { try { clearGroupCache(leaveGroupId); } catch (e) { console.warn('[me/groups] clearGroupCache failed', e); } }
          rerenderApp();
        } catch (error) {
          leaveBtn.disabled = false;
          showToast(error.message || '退出失败', 'error');
        }
      });
    }
  };
}

  return {
    renderMeGroups
  };
}
