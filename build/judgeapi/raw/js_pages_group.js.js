import foundation from '../foundation.js';
import { rankIdentity, renderRankIdentityCell, soleAdminBlockedHint } from '../core/shared.js';
import { createFocusTrap } from '../ui/shared.js';
import { maybeShowContestDeadlineRemind } from '../services/contest-deadline-remind.js';
import { resolveContestAwardListTab } from '../services/contest-award-list.js';
import { createContestSubmissionsTab } from './contest-submissions.js';

export function createGroupPages(extraDeps = {}) {
  const deps = { ...foundation, ...extraDeps };
  const {
    app,
    state,
    renderProblemListTitle,
    navTo,
    rerenderApp,
    compact,
    sortProblemsLexicographically,
    preferredToken,
    preferredProblemToken,
    clearGroupCache,
    groupPath,
    groupContestScopedPath,
    groupProblemScopedPath,
    groupAdminPath,
    hashPath,
    assetPath,
    escapeHtml,
    fmtDate,
    fmtScore,
    clearUser,
    shellDefault,
    profileAvatar,
    pagination,
    groupMembership,
    isGroupManagerLocal,
    isGroupAdminLocal,
    isWebsiteAdminLocal,
    ensureCurrentUserObjectId,
    listGroupContests,
    groupFrontShell,
    renderFrontPager,
    api,
    getContestStats,
    clearContestStatsCache,
    openOverlayModal,
    closeOverlayModal,
    isOverlayOpen,
    isBlockingErrorModalOpen,
    openStatusChip,
    problemSubmissionPath,
    normalizeDateInputValue,
    focusWithoutScroll,
    showToast,
    mustLogin,
    getGroup,
    getContest,
    detectContestStatus,
    isRankingFrozen,
    isRankingHidden,
    rankingViewMaskStatus,
    problemStatusMeta,
    contestProblemMetricLabel,
    contestSignupButtonMeta,
    applySignupRefresh,
    renderContestSignupButton,
    normalizeLinkTokenInput,
    isValidUrlToken,
    renderProblemDescriptionMarkdown,
    bindMathTypeset
  } = deps;

  // 提交记录页签共享模块（小组赛事/题单详情用，产品决策：仅管理角色可见）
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
async function renderGroups(ctx) {
  let groupsLoadError = false;
  let tagsLoadError = false;
  const [groupsResp, tagsResp] = await Promise.all([
    api('/api/groups', { query: { withCounts: 1 } }).catch((err) => {
      if (err?.status === 401) { navTo('/auth/login', { returnUrl: location.hash.slice(1) || '/groups' }); }
      else groupsLoadError = true;
      return [];
    }),
    api('/api/group-tags').catch(() => { tagsLoadError = true; return []; })
  ]);
  const groups = Array.isArray(groupsResp) ? groupsResp : [];
  const tags = Array.isArray(tagsResp) ? tagsResp : [];
  const visibleGroups = groups.filter((group) => !group?.is_public);

  let tagParam = String(ctx.query.tag || 'all'); // all | untagged | <tagId>
  let subParam = String(ctx.query.sub || 'all'); // all | untagged | <subId>（仅一级有二级时生效）
  const q = String(ctx.query.q || '').trim().toLowerCase();
  const sortRaw = String(ctx.query.sort || 'members');
  const sort = ['members', 'problems'].includes(sortRaw) ? sortRaw : 'members';
  const page = Math.max(1, Number(ctx.query.page || 1));
  const SIZE_OPTIONS = [8, 16, 64];
  const sizeRaw = Number(ctx.query.size || 8);
  const size = SIZE_OPTIONS.includes(sizeRaw) ? sizeRaw : 8;
  const scopeRaw = String(ctx.query.scope || 'all');
  const scope = ['all', 'managed', 'joined'].includes(scopeRaw) ? scopeRaw : 'all';

  let selectedTag = tags.find((t) => String(t._id) === tagParam);
  // 无效/已删除的 tag 参数：回退到“全部”，避免出现空列表
  if (tagParam !== 'all' && tagParam !== 'untagged' && !selectedTag) {
    tagParam = 'all';
    selectedTag = undefined;
  }
  const selectedChildren = Array.isArray(selectedTag?.children) ? selectedTag.children : [];
  const hasSubRow = selectedChildren.length > 0;
  // 用于判定 sub_tag_id 是否悬空（指向已删除二级）：悬空视作未分类
  const validSubIdSet = new Set(selectedChildren.map((c) => String(c._id)));
  // 无效/已删除的 sub 参数（仅当有子标签行时）：回退到“全部”，避免空列表
  if (hasSubRow && subParam !== 'all' && subParam !== 'untagged'
    && !selectedChildren.some((c) => String(c._id) === String(subParam))) {
    subParam = 'all';
  }
  // 用于判定 tag_id 是否悬空（指向已删除标签）：悬空视作未分类
  const validTagIdSet = new Set(tags.map((t) => String(t._id)));

  const inScope = visibleGroups.filter((group) => {
    if (scope === 'all') return true;
    if (!state.user) return false;
    const member = groupMembership(group, state.user._id);
    if (scope === 'managed') {
      // 站点管理员可管理所有小组（沿用旧行为）
      // 约定（沿用旧行为）：站点管理员在「我管理的」下可见全部小组；助教(privilege=1)按管理者计。
      // 这属有意的权限语义，非缺陷。
      if (state.user.admin) return true;
      return Boolean(member) && Number(member.privilege) <= 1;
    }
    // 我参与的 = 任意身份成员（含组长/助教）
    if (scope === 'joined') return Boolean(member);
    return true;
  });
  const byTag = inScope.filter((group) => {
    const rawTid = group?.tag_id ? String(group.tag_id) : '';
    // tag_id 指向已删除标签时视作未分类
    const tid = rawTid && validTagIdSet.has(rawTid) ? rawTid : '';
    if (tagParam === 'all') return true;
    if (tagParam === 'untagged') return !tid;
    return tid === String(tagParam);
  });
  // 仅当所选一级标签有二级标签时，第二行子标签筛选才生效
  const bySub = hasSubRow ? byTag.filter((group) => {
    const rawSid = group?.sub_tag_id ? String(group.sub_tag_id) : '';
    // sub_tag_id 指向已删除二级（不在当前一级 children）时视作未分类，避免筛选黑洞
    const sid = rawSid && validSubIdSet.has(rawSid) ? rawSid : '';
    if (subParam === 'all') return true;
    if (subParam === 'untagged') return !sid;
    return sid === String(subParam);
  }) : byTag;
  const filtered = bySub.filter((group) => {
    if (!q) return true;
    return [group.title, group.name, group.desc].join(' ').toLowerCase().includes(q);
  });

  // 题目数/赛事数由后端随列表返回，避免逐个组再发请求
  const problemCountOf = (group) => Number(group?.problem_count || 0);
  const eventCountOf = (group) => {
    if (group?.event_count != null) return Number(group.event_count);
    // 兜底不能用 contest_count（=赛事+题单，会把题单算进赛事），应减去题单数
    if (group?.contest_count != null) return Math.max(0, Number(group.contest_count) - Number(group?.problemset_count || 0));
    return 0;
  };
  const problemsetCountOf = (group) => Number(group?.problemset_count || 0);
  // 计数聚合降级时显示 “—”，避免把 0 当作真实数据
  const displayCount = (group, value) => (group?.counts_degraded ? '—' : value);
  const countsDegraded = groups.some((g) => g?.counts_degraded === true);

  const sorted = [...filtered].sort((a, b) => {
    if (sort === 'problems') return problemCountOf(b) - problemCountOf(a);
    return (Number(b?.users?.length) || 0) - (Number(a?.users?.length) || 0);
  });

  const pager = pagination(sorted, page, size);

  const tabHref = (key) =>
    `#/groups?${new URLSearchParams(compact({ tag: key, sub: undefined, q: ctx.query.q || undefined, sort, size: String(size), scope })).toString()}`;
  const tabClass = (key) => (tagParam === String(key) ? 'active' : '');
  const subHref = (key) =>
    `#/groups?${new URLSearchParams(compact({ tag: tagParam, sub: key, q: ctx.query.q || undefined, sort, size: String(size), scope })).toString()}`;
  const subClass = (key) => (subParam === String(key) ? 'active' : '');
  // 有意设计：无子标签时“排序+搜索”在第一行右侧；一旦所选一级含二级，工具区下移到子标签行。
  // 这是产品要求（筛选/搜索随子标签行落位），非布局缺陷。
  const toolsHtml = `<div class="group-space-tools">
              <select class="select" data-action="group-sort" aria-label="排序">
                <option value="members" ${sort === 'members' ? 'selected' : ''}>按人数排序</option>
                <option value="problems" ${sort === 'problems' ? 'selected' : ''}>按题目数排序</option>
              </select>
              <form id="group-search" class="group-space-search" role="search">
                <span class="group-space-search-icon" aria-hidden="true"></span>
                <input name="q" value="${escapeHtml(ctx.query.q || '')}" placeholder="搜索小组名或简介" aria-label="搜索小组名或简介" />
              </form>
            </div>`;

  const html = shellDefault(
    `<main class="group-space-page">
      <section class="group-space-hero group-space-hero-open-banner" aria-label="小组空间 Banner">
        <div class="group-space-hero-copy">
          <div class="group-space-inner gs-hero-inner">
            <h1 class="gs-hero-title">小组空间</h1>
            <p class="gs-hero-sub">创建或加入小组，一起刷题、参赛、成长。</p>
            ${
              state.user
                ? '<button type="button" class="group-space-primary-btn" data-action="open-group-create"><svg width="14" height="14" viewBox="0 0 14 14" fill="none" aria-hidden="true"><path d="M7 2v10M2 7h10" stroke="#fff" stroke-width="1.6" stroke-linecap="round"/></svg>创建小组</button>'
                : '<a class="group-space-primary-btn" href="#/auth/login"><svg width="14" height="14" viewBox="0 0 14 14" fill="none" aria-hidden="true"><path d="M7 2v10M2 7h10" stroke="#fff" stroke-width="1.6" stroke-linecap="round"/></svg>创建小组</a>'
            }
          </div>
        </div>
      </section>

      <section class="group-space-main-bg">
        <div class="group-space-inner">
          <div class="group-space-titlebar">
            <h2 class="group-space-title">${scope === 'managed' ? '我管理的小组' : scope === 'joined' ? '我参与的小组' : '全部小组'}</h2>
            <div class="gs-scope-seg" role="group" aria-label="范围筛选">
              <button type="button" class="${scope === 'all' ? 'active' : ''}" data-scope="all" aria-pressed="${scope === 'all'}">全部</button>
              <button type="button" class="${scope === 'managed' ? 'active' : ''}" data-scope="managed" aria-pressed="${scope === 'managed'}">我管理的</button>
              <button type="button" class="${scope === 'joined' ? 'active' : ''}" data-scope="joined" aria-pressed="${scope === 'joined'}">我参与的</button>
            </div>
          </div>
          <div class="group-space-filter-row group-space-tag-row${hasSubRow ? ' has-sub' : ''}">
            <nav class="group-space-tabs" aria-label="标签筛选">
              <span class="gs-tab-prefix">标签：</span>
              <a class="${tabClass('all')}" href="${tabHref('all')}"${tagParam === 'all' ? ' aria-current="true"' : ''}>全部</a>
              ${tags
                .map((tag) => `<a class="${tabClass(tag._id)}" href="${tabHref(tag._id)}"${String(tagParam) === String(tag._id) ? ' aria-current="true"' : ''}>${escapeHtml(tag.name)}</a>`)
                .join('')}
              <a class="${tabClass('untagged')}" href="${tabHref('untagged')}"${tagParam === 'untagged' ? ' aria-current="true"' : ''}>未分类</a>
              ${tagsLoadError ? '<span class="gs-tab-prefix">（标签加载失败，请刷新重试）</span>' : ''}
            </nav>
            ${hasSubRow ? '' : toolsHtml}
          </div>
          ${hasSubRow ? `<div class="group-space-filter-row group-space-subtag-row">
            <nav class="group-space-tabs" aria-label="子标签筛选">
              <span class="gs-tab-prefix">子标签：</span>
              <a class="${subClass('all')}" href="${subHref('all')}"${subParam === 'all' ? ' aria-current="true"' : ''}>全部</a>
              ${selectedChildren
                .map((child) => `<a class="${subClass(child._id)}" href="${subHref(child._id)}"${String(subParam) === String(child._id) ? ' aria-current="true"' : ''}>${escapeHtml(child.name)}</a>`)
                .join('')}
              <a class="${subClass('untagged')}" href="${subHref('untagged')}"${subParam === 'untagged' ? ' aria-current="true"' : ''}>未分类</a>
            </nav>
            ${toolsHtml}
          </div>` : ''}

          ${countsDegraded ? '<p class="section-sub gs-counts-degraded">部分计数暂时不可用（显示为 —），请稍后刷新。</p>' : ''}
          <div class="group-space-grid">
            ${
              pager.rows
                .map((group) => {
                  const member = state.user ? groupMembership(group, state.user._id) : null;
                  const isMine = Boolean(member) && Number(member.privilege) <= 1;
                  const relTag = !member
                    ? ''
                    : isMine
                      ? '<span class="gs-role-tag gs-role-own">我管理的</span>'
                      : '<span class="gs-role-tag gs-role-joined">我参与的</span>';
                  const creatorNick = String(group.creator_nickname || '').trim();
                  const creatorLine = creatorNick ? `创建者：${escapeHtml(creatorNick)}` : '';
                  const memberCount = Array.isArray(group.users) ? group.users.length : 0;
                  const joinBtn = member
                    ? ''
                    : `<span class="gs-join-wrap"${group.allow_join === false ? ' title="私有小组无法加入"' : ''}><button type="button" class="gs-join-btn ${group.allow_join === false ? 'is-disabled' : ''}" data-action="join-group" data-group-id="${escapeHtml(String(group._id))}" ${group.allow_join === false ? 'disabled' : ''}>加入</button></span>`;
                  return `<article class="group-space-card gs-card">
                    <div class="gs-card-top">
                      <div class="gs-card-head">
                        ${relTag}
                        <h3 class="gs-card-title"><a class="gs-card-title-link" href="${hashPath(groupPath(group))}">${escapeHtml(group.title || group.name)}</a></h3>
                      </div>
                      ${joinBtn}
                    </div>
                    <p class="gs-card-desc" title="${escapeHtml(group.desc || '')}">${escapeHtml(group.desc || '')}</p>
                    <div class="gs-card-bottom">
                      <div class="group-space-metrics">
                        <span><i class="m m-user"></i>${memberCount} 名成员</span>
                        <span><i class="m m-problem"></i>${displayCount(group, problemCountOf(group))} 题</span>
                        <span><i class="m m-contest"></i>${displayCount(group, eventCountOf(group))} 赛事</span>
                        <span><i class="m m-problemset"></i>${displayCount(group, problemsetCountOf(group))} 题单</span>
                      </div>
                      <span class="gs-card-admin" title="${escapeHtml(creatorNick ? `创建者：${creatorNick}` : '')}">${creatorLine}</span>
                    </div>
                  </article>`;
                })
                .join('') || `<div class="gs-empty">${groupsLoadError ? '加载失败，请稍后重试 <button type="button" class="btn small" data-action="retry-groups">重试</button>' : '该条件下没有匹配的小组'}</div>`
            }
          </div>

          ${renderFrontPager(pager, '/groups', { tag: tagParam, sub: hasSubRow ? subParam : undefined, q: ctx.query.q || '', sort, scope }, [8, 16, 64])}
        </div>
      </section>

      <div class="modal-mask is-hidden" id="group-create-modal">
        <form id="group-create-form" class="auth-box is-w-420">
          <h3 class="auth-title">创建小组</h3>
          ${
            isWebsiteAdminLocal()
              ? ''
              : '<p class="section-sub is-margin-0-0-10">普通用户创建小组后会自动通知网站管理员，请等待管理员审核通过。</p>'
          }
          <div class="form-group"><label class="form-label">小组URL</label><div class="link-input"><span class="link-prefix">/</span><input class="field" name="name" placeholder="请输入链接标识（小写英文/数字/_/-）" pattern="[a-z0-9][a-z0-9_-]{0,31}" required /></div></div>
          <div class="form-group"><label class="form-label">小组名称</label><input class="field" name="title" placeholder="请输入小组名称" required /></div>
          <div class="form-group"><label class="form-label">简介</label><textarea class="textarea" name="desc"></textarea></div>
          <div class="form-group"><label class="form-label">分类标签</label>
            <select class="select" name="tag_id" aria-label="分类标签">
              <option value="">未分类</option>
              ${tags.map((tag) => `<option value="${escapeHtml(String(tag._id))}">${escapeHtml(tag.name)}</option>`).join('')}
            </select>
          </div>
          <div class="form-group is-hidden" data-role="create-sub-wrap"><label class="form-label">二级标签</label>
            <select class="select" name="sub_tag_id" aria-label="二级标签"></select>
          </div>
          <div class="grid-2">
            <label class="form-label is-flex-gap6-center"><input type="checkbox" name="allow_join" checked />允许自由加入</label>
          </div>
          <div class="form-actions is-mt-12-justify-end"><button type="button" class="btn" data-action="close-group-create">取消</button><button type="submit" class="btn primary">${isWebsiteAdminLocal() ? '创建' : '提交审核'}</button></div>
        </form>
      </div>
    </main>`,
    { top: 'groups' }
  );

  return {
    html,
    bind() {
      app.querySelector('[data-action="retry-groups"]')?.addEventListener('click', () => rerenderApp());
      const form = app.querySelector('#group-search');
      if (form) {
        form.addEventListener('submit', (event) => {
          event.preventDefault();
          navTo('/groups', { q: form.q.value.trim(), tag: tagParam, sub: hasSubRow ? subParam : undefined, sort, scope, page: 1, size: String(size) });
        });
      }
      const sortSelect = app.querySelector('[data-action="group-sort"]');
      if (sortSelect) {
        sortSelect.addEventListener('change', () => {
          navTo('/groups', { q: ctx.query.q || undefined, tag: tagParam, sub: hasSubRow ? subParam : undefined, sort: sortSelect.value, scope, page: 1, size: String(size) });
        });
      }

      app.querySelectorAll('.gs-scope-seg [data-scope]').forEach((btn) => {
        btn.addEventListener('click', () => {
          navTo('/groups', { q: ctx.query.q || undefined, tag: tagParam, sub: hasSubRow ? subParam : undefined, sort, scope: btn.dataset.scope, page: 1, size: String(size) });
        });
      });

      const openBtn = app.querySelector('[data-action="open-group-create"]');
      const closeBtn = app.querySelector('[data-action="close-group-create"]');
      const modal = app.querySelector('#group-create-modal');
      const createForm = app.querySelector('#group-create-form');
      if (openBtn && modal) {
        openBtn.addEventListener('click', () => {
          // 立即打开，随后异步刷新标签，避免点击迟滞，同时确保新标签可选
          openOverlayModal(modal, 'group-create-modal');
          setTimeout(() => focusWithoutScroll(createForm?.name), 0);
          api('/api/group-tags').then((fresh) => {
            if (!Array.isArray(fresh)) return;
            tags.length = 0;
            fresh.forEach((t) => tags.push(t));
            if (createTagSelect) {
              createTagSelect.disabled = false;
              createTagSelect.innerHTML = `<option value="">未分类</option>`
                + tags.map((t) => `<option value="${escapeHtml(String(t._id))}">${escapeHtml(t.name)}</option>`).join('');
            }
            refreshCreateSub?.();
          }).catch(() => {
            // 标签加载失败：禁用下拉，避免静默建成未分类
            if (createTagSelect) createTagSelect.disabled = true;
            showToast('标签加载失败，本次创建将记为「未分类」', 'warning', 6000);
          });
        });
      }
      if (closeBtn && modal) {
        closeBtn.addEventListener('click', () => closeOverlayModal(modal, 'group-create-modal'));
      }
      if (modal) {
        modal.addEventListener('click', (event) => {
          if (event.target === modal) closeOverlayModal(modal, 'group-create-modal');
        });
      }
      const createTagSelect = createForm?.querySelector('[name="tag_id"]');
      const createSubWrap = createForm?.querySelector('[data-role="create-sub-wrap"]');
      const createSubSelect = createForm?.querySelector('[name="sub_tag_id"]');
      const refreshCreateSub = () => {
        if (!createSubWrap || !createSubSelect) return;
        const tag = tags.find((t) => String(t._id) === String(createTagSelect?.value || ''));
        const children = Array.isArray(tag?.children) ? tag.children : [];
        // 默认「未分类」，可保持不选
        createSubSelect.innerHTML = `<option value="">未分类</option>`
          + children.map((c) => `<option value="${escapeHtml(String(c._id))}">${escapeHtml(c.name)}</option>`).join('');
        createSubWrap.classList.toggle('is-hidden', children.length === 0);
      };
      createTagSelect?.addEventListener('change', refreshCreateSub);
      refreshCreateSub();
      if (createForm) {
        createForm.addEventListener('submit', async (event) => {
          event.preventDefault();
          if (!mustLogin()) return;
          const groupName = normalizeLinkTokenInput(createForm.name.value, '/').toLowerCase();
          const groupTitle = createForm.title.value.trim();
          if (!groupName || !groupTitle) {
            showToast('请填写小组URL与小组名称', 'error');
            focusWithoutScroll(groupName ? createForm.title : createForm.name);
            return;
          }
          if (!isValidUrlToken(groupName)) {
            showToast('小组URL仅支持小写英文字母、数字、_、-，且不能以符号开头', 'error', 10000);
            focusWithoutScroll(createForm.name);
            return;
          }
          createForm.name.value = groupName;
          const showSub = Boolean(createSubWrap && !createSubWrap.classList.contains('is-hidden'));
          const subVal = String(createSubSelect?.value || '');
          const requestedTagId = (createTagSelect && createTagSelect.disabled) ? null : (createForm.tag_id.value || null);
          try {
            const createResult = await api('/api/groups', {
              method: 'POST',
              data: {
                name: groupName,
                title: groupTitle,
                desc: createForm.desc.value.trim(),
                allow_join: createForm.allow_join.checked,
                tag_id: requestedTagId,
                sub_tag_id: showSub && subVal ? subVal : null,
                creatorUserId: state.user._id,
              // [过渡兼容] 旧后端必填 creatorNickname（新后端忽略），同窗发布约束解除后可移除
              creatorNickname: state.user?.nickname || `用户${state.user?.ID}`,
              }
            });
            clearGroupCache(groupName);
            if (createResult?._id || createResult?.id) clearGroupCache(createResult);
            showToast(createResult?.review_status === 'pending' ? '已提交审核，请等待管理员审核' : '小组创建成功');
            // 所选分类在提交前已被删除时，后端会降级为未分类（tag_id=null），提示用户。
            // 注意：普通用户走审核返回 202，响应体不含 tag_id，不能据此判断失效（仅直建成功时才有 tag_id）。
            if (createResult?.review_status !== 'pending' && requestedTagId && !createResult?.tag_id) {
              showToast('所选分类标签已失效，已记为「未分类」', 'warning', 10000);
            }
            closeOverlayModal(modal, 'group-create-modal');
            rerenderApp();
          } catch (error) {
            showToast(error.message || '创建失败', 'error', 10000);
          }
        });
      }

      // 加入按钮
      app.querySelectorAll('[data-action="join-group"]').forEach((btn) => {
        btn.addEventListener('click', async () => {
          if (btn.disabled) return;
          if (!mustLogin()) return;
          const groupId = btn.dataset.groupId;
          const originalText = btn.textContent;
          btn.disabled = true;
          btn.textContent = '加入中…';
          try {
            await api(`/api/groups/${groupId}/users`, {
              method: 'POST',
              // [过渡兼容] 保留发送旧版 nickname 参数（新后端忽略、旧后端必填），
              // 同窗发布约束解除后可移除（见概览页 join 与迁移脚本 usage 的同款说明）
              data: { userId: state.user._id, nickname: state.user?.nickname || `用户${state.user?.ID}` }
            });
            showToast('已加入小组');
            clearGroupCache(groupId);
            rerenderApp();
          } catch (error) {
            btn.disabled = false;
            btn.textContent = originalText;
            const joinCode = error?.payload?.code || '';
            const joinMsg = joinCode === 'GROUP_JOIN_NOT_ALLOWED'
              ? '该小组不支持自由加入，请联系管理员将您加入'
              : '';
            showToast(joinMsg || error.message || '加入失败', 'error', 10000);
          }
        });
      });
    }
  };
}

function groupContestStatusMeta(status) {
  if (status === 'upcoming') return { text: '即将举办', cls: 'upcoming' };
  if (status === 'active' || status === 'ongoing') return { text: '进行中', cls: 'active' };
  return { text: '已结束', cls: 'ended' };
}

function groupContestTimestamp(contest) {
  return new Date(contest?.start_time || contest?.create_time || 0).getTime();
}

async function renderGroupOverview(ctx) {
  const groupId = ctx.params.groupId;
  if (!/^[0-9a-fA-F]{24}$/.test(String(groupId || '').trim())) {
    navTo('/groups');
    return { html: shellDefault('<main class="page-main"><section class="card section"><p class="section-sub">跳转中…</p></section></main>', { top: 'groups' }) };
  }
  const group = await getGroup(groupId);
  const contests = await listGroupContests(groupId);
  // 概览“总题数”改用与目录/设置一致的权威计数口径，避免与列表页数值不一致
  const overviewCounts = await api(`/api/groups/${groupId}/counts`).catch(() => null);
  const problemSets = contests.filter((contest) => Boolean(contest?.ongoing));
  const eventContests = contests.filter((contest) => !Boolean(contest?.ongoing));

  const member = state.user ? groupMembership(group, state.user._id) : null;
  const canJoin = Boolean(
    state.user
    && !member
    && !group?.is_public
    && (group.allow_join || isWebsiteAdminLocal())
  );
  const canLeave = Boolean(state.user && member);
  const canManage = isGroupManagerLocal(group);

  const stats = await Promise.all(
    contests.map(async (contest) => {
      const summary = await getContestStats(contest._id, 'summary', { problemCount: contest.problemCount || contest.problems?.length || 0, participantCount: 0, submissionCount: 0 });
      return [String(contest._id), summary];
    })
  );
  const summaryMap = new Map(stats);
  // 优先用权威计数（按 version_root 去重）；接口失败时回退到赛事汇总，避免显示 0
  const totalProblemCount = overviewCounts
    ? Number(overviewCounts.problem_count || 0)
    : contests.reduce((sum, contest) => {
      const summary = summaryMap.get(String(contest._id)) || {};
      return sum + Number(summary.problemCount || contest?.problemCount || contest?.problems?.length || 0);
    }, 0);
  const latestProblemSets = [...problemSets]
    .sort((a, b) => groupContestTimestamp(b) - groupContestTimestamp(a))
    .slice(0, 5);
  const recentContests = [...eventContests]
    .sort((a, b) => groupContestTimestamp(b) - groupContestTimestamp(a))
    .slice(0, 4);
  const managerMember = Array.isArray(group?.users) ? group.users.find((item) => Number(item?.privilege) === 0) : null;
  // [管理员展示] 对外展示位使用平台昵称（后端 getGroupDetail 下发），不展示组内昵称
  // [口径说明] 两段回退：新后端字段 → 创建者昵称（详情端点不下发 creator_nickname，
  // 该回退仅在缓存被列表行预填充时生效——旧后端窗口期管理员可能显示"—"，
  // 与"我的小组"页（有逐用户拉取回退）存在已知差异）
  const managerName = String(group?.manager_platform_nickname || '').trim()
    || String(group?.creator_nickname || '').trim()
    || '—';
  // [唯一管理员保护] 当前用户是组内唯一 privilege=0 成员时禁止退出（防孤儿组）
  const adminMembers = Array.isArray(group?.users) ? group.users.filter(u => Number(u?.privilege) === 0) : [];
  const isSoleAdmin = !group?.is_public
    && adminMembers.length === 1
    && state.user
    && String(adminMembers[0]?.user_id) === String(state.user._id);
  // [文案共享] 与后端/我的小组页统一走 soleAdminBlockedHint（core/shared.js 单点）
  const soleAdminHint = soleAdminBlockedHint(group?.users?.length || 0);
  const createdAt = fmtDate(group?.create_time || managerMember?.join_time || new Date(), true);

  const html = groupFrontShell(
    group,
    'home',
    `<section class="group-panel group-overview-card">
      <div class="group-overview-head">
        <div class="group-overview-basic">
          <img class="group-overview-avatar" src="${escapeHtml(profileAvatar({ ID: group.ID || group._id }))}" alt="group" />
          <div class="group-overview-copy">
            <h3>${escapeHtml(group.title || group.name)}</h3>
            <p>${escapeHtml(group.desc || '集结算力先锋，解密宇宙，加速未来！')}</p>
            <div class="group-overview-meta">管理员：${escapeHtml(managerName)} ｜ 小组创建时间：${escapeHtml(createdAt)}</div>
          </div>
        </div>
          <div class="group-overview-side">
          <div class="group-overview-stats">
            <span><i class="metric-icon i-member"></i>${group.users?.length || 0} 人</span>
            <span><i class="metric-icon i-submit"></i>${problemSets.length} 套题单</span>
            <span><i class="metric-icon i-submit"></i>${eventContests.length} 场赛事</span>
            <span><i class="metric-icon i-problem"></i>${totalProblemCount} 题</span>
          </div>
          <div class="group-overview-actions">
            ${canManage && !group?.is_public ? `<a class="btn small" href="${hashPath(groupAdminPath(groupId, 'contests'))}">进入组管后台</a>` : ''}
            ${canJoin ? '<button class="btn small primary" data-action="group-join">加入小组</button>' : ''}
            ${
              canLeave
                ? `${!group?.is_public
                    ? `<button type="button" class="group-nickname-chip${String(member?.nickname || '').trim() ? '' : ' is-unset'}" data-action="open-group-alias-modal" aria-haspopup="dialog" aria-label="组内昵称：${String(member?.nickname || '').trim() ? escapeHtml(String(member.nickname).trim()) : '未设置'}，${String(member?.nickname || '').trim() ? '点击修改' : '点击设置'}" title="${String(member?.nickname || '').trim() ? `我的组内昵称：${escapeHtml(String(member.nickname).trim())}（点击修改）` : '设置我在本小组内展示的昵称'}">
                    <span>组内昵称</span><strong>${escapeHtml(String(member?.nickname || '').trim() || '-')}</strong><span class="group-nickname-chip-edit">${String(member?.nickname || '').trim() ? '✎ 修改' : '去设置'}</span>
                  </button>`
                  : ''}
                  ${isSoleAdmin
                    ? `<button type="button" class="btn small danger" aria-disabled="true" data-action="group-leave-blocked" title="${escapeHtml(soleAdminHint)}">退出小组</button>`
                    : `<button type="button" class="btn small danger" data-action="group-leave">退出小组</button>`}`
                : ''
            }
          </div>
        </div>
      </div>
    </section>

    <section class="group-panel">
      <h3 class="group-panel-title">最新题单</h3>
      <div class="group-train-grid">
        ${
          latestProblemSets
            .map((contest, idx) => {
              const summary = summaryMap.get(String(contest._id)) || {};
              const problemCount = Number(summary.problemCount || contest?.problemCount || contest?.problems?.length || 0);
              return `<a class="group-train-card i${(idx % 4) + 1}" href="${hashPath(
                `${groupPath(group)}/problems`,
                { contest: preferredToken(contest, contest._id) }
              )}">
                <h4>${escapeHtml(contest.title || contest.name || '真题演练')}</h4>
                <p>共 ${problemCount} 题</p>
              </a>`;
            })
            .join('') || '<div class="empty">暂无题单</div>'
        }
      </div>
    </section>

    <section class="group-panel">
      <div class="group-panel-head">
        <h3 class="group-panel-title">近期赛事</h3>
        <a class="btn small" href="${hashPath(`${groupPath(group)}/contests`)}">查看全部</a>
      </div>
      <div class="group-recent-grid">
        ${
          recentContests
          .map((contest) => {
            const statusMeta = groupContestStatusMeta(detectContestStatus(contest));
            const summary = summaryMap.get(String(contest._id)) || {};
            const problemMetric = contestProblemMetricLabel(contest, summary, {
              canPreviewBeforeStart: canManage
            });
            return `<article class="group-recent-card">
              <div class="group-recent-card-top">
                <span class="group-status-chip ${statusMeta.cls}">${statusMeta.text}</span>
                <div class="group-recent-meta-inline">
                  <span><i class="metric-icon i-problem"></i>${problemMetric}</span>
                  <span><i class="metric-icon i-member"></i>${Number(summary.participantCount || 0)} 人答题</span>
                  <span><i class="metric-icon i-submit"></i>${Number(summary.submissionCount || 0)} 次提交</span>
                </div>
              </div>
              <h4>${escapeHtml(contest.title || contest.name)}</h4>
              <p>${escapeHtml(contest.desc || '')}</p>
              <div class="group-recent-card-bottom">
                <div><span>开始时间</span><strong>${fmtDate(contest.start_time, true)}</strong></div>
                <div><span>结束时间</span><strong>${fmtDate(contest.end_time, true)}</strong></div>
                <a class="btn small" href="${hashPath(groupContestScopedPath(group, contest))}">查看详情</a>
                </div>
            </article>`;
          })
          .join('') || '<div class="empty">该小组还没有赛事</div>'}
      </div>
    </section>

    ${
      canLeave && !group?.is_public
        ? `<div class="modal-mask is-hidden" id="group-alias-modal" role="dialog" aria-modal="true" aria-label="设置组内昵称" tabindex="-1">
            <form id="group-alias-form" class="auth-box group-alias-box">
              <h3 class="auth-title">设置组内昵称</h3>
              <div class="form-group">
                <label class="form-label" for="group-alias-input">我在小组的昵称</label>
                <input class="field" id="group-alias-input" name="alias" maxlength="100" value="${escapeHtml(member?.nickname || '')}" placeholder="留空则清除昵称" autocomplete="off" aria-describedby="group-alias-help" />
                <p class="section-sub is-mt-8" id="group-alias-help">该昵称显示在本组榜单与提交记录中；留空则清除；不能使用邮箱或手机号格式。</p>
              </div>
              <div class="form-actions group-alias-actions">
                <button type="button" class="btn" data-action="close-group-alias-modal">取消</button>
                <button type="submit" class="btn primary">确定</button>
              </div>
            </form>
          </div>`
        : ''
    }`,
    { breadcrumb: '总览' }
  );

  return {
    html,
    bind() {
      const aliasModal = app.querySelector('#group-alias-modal');
      const aliasOpenBtns = app.querySelectorAll('[data-action="open-group-alias-modal"]');
      const aliasCloseBtn = app.querySelector('[data-action="close-group-alias-modal"]');
      const aliasForm = app.querySelector('#group-alias-form');
      // [D2 对齐] 弹窗与成员抽屉同款焦点管理：记录触发元素、Tab 圈围、关闭归还
      let aliasTriggerBtn = null;
      // [in-flight 全路径防护·P0 修复] 标志声明在 bind() 顶层所有引用之前：
      // 此前声明在 if (aliasForm && aliasModal) 块内，取消/Esc/遮罩三处引用在
      // 外层作用域——三条关闭路径抛 ReferenceError 弹窗关不掉
      let aliasSubmitInFlight = false;
      const closeAliasModal = () => {
        closeOverlayModal(aliasModal, 'group-alias-modal');
        if (aliasTriggerBtn && aliasTriggerBtn.isConnected) {
          try { aliasTriggerBtn.focus({ preventScroll: true }); } catch (_) { aliasTriggerBtn.focus(); }
        }
        aliasTriggerBtn = null;
      };
      if (aliasOpenBtns.length && aliasModal) {
        aliasOpenBtns.forEach((aliasOpenBtn) => {
          aliasOpenBtn.addEventListener('click', () => {
            aliasTriggerBtn = aliasOpenBtn;
            // [IME 复位] 每次打开弹窗复位组词标志（上次会话可能残留 true）
            app.__aliasComposing = false;
            openOverlayModal(aliasModal, 'group-alias-modal');
            setTimeout(() => focusWithoutScroll(aliasForm?.alias), 0);
          });
        });
      }
      if (aliasCloseBtn && aliasModal) {
        aliasCloseBtn.addEventListener('click', () => {
          if (aliasSubmitInFlight) { showToast('操作进行中，请等待完成', 'warning'); return; }
          closeAliasModal();
        });
      }
      // [可访问性] Esc 关闭弹窗；先移除旧再绑定防累积，isConnected 防跨页面残留。
      // 挂 document 而非 app：焦点落在 body（如阻断弹窗关闭后回落）时 keydown
      // 不经过 app，挂 app 会失效；判定用 isOverlayOpen（computedStyle），
      // 不与 openOverlayModal 的内联 display 实现耦合
      if (app.__aliasEscHandler) {
        document.removeEventListener('keydown', app.__aliasEscHandler);
      }
      app.__aliasEscHandler = (event) => {
        // [IME] Safari 组词期按 Esc 取消输入法会触发 keydown（isComposing=true），
        // 不应连带关闭弹窗丢失输入
        if (event.isComposing) return;
        // [层级互斥] 阻断式错误弹窗打开期间让位（其自身已 stopPropagation，此处兜
        // 焦点在 body 等不经过弹窗的场景）
        if (event.key === 'Escape' && !isBlockingErrorModalOpen() && isOverlayOpen(aliasModal)) {
          if (aliasSubmitInFlight) { showToast('操作进行中，请等待完成', 'warning'); return; }
          event.preventDefault();
          closeAliasModal();
        }
      };
      document.addEventListener('keydown', app.__aliasEscHandler);
      // [Tab 圈围] 弹窗打开时 Tab 循环圈在弹窗内（共享函数）；
      // 非成员/未登录不渲染弹窗（aliasModal 为 null），必须守卫防 bind 抛错整页失败；
      // 阻断式错误弹窗打开期间挂起（防 Tab 被拽回遮罩后方）
      if (aliasModal) {
        createFocusTrap(app, aliasModal, () => !isBlockingErrorModalOpen() && isOverlayOpen(aliasModal));
      }
      if (aliasModal) {
        aliasModal.addEventListener('click', (event) => {
          if (event.target === aliasModal) {
            if (aliasSubmitInFlight) { showToast('操作进行中，请等待完成', 'warning'); return; }
            closeAliasModal();
          }
        });
      }
      if (aliasForm && aliasModal) {
        const aliasSubmitBtn = aliasForm.querySelector('button[type="submit"]');
        // [IME·正确实现] SubmitEvent 无 isComposing（仅 KeyboardEvent 有）——
        // 在输入框 keydown 上检测组词期（isComposing 或 keyCode 229）置标志，
        // submit 入口读标志拦截；keyup/组合结束后清除
        const aliasInput = aliasForm.alias;
        if (aliasInput) {
          aliasInput.addEventListener('keydown', (e) => {
            app.__aliasComposing = Boolean(e.isComposing || e.keyCode === 229);
          });
          aliasInput.addEventListener('keyup', () => { app.__aliasComposing = false; });
          // [IME 三重防护] compositionend 是组词结束的权威信号（部分 Android IME
          // keyCode=229 无对应 keyup，keyup 配对会断裂导致标志永久卡 true）
          aliasInput.addEventListener('compositionend', () => { app.__aliasComposing = false; });
        }
        aliasForm.addEventListener('submit', async (event) => {
          event.preventDefault();
          // [重入守卫] 关闭路径全查标志，提交路径此前不查——防护不对称
          if (aliasSubmitInFlight) return;
          if (app.__aliasComposing) { showToast('输入法组词中，请先确认输入', 'warning'); return; }
          if (!mustLogin()) return;
          const alias = aliasForm.alias.value.trim();
          aliasSubmitInFlight = true;
          try {
            // [空白僵尸态] 存量值带首尾空白（迁移前遗留）时 trim 后与空输入相等会
            // 误判"未检测到变更"导致永远无法清除——原始值 ≠ trim 值时视为可变更。
            // no-op 判断在 try 内：早退同样经 finally 复位标志（否则三条关闭路径
            // 永久静默失效）
            const rawStored = String(member?.nickname || '');
            if (alias === rawStored.trim() && rawStored === alias) {
              showToast('未检测到变更');
              closeAliasModal();
              return;
            }
            if (aliasSubmitBtn) aliasSubmitBtn.disabled = true;
            await api(`/api/groups/${groupId}/users/${state.user._id}/nickname`, {
              method: 'PUT',
              query: {},
              data: { nickname: alias }
            });
            // [缓存口径] 含昵称的排名数据（getContestStats group=null 路径）不走
            // contestStatsCache（直连后端），改名即时生效；缓存的 summary/problem
            // 计数不含昵称——无需清理任何 stats 缓存
            showToast(alias ? '昵称已更新' : '昵称已清除');
            closeAliasModal();
            clearGroupCache(group);
            await rerenderApp();
            // [焦点归宿] rerenderApp 销毁了归还焦点的 chip——重新定位新渲染的 chip
            // 恢复键盘/读屏用户位置（否则焦点回落 body，读屏用户感知为"消失"）
            const newChip = app.querySelector('[data-action="open-group-alias-modal"]');
            if (newChip) { try { newChip.focus({ preventScroll: true }); } catch { newChip.focus(); } }
          } catch (error) {
            showToast(error.message || '操作失败', 'error');
          } finally {
            if (aliasSubmitBtn) aliasSubmitBtn.disabled = false;
            aliasSubmitInFlight = false;
          }
        });
      }

      const joinBtn = app.querySelector('[data-action="group-join"]');
      if (joinBtn) {
        joinBtn.addEventListener('click', async () => {
          if (!mustLogin()) return;
          joinBtn.disabled = true;
          // [反馈对齐] 与目录页加入按钮同款进行中文案（仅禁用无解释）
          joinBtn.textContent = '加入中…';
          try {
            await api(`/api/groups/${groupId}/users`, {
              method: 'POST',
              // [组内昵称] 加入不默认填平台身份，留空由展示层回退。
              // [过渡兼容] 保留发送旧版 nickname 参数一个发布周期：新后端忽略该参数
              //（服务层恒写 null，不再制造拷贝），旧后端因缺参会 400——同窗发布约束
              //（见迁移脚本 usage）解除后可移除
              data: {
                userId: state.user._id,
                nickname: state.user?.nickname || `用户${state.user?.ID}`
              }
            });
            showToast('已加入小组');
            clearGroupCache(group);
            await rerenderApp();
          } catch (error) {
            // [口径对齐] 与目录页 join 同款错误映射：竞态下 allow_join 被关时给出可操作指引
            const joinCode = error?.payload?.code || '';
            showToast(
              joinCode === 'GROUP_JOIN_NOT_ALLOWED'
                ? '该小组不支持自由加入，请联系管理员将您加入'
                : (error.message || '加入失败'),
              'error'
            );
          } finally {
            joinBtn.disabled = false;
            joinBtn.textContent = '加入小组';
          }
        });
      }

      // [唯一管理员保护] aria-disabled 模式：可聚焦可点击但弹提示（键盘/读屏可感知）
      const leaveBlockedBtn = app.querySelector('[data-action="group-leave-blocked"]');
      if (leaveBlockedBtn) {
        leaveBlockedBtn.addEventListener('click', (event) => {
          event.preventDefault();
          // [语气] 可预期的引导场景用 warning 而非 error（不是故障）
          showToast(soleAdminHint, 'warning', 8000);
        });
      }

      const leaveBtn = app.querySelector('[data-action="group-leave"]');
      if (leaveBtn) {
        leaveBtn.addEventListener('click', async () => {
          if (!mustLogin()) return;
          // [危险操作] 退出对 allow_join=false 的小组不可自行撤销，需显式确认
          const rejoinHint = group?.allow_join === false
            ? '退出后需管理员邀请才能重新加入。'
            : '退出后可随时重新加入。';
          if (!confirm(`确认退出该小组？${rejoinHint}`)) return;
          leaveBtn.disabled = true;
          // [反馈对齐] 与加入按钮同款进行中文案——危险操作反馈不应弱于普通操作
          leaveBtn.textContent = '退出中…';
          try {
            const operatorId = await ensureCurrentUserObjectId(api);
            if (!operatorId) {
              leaveBtn.disabled = false;
              showToast('登录信息失效，请重新登录', 'error');
              clearUser();
              navTo('/auth/login');
              return;
            }
            await api(`/api/groups/${groupId}/users/${operatorId}`, {
              method: 'DELETE',
              query: {}
            });
            showToast('已退出小组');
            // [退出小组BUG修复] 退出成功后必须清除组缓存，否则返回小组页仍显示已加入状态，
            // 再次退出会向服务端重复发起请求而报错（改昵称路径此前已有同款缓存清理）。
            clearGroupCache(groupId);
            navTo('/groups');
          } catch (error) {
            leaveBtn.disabled = false;
            leaveBtn.textContent = '退出小组';
            showToast(error.message || '退出失败', 'error');
          }
        });
      }
    }
  };
}

