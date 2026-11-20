import { showConfirm } from '../theory-constants.js';

export function createGroupAdminOngoingPages(deps) {
  const {
    app,
    state,
    navTo,
    rerenderApp,
    compact,
    preferredToken,
    groupAdminPath,
    groupAdminContestPath,
    adminOpenProblemsPath,
    adminOpenContestPath,
    hashPath,
    escapeHtml,
    fmtDate,
    shellAdmin,
    shellGroupAdmin,
    pagination,
    contestCreatorId,
    contestCreatorLabel,
    listGroupContests,
    renderPager,
    api,
    showToast,
    getUsersByObjectId,
    ensureGroupAdminPage,
    resolvePublicGroupOrGuard,
    normalizeLinkTokenInput,
    isValidUrlToken
  } = deps;

async function renderGroupAdminOngoing(ctx) {
  const inOpenAdminMode = String(ctx.path || '').startsWith('/admin/open-problems');
  let groupId = ctx.params.groupId;
  const keyword = String(ctx.query.q || '').trim().toLowerCase();
  const page = Math.max(1, Number(ctx.query.page || 1));
  const size = Math.max(1, Number(ctx.query.size || 20));
  let group = null;
  if (inOpenAdminMode) {
    const guard = await resolvePublicGroupOrGuard('open-problems');
    if (guard.blocked) return guard.response;
    group = guard.publicGroup;
    groupId = guard.groupId;
  } else {
    const guard = await ensureGroupAdminPage(groupId, 'ongoing', { requireAdmin: true });
    if (guard.blocked) return guard.response;
    group = guard.group;
  }

  const contests = await listGroupContests(groupId);
  const ongoing = contests.filter((item) => item.ongoing);
  const filtered = ongoing.filter((contest) => {
    if (!keyword) return true;
    return [contest.title, contest.name, contest.desc].join(' ').toLowerCase().includes(keyword);
  });
  const contestCreatorMap = await getUsersByObjectId(ongoing.map((contest) => contestCreatorId(contest)));
  const pager = pagination(filtered, page, size);
  const problemCountMap = new Map();
  await Promise.all(
    pager.rows.map(async (contest) => {
      const fallbackCount = Number(contest?.problemCount || contest?.problems?.length || 0);
      const list = await api(`/api/problems/contest/${contest._id}`, {
        query: state.user ? { userId: state.user._id } : {}
      }).catch(() => null);
      const fetchedCount = Array.isArray(list) ? list.length : 0;
      problemCountMap.set(String(contest._id), Math.max(fetchedCount, fallbackCount));
    })
  );
  const listPath = inOpenAdminMode ? adminOpenProblemsPath() : groupAdminPath(group, 'ongoing');
  const ongoingLinkPrefix = inOpenAdminMode ? '/public/' : `/${preferredToken(group || groupId, 'group')}/`;
  const contestManagePath = (contest) =>
    inOpenAdminMode ? `${adminOpenContestPath(contest)}?tab=problems` : groupAdminContestPath(group, contest, 'problems');

  const contentHtml = `<section class="admin-main-drawer drawer-shell drawer-wide">
      <div class="left">
        <div class="toolbar">
          <h3 class="section-title is-mb-0">题单管理</h3>
        </div>
        <div class="toolbar">
          <button class="btn primary small" data-action="focus-create-ongoing">创建题单</button>
          <form id="group-admin-ongoing-search" class="is-flex1-search">
            <input class="field" name="q" value="${escapeHtml(ctx.query.q || '')}" placeholder="输入关键字搜索、过滤" aria-label="搜索题单" />
            <button class="btn small" type="submit">搜索</button>
          </form>
        </div>
        <div class="table-wrap">
          <table class="table">
            <thead><tr><th>题单标题</th><th>题目数</th><th>参与用户数</th><th>更新时间</th><th>创建者</th><th>操作</th></tr></thead>
            <tbody>
              ${pager.rows
                .map(
                  (contest) => `<tr>
                  <td><a href="${hashPath(contestManagePath(contest))}">${escapeHtml(contest.title || contest.name)}</a></td>
                  <td>${Number(problemCountMap.get(String(contest._id)) || contest.problemCount || contest.problems?.length || 0)}</td>
                  <td>${contest.signupCount || 0}</td>
                  <td>${fmtDate(contest.update_time || contest.updatedAt || contest.create_time)}</td>
                  <td>${escapeHtml(contestCreatorLabel(contest, contestCreatorMap))}</td>
                  <td class="is-flex-gap10">
                    <a href="${hashPath(contestManagePath(contest))}">编辑</a>
                    <a href="#" data-action="delete-ongoing" data-contest-id="${contest._id}" data-contest-token="${escapeHtml(preferredToken(contest))}">删除</a>
                  </td>
                </tr>`
                )
                .join('') || '<tr><td colspan="6" class="empty">暂无长期题单</td></tr>'}
            </tbody>
          </table>
        </div>
        ${renderPager(pager, listPath, compact({ q: ctx.query.q || undefined, size }))}
      </div>
      <aside class="right drawer-panel">
        <div class="drawer-static-body">
          <h3 class="section-title is-mb-12">创建题单</h3>
          <form id="group-admin-create-ongoing">
            <div class="form-group"><label class="form-label">题单标题</label><input class="field" name="title" placeholder="请输入题单标题" required /></div>
            <div class="form-group"><label class="form-label">题单链接</label><div class="link-input"><span class="link-prefix">${escapeHtml(
              ongoingLinkPrefix
            )}</span><input class="field" name="name" placeholder="请输入链接标识（小写英文/数字/_/-）" pattern="[a-z0-9][a-z0-9_-]{0,31}" required /></div></div>
            <div class="form-group"><label class="form-label">题单简介</label><textarea class="textarea" name="desc" placeholder="请输入题单简介"></textarea></div>
            <div class="form-group"><label class="form-label">是否展示总排行榜</label>
              <label class="is-inline-flex-center-gap6-mr14"><input type="radio" name="show_total_ranking" value="1" checked />是</label>
              <label class="is-inline-flex-center-gap6"><input type="radio" name="show_total_ranking" value="0" />否</label>
            </div>
          </form>
        </div>
        <div class="drawer-static-foot">
          <button class="btn" type="button" data-action="reset-create-ongoing">取消</button>
          <button class="btn primary" type="submit" form="group-admin-create-ongoing">确定</button>
        </div>
      </aside>
    </section>`;
  const html = inOpenAdminMode
    ? shellAdmin(contentHtml, 'open-problems', { publicGroup: group })
    : shellGroupAdmin(contentHtml, 'ongoing', groupId, group.title || group.name, { group });

  return {
    html,
    bind() {
      const searchForm = app.querySelector('#group-admin-ongoing-search');
      if (searchForm) {
        searchForm.addEventListener('submit', (event) => {
          event.preventDefault();
          navTo(listPath, {
            q: searchForm.q.value.trim()
          });
        });
      }

      const drawerRoot = app.querySelector('.admin-main-drawer.drawer-shell');
      const openDrawer = () => {
        if (drawerRoot) drawerRoot.classList.add('drawer-open');
      };
      const closeDrawer = () => {
        if (drawerRoot) drawerRoot.classList.remove('drawer-open');
      };

      const createForm = app.querySelector('#group-admin-create-ongoing');
      if (createForm) {
        // [评审 U-P2-1] 提交按钮在 <form> 外部（form 属性关联），改用 document 级选择器
        const createSubmitBtn = app.querySelector('button[form="group-admin-create-ongoing"]');
        createForm.addEventListener('submit', async (event) => {
          event.preventDefault();
          const title = createForm.title.value.trim();
          const ongoingName = normalizeLinkTokenInput(createForm.name.value, ongoingLinkPrefix).toLowerCase();
          if (!title || !ongoingName) {
            showToast('请填写题单标题与链接标识', 'error');
            if (!title) {
              createForm.title.focus();
            } else {
              createForm.name.focus();
            }
            return;
          }
          if (!isValidUrlToken(ongoingName)) {
            showToast('题单URL仅支持小写英文字母、数字、_、-，且不能以符号开头', 'error', 10000);
            createForm.name.focus();
            return;
          }
          createForm.name.value = ongoingName;
          if (createSubmitBtn) createSubmitBtn.disabled = true;
          try {
            await api('/api/contests', {
              method: 'POST',
              data: {
                group_id: groupId,
                name: ongoingName,
                title,
                desc: createForm.desc.value.trim(),
                ranking_mode: 'score',
                show_total_ranking: createForm.show_total_ranking.value !== '0',
                ongoing: true,
                signup_required: false
              }
            });
            showToast('题单创建成功');
            closeDrawer();
            rerenderApp();
          } catch (error) {
            showToast(error.message || '创建失败', 'error', 10000);
          } finally {
            if (createSubmitBtn) createSubmitBtn.disabled = false;
          }
        });

        const resetBtn = app.querySelector('[data-action="reset-create-ongoing"]');
        if (resetBtn) {
          resetBtn.addEventListener('click', () => {
            createForm.reset();
            closeDrawer();
          });
        }

        const focusBtn = app.querySelector('[data-action="focus-create-ongoing"]');
        if (focusBtn) {
          focusBtn.addEventListener('click', () => {
            openDrawer();
            createForm.title.focus();
          });
        }
      }

      app.querySelectorAll('[data-action="delete-ongoing"]').forEach((button) => {
        button.addEventListener('click', async (event) => {
          event.preventDefault();
          // [评审 U-P3-10] 与全站确认弹窗统一（原生 confirm 无焦点管理/样式脱离体系）
          if (!await showConfirm('确认删除该题单？')) return;
          try {
            await api(`/api/contests/${button.dataset.contestId}`, {
              method: 'DELETE',
              query: {}
            });
            showToast('题单已删除');
            // [评审 F-P2-3] 同时清 _id 键与 token（name）键——只删 _id 键会让 token 键
            // 命中旧对象，经 /#:group/:deletedName 访问时渲染已删除题单的僵尸页
            // （与 contest-detail.js 的删除/更新同款两键清理对齐）
            state.contestCache.delete(String(button.dataset.contestId || ''));
            state.contestCache.delete(String(button.dataset.contestToken || ''));
            rerenderApp();
          } catch (error) {
            showToast(error.message || '删除失败', 'error');
          }
        });
      });
    }
  };
}

  return {
    renderGroupAdminOngoing
  };
}