async function renderGroupProblems(ctx) {
  const groupId = ctx.params.groupId;
  if (!/^[0-9a-fA-F]{24}$/.test(String(groupId || '').trim())) {
    navTo('/groups');
    return { html: shellDefault('<main class="page-main"><section class="card section"><p class="section-sub">跳转中…</p></section></main>', { top: 'groups' }) };
  }
  const group = await getGroup(groupId);
  const contests = (await listGroupContests(groupId)).filter((contest) => Boolean(contest?.ongoing));
  const contestKeyword = String(ctx.query.cq || '').trim().toLowerCase();
  const filteredContests = contests.filter((contest) => {
    if (!contestKeyword) return true;
    return [contest.title, contest.name, contest.desc].join(' ').toLowerCase().includes(contestKeyword);
  });
  const selectedContestId = String(ctx.query.contest || filteredContests[0]?._id || contests[0]?._id || '');
  const selectedContest =
    contests.find((contest) => String(contest._id) === selectedContestId)
    || filteredContests[0]
    || contests[0]
    || null;

  let problems = [];
  let problemStats = [];
  let summary = { problemCount: 0, participantCount: 0, submissionCount: 0 };
  if (selectedContest?._id) {
    const query = {};
    [problems, problemStats, summary] = await Promise.all([
      api(`/api/problems/contest/${selectedContest._id}`, { query }).catch(() => []),
      getContestStats(selectedContest._id, 'problem'),
      getContestStats(selectedContest._id, 'summary', {
        problemCount: 0,
        participantCount: 0,
        submissionCount: 0
      })
    ]);
  }
  const keyword = String(ctx.query.q || '').trim().toLowerCase();
  const orderedProblems = sortProblemsLexicographically(problems);
  const matchedProblems = orderedProblems.filter((problem) => {
    if (!keyword) return true;
    return [problem.title, problem.name, problem.ID].join(' ').toLowerCase().includes(keyword);
  });
  const problemStatMap = new Map(problemStats.map((item) => [String(item.problem_id), item]));
  const page = Number(ctx.query.page || 1);
  const size = Number(ctx.query.size || 20);
  const pager = pagination(matchedProblems, page, size);
  if (selectedContest?._id) {
    pager.rows.forEach((problem) => {
      const problemToken = preferredProblemToken(problem, selectedContest?._id || '');
      state.problemContextCache.set(String(problem._id), {
        groupId,
        contestId: String(selectedContest._id),
        problemId: String(problem._id),
        problemToken
      });
    });
  }

  const html = groupFrontShell(
    group,
    'problems',
    `<section class="group-problem-layout">
      <aside class="group-panel group-problem-side">
        <h3>${filteredContests.length || contests.length} 个题单</h3>
        <form id="group-problemset-search" class="group-problem-side-search">
          <span class="group-space-search-icon" aria-hidden="true"></span>
          <input name="cq" value="${escapeHtml(ctx.query.cq || '')}" placeholder="搜索" />
        </form>
        <div class="group-problemset-list">
          ${
            filteredContests
              .map((contest) => {
                const active = String(contest._id) === String(selectedContest?._id);
                const problemCount = Number(contest?.problems?.length || 0);
                const linkQuery = new URLSearchParams(
                  compact({
                    contest: preferredToken(contest, contest._id),
                    cq: ctx.query.cq || undefined,
                    size
                  })
                ).toString();
                return `<a class="group-problemset-item ${active ? 'active' : ''}" href="${hashPath(
                  `${groupPath(group)}/problems`
                )}${linkQuery ? `?${linkQuery}` : ''}">
                  <div class="title">${escapeHtml(contest.title || contest.name)}</div>
                  <div class="meta">共${problemCount}题</div>
                </a>`;
              })
              .join('') || '<div class="empty">暂无题单</div>'
          }
        </div>
      </aside>
      <section class="group-panel group-problem-main">
        <div class="group-problem-main-head">
          <div>
            <h3>${escapeHtml(selectedContest?.title || selectedContest?.name || '暂无题单')}</h3>
            <p>${escapeHtml(selectedContest?.desc || '')}</p>
          </div>
          <div class="group-problem-main-metrics">
            <span><i class="metric-icon i-problem"></i>${Number(summary.problemCount || selectedContest?.problemCount || selectedContest?.problems?.length || 0)} 题</span>
            <span><i class="metric-icon i-member"></i>${Number(summary.participantCount || 0)} 人答题</span>
            <span><i class="metric-icon i-submit"></i>${Number(summary.submissionCount || 0)} 次提交</span>
          </div>
        </div>
        <div class="group-problem-toolbar">
          <h4>${pager.total} 道题目</h4>
          <form id="group-problem-search" class="group-problem-search">
            <span class="group-space-search-icon" aria-hidden="true"></span>
            <input name="q" value="${escapeHtml(ctx.query.q || '')}" placeholder="搜索" />
          </form>
        </div>
        <div class="table-wrap">
          <table class="table group-problem-table">
            <thead><tr><th>题目ID</th><th>题名</th><th>难度</th><th>通过率</th><th>通过人数</th><th>尝试人数</th><th>出题时间</th><th>操作</th></tr></thead>
            <tbody>
              ${
                pager.rows
                  .map((problem, index) => {
                    const stat = problemStatMap.get(String(problem._id)) || {};
                    const attemptCount = Number(stat.attemptCount || 0);
                    const passUserCount = Number(stat.passUserCount || 0);
                    const passRate = attemptCount > 0 ? `${Math.round((passUserCount / attemptCount) * 100)}%` : '-';
                    const displayId = (pager.current - 1) * pager.size + index + 1;
                    return `<tr>
                    <td>${displayId}</td>
                    <td class="problem-list-title-cell">${renderProblemListTitle(problem, hashPath(groupProblemScopedPath(group, selectedContest, problem, 'content')))}</td>
                    <td>${escapeHtml(problem.difficulty ?? '-')}</td>
                    <td>${passRate}</td>
                    <td>${passUserCount}</td>
                    <td>${attemptCount}</td>
                    <td>${fmtDate(problem.create_time || selectedContest?.create_time, true)}</td>
                    <td><a href="${hashPath(groupProblemScopedPath(group, selectedContest, problem, 'content'))}">查看题目</a></td>
                  </tr>`;
                  })
                  .join('') || '<tr><td colspan="8" class="empty">暂无题目</td></tr>'
              }
            </tbody>
          </table>
        </div>
        ${renderFrontPager(
          pager,
          `${groupPath(group)}/problems`,
          compact({
            contest: selectedContest ? preferredToken(selectedContest, selectedContest._id) : undefined,
            cq: ctx.query.cq || undefined,
            q: ctx.query.q || undefined
          })
        )}
      </section>
    </section>`,
    { breadcrumb: '题单' }
  );

  return {
    html,
    bind() {
      const searchForm = app.querySelector('#group-problem-search');
      if (searchForm) {
        searchForm.addEventListener('submit', (event) => {
          event.preventDefault();
          navTo(
            `${groupPath(group)}/problems`,
            compact({
              contest: selectedContest ? preferredToken(selectedContest, selectedContest._id) : undefined,
              cq: ctx.query.cq || undefined,
              q: searchForm.q.value.trim(),
              page: 1,
              size
            })
          );
        });
      }
      const contestSearchForm = app.querySelector('#group-problemset-search');
      if (contestSearchForm) {
        contestSearchForm.addEventListener('submit', (event) => {
          event.preventDefault();
          navTo(
            `${groupPath(group)}/problems`,
            compact({
              cq: contestSearchForm.cq.value.trim(),
              contest: selectedContest ? preferredToken(selectedContest, selectedContest._id) : undefined,
              page: 1,
              size
            })
          );
        });
      }
    }
  };
}

async function renderGroupContests(ctx) {
  const groupId = ctx.params.groupId;
  if (!/^[0-9a-fA-F]{24}$/.test(String(groupId || '').trim())) {
    navTo('/groups');
    return { html: shellDefault('<main class="page-main"><section class="card section"><p class="section-sub">跳转中…</p></section></main>', { top: 'groups' }) };
  }
  const group = await getGroup(groupId);
  const contests = (await listGroupContests(groupId)).filter((contest) => !Boolean(contest?.ongoing));

  const q = String(ctx.query.q || '').trim().toLowerCase();
  const statusRaw = String(ctx.query.status || 'all').trim().toLowerCase();
  const status = ['all', 'upcoming', 'active', 'ended'].includes(statusRaw) ? statusRaw : 'all';
  const filtered = contests.filter((contest) => {
    const detected = detectContestStatus(contest);
    const normalized = detected === 'ongoing' ? 'active' : detected;
    if (status !== 'all' && normalized !== status) return false;
    if (!q) return true;
    return [contest.title, contest.name, contest.desc].join(' ').toLowerCase().includes(q);
  });
  const page = Number(ctx.query.page || 1);
  const size = Number(ctx.query.size || 20);
  const canPreviewBeforeStart = isGroupManagerLocal(group);
  const pager = pagination(filtered, page, size);

  const summaries = await Promise.all(
    pager.rows.map(async (contest) => {
      const summary = await getContestStats(contest._id, 'summary', { problemCount: 0, participantCount: 0, submissionCount: 0 });
      return [String(contest._id), summary];
    })
  );
  const summaryMap = new Map(summaries);
  const tabQuery = (nextStatus) =>
    new URLSearchParams(compact({ status: nextStatus === 'all' ? undefined : nextStatus, q: ctx.query.q || undefined, size })).toString();

  const html = groupFrontShell(
    group,
    'contests',
    `<section class="group-panel">
      <div class="group-contest-toolbar">
        <nav class="group-contest-tabs">
          <a class="${status === 'all' ? 'active' : ''}" href="${hashPath(`${groupPath(group)}/contests`)}${tabQuery('all') ? `?${tabQuery('all')}` : ''}">全部</a>
          <a class="${status === 'upcoming' ? 'active' : ''}" href="${hashPath(`${groupPath(group)}/contests`)}?${tabQuery('upcoming')}">即将举办</a>
          <a class="${status === 'active' ? 'active' : ''}" href="${hashPath(`${groupPath(group)}/contests`)}?${tabQuery('active')}">进行中</a>
          <a class="${status === 'ended' ? 'active' : ''}" href="${hashPath(`${groupPath(group)}/contests`)}?${tabQuery('ended')}">已结束</a>
        </nav>
        <form id="group-contest-search" class="group-problem-search">
          <span class="group-space-search-icon" aria-hidden="true"></span>
          <input name="q" value="${escapeHtml(ctx.query.q || '')}" placeholder="搜索" />
        </form>
      </div>
      <div class="group-recent-grid">
        ${pager.rows
          .map((contest) => {
            const statusMeta = groupContestStatusMeta(detectContestStatus(contest));
            const summary = summaryMap.get(String(contest._id)) || {};
            const problemMetric = contestProblemMetricLabel(contest, summary, { canPreviewBeforeStart });
            return `<article class="group-recent-card">
              <div class="group-recent-card-top">
                <span class="group-status-chip ${statusMeta.cls}">${statusMeta.text}</span>
                <div class="group-recent-meta-inline">
                  <span><i class="metric-icon i-problem"></i>${problemMetric}</span>
                  <span><i class="metric-icon i-member"></i>${Number(summary.participantCount || 0)} 人答题</span>
                  <span><i class="metric-icon i-submit"></i>${Number(summary.submissionCount || 0)} 次提交</span>
                </div>
              </div>
              <h4>${escapeHtml(contest.title || contest.name)}</h4>
              <p>${escapeHtml(contest.desc || '')}</p>
              <div class="group-recent-card-bottom">
                <div><span>开始时间</span><strong>${fmtDate(contest.start_time, true)}</strong></div>
                <div><span>结束时间</span><strong>${fmtDate(contest.end_time, true)}</strong></div>
                <a class="btn small" href="${hashPath(groupContestScopedPath(group, contest))}">查看详情</a>
              </div>
            </article>`;
          })
          .join('') || '<div class="empty">暂无赛事</div>'}
      </div>
      ${renderFrontPager(
        pager,
        `${groupPath(group)}/contests`,
        compact({
          status: status === 'all' ? undefined : status,
          q: ctx.query.q || undefined
        })
      )}
    </section>`,
    { breadcrumb: '赛事' }
  );

  return {
    html,
    bind() {
      const form = app.querySelector('#group-contest-search');
      if (!form) return;
      form.addEventListener('submit', (event) => {
        event.preventDefault();
        navTo(
          `${groupPath(group)}/contests`,
          compact({
            status: status === 'all' ? undefined : status,
            q: form.q.value.trim(),
            page: 1,
            size
          })
        );
      });
    }
  };
}

async function renderGroupContestDetail(ctx) {
  const { groupId, contestId } = ctx.params;
  if (!/^[0-9a-fA-F]{24}$/.test(String(groupId || '').trim())) {
    navTo('/groups');
    return { html: shellDefault('<main class="page-main"><section class="card section"><p class="section-sub">跳转中…</p></section></main>', { top: 'groups' }) };
  }
  const group = await getGroup(groupId);
  const contest = await getContest(contestId);
  // 截止提醒：进入赛事详情时按需弹窗（当天不再提醒走 localStorage）
  maybeShowContestDeadlineRemind(contest);
  const isProblemSet = Boolean(contest?.ongoing);
  const contestBasePath = groupContestScopedPath(group, contest);
  const tabRaw = String(ctx.query.tab || 'problems');
  const showTotalRanking = contest?.show_total_ranking !== false;
  const awardList = await resolveContestAwardListTab(contest, tabRaw, api);
  let tab = (tabRaw === 'rank' && !showTotalRanking)
    || (tabRaw === 'scoring-rules' && contest?.scoring_rules_enabled !== true)
    || (tabRaw === 'award-list' && !awardList.visible)
    ? 'problems'
    : (['problems', 'rank', 'scoring-rules', 'submissions', 'award-list'].includes(tabRaw) ? tabRaw : 'problems');
  // manage-permission 判定（评审 A10 排名豁免 + 产品决策提交记录页签可见性共用）。
  // [评审 F-P2-2] 仅公开组需要查询：私有组无 contest_admin 角色路径（后端
  // getContestAccessRoleWithGroup 仅公开组授予 contest_admin），can_manage 与本地
  // 判定完全等价——高频详情页不再白付一次 API + 后端 3-5 次角色查询
  let contestManagePermission = null;
  if (state.user && group?.is_public) {
    contestManagePermission = await api(`/api/contests/${contestId}/manage-permission`, {
      query: {}
    }).catch(() => null);
  }
  const canManageContestAsAdmin = Boolean(contestManagePermission?.can_manage) && !contest?.ongoing;
  // 提交记录页签可见性：组长/助教/站点管理员/contest_admin（与开放赛事同口径）。
  // [产品决策·A1] isGroupManagerLocal 含助教（巡查员只读管理面），与后端
  // contestId/problemId 分支的 allowAssistant 口径一致
  const canModerateSubmissions = isGroupManagerLocal(group) || isWebsiteAdminLocal() || Boolean(contestManagePermission?.can_manage);
  // [评审 F-P2-1] 封禁是写操作（后端 banSubmission 不含助教）——拆分标志
  const canBanSubmissions = isGroupAdminLocal(group) || isWebsiteAdminLocal() || Boolean(contestManagePermission?.can_manage);
  // [产品语义] 提交记录页签仅管理角色可见：非管理员直达 ?tab=submissions 回落到题目列表
  if (tab === 'submissions' && !canModerateSubmissions) {
    tab = 'problems';
  }
  // 遮蔽判定统一到 services/shared.js（评审 B1：三页同口径，防豁免漂移）
  const contestRankMask = rankingViewMaskStatus(contest, {
    canModerate: canManageContestAsAdmin,
    isGroupManager: isGroupManagerLocal(group),
    isWebsiteAdmin: isWebsiteAdminLocal()
  });
  // "关闭赛题排行榜"（永久封榜）：持续生效不受窗口约束，普通用户不展示赛事排名页签（管理员照常可见）
  const contestRankHidden = contestRankMask.hidden;

  const summary = await getContestStats(contestId, 'summary', {
    problemCount: 0,
    participantCount: 0,
    submissionCount: 0
  });
  // 不变异 summary（getContestStats 返回缓存对象，变异会污染 30s TTL 内所有消费者）
  const displayParticipantCount = Number(summary.participantCount || 0);
  const displaySubmissionCount = Number(summary.submissionCount || 0);
  const canPreviewBeforeStart = isGroupManagerLocal(group);
  const contestNotStartedForViewer = detectContestStatus(contest) === 'upcoming' && !canPreviewBeforeStart;
  const problemMetric = contestProblemMetricLabel(contest, summary, { canPreviewBeforeStart });
  const signupButton = contestSignupButtonMeta(contest, { from: 'groups' });
  const signupButtonHtml = signupButton.visible
    ? `<span data-contest-signup-actions class="is-inline-flex-center-gap6"><span data-contest-signup-cta>${renderContestSignupButton(signupButton, escapeHtml)}</span>${
        signupButton.refreshable
          ? '<button class="btn small" type="button" data-action="refresh-signup" aria-label="刷新报名状态" title="刷新报名状态"><span aria-hidden="true" class="is-rotate-90">↻</span></button>'
          : ''
      }</span>`
    : '';

  let bodyHtml = '';
  let groupSubmissionsBind = null;

  if (tab === 'problems') {
    if (contestNotStartedForViewer) {
      bodyHtml = `<section class="group-panel is-mt-12">
        <div class="group-problem-toolbar">
          <h4>比赛未开始</h4>
        </div>
        <div class="empty">比赛未开始</div>
      </section>`;
    } else {
      const [problems, problemStats] = await Promise.all([
        api(`/api/problems/contest/${contestId}`, {
          query: {}
        }).catch(() => []),
        getContestStats(contestId, 'problem')
      ]);
      const statMap = new Map(problemStats.map((item) => [String(item.problem_id), item]));
      const keyword = String(ctx.query.q || '').trim().toLowerCase();
      // 题目状态排序（实现已抽取到 services/shared.js problemStatusMeta，与公开页一致）
      const orderedProblems = sortProblemsLexicographically(problems)
        .sort((a, b) => problemStatusMeta(a, contest).rank - problemStatusMeta(b, contest).rank);
      const filtered = orderedProblems.filter((problem) => {
        if (!keyword) return true;
        return [problem.title, problem.name, problem.ID].join(' ').toLowerCase().includes(keyword);
      });
      const page = Number(ctx.query.page || 1);
      const size = Number(ctx.query.size || 20);
      const pager = pagination(filtered, page, size);
      pager.rows.forEach((problem) => {
        const problemToken = preferredProblemToken(problem, contestId);
        state.problemContextCache.set(String(problem._id), {
          groupId: String(groupId),
          contestId: String(contestId),
          problemId: String(problem._id),
          problemToken
        });
      });
      bodyHtml = `<section class="group-panel is-mt-12">
        <div class="group-problem-toolbar">
          <h4>${pager.total} 道题目</h4>
          <form id="group-contest-problem-search" class="group-problem-search">
            <span class="group-space-search-icon" aria-hidden="true"></span>
            <input name="q" value="${escapeHtml(ctx.query.q || '')}" placeholder="搜索" />
          </form>
        </div>
        <div class="table-wrap">
          <table class="table group-problem-table">
            ${/*
              题单（ongoing）隐藏"状态"列：problemStatusMeta 对题单恒返回"进行中"，
              整列相同纯噪音（评审 B8，与 open.js 题单分支口径对齐）
            */ ''}
            <thead><tr><th>题目ID</th><th>题名</th>${isProblemSet ? '' : '<th>状态</th>'}<th>难度</th><th>通过率</th><th>通过人数</th><th>尝试人数</th><th>出题时间</th><th>操作</th></tr></thead>
            <tbody>
              ${pager.rows
                .map((problem, index) => {
                  const st = statMap.get(String(problem._id));
                  const attemptCount = Number(st?.attemptCount || 0);
                  const passUserCount = Number(st?.passUserCount || 0);
                  const rate = attemptCount ? `${Math.round((passUserCount / attemptCount) * 100)}%` : '-';
                  const displayId = (pager.current - 1) * pager.size + index + 1;
                  const statusMeta = problemStatusMeta(problem, contest);
                  return `<tr>
                    <td>${displayId}</td>
                    <td class="problem-list-title-cell">${renderProblemListTitle(problem, hashPath(groupProblemScopedPath(group, contest, problem, 'content')))}</td>
                    ${isProblemSet ? '' : `<td><span class="group-status-chip ${statusMeta.key === 'upcoming' ? 'upcoming' : statusMeta.key === 'active' ? 'active' : 'ended'}">${statusMeta.text}</span></td>`}
                    <td>${escapeHtml(problem.difficulty ?? '-')}</td>
                    <td>${rate}</td>
                    <td>${passUserCount}</td>
                    <td>${attemptCount}</td>
                    <td>${fmtDate(problem.create_time || contest?.create_time, true)}</td>
                    <td><a href="${hashPath(groupProblemScopedPath(group, contest, problem, 'content'))}">打开</a></td>
                  </tr>`;
                })
                .join('') || `<tr><td colspan="${isProblemSet ? 8 : 9}" class="empty">暂无题目</td></tr>`}
            </tbody>
          </table>
        </div>
        ${renderFrontPager(
          pager,
          contestBasePath,
          compact({
            tab: undefined,
            q: ctx.query.q || undefined
          })
        )}
      </section>`;
    }
  } else if (tab === 'rank') {
    if (contestRankHidden) {
      bodyHtml = `<section class="group-panel is-mt-12">
        <div class="empty is-empty-frozen">
          <p class="is-frozen-title">🔒 排行榜已关闭</p>
          <p class="is-color-muted">该赛事已关闭赛题排行榜，仅可查看自己的提交记录</p>
        </div>
      </section>`;
    } else {
      const rankingFrozen = contestRankMask.frozen;
      if (rankingFrozen) {
        bodyHtml = `<section class="group-panel is-mt-12">
          <div class="empty is-empty-frozen">
            <p class="is-frozen-title">🔒 排行榜已封榜</p>
            <p class="is-color-muted">赛事结束后公开</p>
          </div>
        </section>`;
      } else {
      const stats = await getContestStats(contestId, null);
      const rankingMode = contest?.ranking_mode === 'num' ? 'num' : 'score';
      const rows = stats
        .map((item) => {
          const score = Number(item?.score);
          return { ...item, score: Number.isFinite(score) ? score : 0 };
        })
        .sort((a, b) => {
          if (rankingMode === 'num') {
            return b.passCount - a.passCount || b.score - a.score || a.submissionCount - b.submissionCount;
          }
          return b.score - a.score || b.passCount - a.passCount || a.submissionCount - b.submissionCount;
        });
      const isTeamRanking = String(contest?.organization_mode || '').trim() === 'team' || String(contest?.organization_mode || '').trim() === 'huawei_team'
        || String(contest?.organization_mode || '').trim() === 'gitcode_team'
        || rows.some((item) => Boolean(item?.team));
      bodyHtml = `<section class="group-panel is-mt-12">
        <div class="table-wrap">
          <table class="table group-problem-table">
            <thead><tr><th>排名</th><th>${isTeamRanking ? '队伍' : '用户'}</th><th>通过题数</th><th>总分</th><th>尝试题数</th><th>提交次数</th></tr></thead>
            <tbody>
              ${rows
                .slice(0, 100)
                .map((item, index) => {
                  const user = item.submitter || item.user || null;
                  const identity = isTeamRanking
                    ? item.team?.team_name || item.team?.name || item.team?.team_id || '-'
                    : rankIdentity(user);
                  return `<tr><td>${index + 1}</td><td>${renderRankIdentityCell(identity, escapeHtml, 'open-problem-rank-identity')}</td><td>${
                    item.passCount
                  }</td><td>${escapeHtml(fmtScore(item.score, 2))}</td><td>${item.attemptCount}</td><td>${item.submissionCount}</td></tr>`;
                })
                .join('') || `<tr><td colspan="6" class="empty">暂无排行</td></tr>`}
            </tbody>
          </table>
        </div>
      </section>`;
      }
    }
  } else if (tab === 'scoring-rules' || tab === 'award-list') {
    const heading = tab === 'award-list' ? '获奖名单' : '评分规则';
    const content = tab === 'award-list' ? awardList.content : String(contest?.scoring_rules_content || '').trim();
    bodyHtml = `<section class="group-panel is-mt-12">
      <div class="group-problem-toolbar"><h4>${heading}</h4></div>
      <div class="open-problem-markdown">
        ${renderProblemDescriptionMarkdown(content, `暂无${heading}`)}
      </div>
    </section>`;
  } else if (tab === 'submissions') {
    // 提交记录页签（产品决策：仅管理角色可见——小组管理员在此查全量提交/封禁作弊，
    // 与开放赛事同款；路由 /:group/:contest/status → tab=submissions 已在 app.js 注册）
    const submissionsResult = await contestSubmissionsTab.render({
      ctx,
      contestId,
      contestGroupId: String(groupId),
      contest,
      // [占位符口径] 公开组不下发组内昵称，搜索提示不虚标（与 contest-screen/detail 同款原则）
      hasGroupNickname: Boolean(group) && !group?.is_public,
      canModerate: canModerateSubmissions,
      canBan: canBanSubmissions,
      makeNav: (extra) => ({
        path: `${contestBasePath}/status`,
        query: compact(extra)
      })
    });
    bodyHtml = submissionsResult.body;
    groupSubmissionsBind = submissionsResult.bindHandlers;
  }

  const html = groupFrontShell(
    group,
    isProblemSet ? 'problems' : 'contests',
    `<section class="group-panel">
      <div class="group-contest-detail-head">
        <div>
          <div class="group-contest-detail-title-row">
	            <h3>${escapeHtml(contest.title || contest.name)}</h3>
	            <span class="group-status-chip ${groupContestStatusMeta(detectContestStatus(contest)).cls}">${
	              groupContestStatusMeta(detectContestStatus(contest)).text
	            }</span>
              ${signupButtonHtml}
	          </div>
          <p>${escapeHtml(contest.desc || '')}</p>
          ${
            isProblemSet
              ? ''
              : `<div class="group-contest-time-line">
            <span>开始时间：<strong>${fmtDate(contest.start_time, true)}</strong></span>
            <span>结束时间：<strong>${fmtDate(contest.end_time, true)}</strong></span>
          </div>`
          }
        </div>
        <div class="group-contest-detail-side">
          <div class="group-overview-stats">
            <span><i class="metric-icon i-problem"></i>${problemMetric}</span>
            <span><i class="metric-icon i-member"></i>${displayParticipantCount} 人答题</span>
            <span><i class="metric-icon i-submit"></i>${displaySubmissionCount} 次提交</span>
          </div>
        </div>
      </div>

      <div class="group-detail-tab-nav">
        <a class="${tab === 'problems' ? 'active' : ''}" ${tab === 'problems' ? 'aria-current="page"' : ''} href="${hashPath(contestBasePath)}">题目列表</a>
        ${showTotalRanking && !contestRankHidden ? `<a class="${tab === 'rank' ? 'active' : ''}" ${tab === 'rank' ? 'aria-current="page"' : ''} href="${hashPath(`${contestBasePath}/ranking`)}">${isProblemSet ? '题单排名' : '赛事排名'}</a>` : ''}
        ${contest?.scoring_rules_enabled === true ? `<a class="${tab === 'scoring-rules' ? 'active' : ''}" ${tab === 'scoring-rules' ? 'aria-current="page"' : ''} href="${hashPath(`${contestBasePath}/scoring-rules`)}">评分规则</a>` : ''}
        ${awardList.visible ? `<a class="${tab === 'award-list' ? 'active' : ''}" ${tab === 'award-list' ? 'aria-current="page"' : ''} href="${hashPath(contestBasePath, { tab: 'award-list' })}">获奖名单</a>` : ''}
        ${canModerateSubmissions ? `<a class="${tab === 'submissions' ? 'active' : ''}" ${tab === 'submissions' ? 'aria-current="page"' : ''} href="${hashPath(`${contestBasePath}/status`)}">提交记录</a>` : ''}
      </div>
    </section>

    ${bodyHtml}`,
    { breadcrumb: `${isProblemSet ? '题单' : '赛事'} / ${contest?.title || contest?.name || ''}` }
  );

	  return {
	    html,
	    bind() {
      if (groupSubmissionsBind) groupSubmissionsBind();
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
      const search = app.querySelector('#group-contest-problem-search');
      if (search) {
        search.addEventListener('submit', (event) => {
          event.preventDefault();
          navTo(
            contestBasePath,
            compact({
              q: search.q.value.trim(),
              page: 1,
              size: Number(ctx.query.size || 20)
            })
          );
        });
      }
    }
  };
}

async function renderGroupCustomModule(ctx) {
  const groupId = ctx.params.groupId;
  if (!/^[0-9a-fA-F]{24}$/.test(String(groupId || '').trim())) {
    navTo('/groups');
    return { html: shellDefault('<main class="page-main"><section class="card section"><p class="section-sub">跳转中…</p></section></main>', { top: 'groups' }) };
  }

  let group;
  try {
    group = await getGroup(groupId);
  } catch (_e) {
    showToast('小组不存在或无权访问', 'error');
    navTo('/groups');
    return { html: shellDefault('<main class="page-main"><section class="card section"><p class="section-sub">跳转中…</p></section></main>', { top: 'groups' }) };
  }

  let data;
  try {
    data = await api(`/api/groups/${groupId}/custom-module`);
  } catch (_e) {
    showToast('加载失败，请稍后重试', 'error');
    navTo(groupPath(group));
    return { html: shellDefault('<main class="page-main"><section class="card section"><p class="section-sub">跳转中…</p></section></main>', { top: 'groups' }) };
  }

  if (data?.enabled !== true) {
    showToast('该模块未开启');
    navTo(groupPath(group));
    return { html: shellDefault('<main class="page-main"><section class="card section"><p class="section-sub">跳转中…</p></section></main>', { top: 'groups' }) };
  }

  const content = data.content || '';
  const moduleName = group.custom_module_name || '自定';

  const html = groupFrontShell(
    group,
    'custom-module',
    `<section class="group-panel">
       <div class="open-problem-markdown">
          ${renderProblemDescriptionMarkdown(content, '暂无内容')}
       </div>
    </section>`,
    { breadcrumb: moduleName }
  );

  return {
    html,
    bind() {
      const markdownEl = app.querySelector('.group-panel .open-problem-markdown');
      if (markdownEl) {
        bindMathTypeset(markdownEl.parentElement || app);
      }
    }
  };
}

  return {
    renderGroups,
    renderGroupOverview,
    renderGroupProblems,
    renderGroupContests,
    renderGroupContestDetail,
    renderGroupCustomModule
  };
}
