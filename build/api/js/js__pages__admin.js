import foundation from '../foundation.js';
import { rankIdentity, renderRankIdentityCell } from '../core/shared.js';
import { buildProblemRows, buildProblemFormHtml, bindProblemForm } from './theory-problem-form.js';
import { QUESTION_TYPE_LABELS, trapModalFocus, showConfirm } from './theory-constants.js';
import { renderSubmissionBanAction, renderSubmissionBanModal, bindSubmissionBanModal } from './submission-ban.js';

// 非法 URL 参数的提示去重（评审 B8）：同一参数组合会话内只提示一次
const dismissedParamToasts = new Set();
// [评审 A-P3-9] 容量上限：key 含用户可控自由文本，防长会话无界增长
const dismissedParamToastsCap = () => { if (dismissedParamToasts.size > 100) dismissedParamToasts.clear(); };

export function createAdminPages(extraDeps = {}) {
  const deps = { ...foundation, ...extraDeps };
  const {
    app,
    state,
    normalizeDateInputValue,
    navTo,
    rerenderApp,
    compact,
    strictSearchMatchAny,
    preferredProblemToken,
    clearGroupCache,
    problemSubmissionPath,
    groupAdminPath,
    groupPath,
    hashPath,
    escapeHtml,
    fmtDate,
    topActive,
    shellDefault,
    profileAvatar,
    shellAdmin,
    shellGroupAdmin,
    pagination,
    isGroupManagerLocal,
    isWebsiteAdminLocal,
    isGroupAdminLocal,
    noPermissionHtml,
    ensureAuthedUserPage,
    renderFrontPager,
    statusKey,
    backendStatusText,
    api,
    showToast,
    getGroup,
    getUsersByObjectId,
    getPublicGroupCached,
    canHandleMessage,
    renderPager,
    openOverlayModal,
    closeOverlayModal
  } = deps;

function adminGuard(active, message) {
  return {
    html: shellAdmin(noPermissionHtml(message), active),
    bind() {}
  };
}

async function ensureGroupAdminPage(groupId, active, options = {}) {
  const auth = ensureAuthedUserPage();
  if (auth) return { blocked: true, response: auth };
  const group = await getGroup(groupId);
  const requireAdmin = Boolean(options.requireAdmin);
  if (group?.is_public) {
    return {
      blocked: true,
      response: {
        html: shellDefault(
          `<main class="page-main">${noPermissionHtml('公共小组管理界面已关闭，请在超级后台编辑开放题库与开放赛事')}</main>`,
          { top: 'groups' }
        ),
        bind() {}
      }
    };
  }
  const isAdmin = isGroupAdminLocal(group);
  const isManager = isGroupManagerLocal(group);
  const canAccess = requireAdmin ? isAdmin : isManager;
  if (!canAccess) {
    const message = requireAdmin && isManager && !isAdmin ? '助教无权编辑赛事和题单' : '你不是该小组管理成员';
    return {
      blocked: true,
      response: {
        html: shellGroupAdmin(noPermissionHtml(message), active, groupId, group.title || group.name, { group }),
        bind() {}
      }
    };
  }
  return { blocked: false, group, isAdmin, isManager };
}

// ObjectId 前 4 字节（8 位十六进制）= UTC 秒时间戳
function objectIdTime(id) {
  const ts = parseInt(String(id || '').slice(0, 8), 16);
  return Number.isFinite(ts) ? new Date(ts * 1000) : null;
}

// 创建时间统一兜底口径：create_time → 管理员/助教最早加入时间 → ObjectId 时间
function groupCreateTime(group) {
  if (group?.create_time) return group.create_time;
  const users = Array.isArray(group?.users) ? group.users : [];
  const anchor = users.find((u) => Number(u.privilege) === 0) || users.find((u) => Number(u.privilege) <= 1) || users[0];
  if (anchor?.join_time) return anchor.join_time;
  return objectIdTime(group?._id);
}

// 标签管理表格「二级标签」列：多个用 / 分隔，无则 -，超过 20 字符省略 …（前端约定值）
const SUB_TAG_COLUMN_MAX = 20;
function subTagColumnText(children) {
  const names = (Array.isArray(children) ? children : []).map((c) => String(c?.name || '').trim()).filter(Boolean);
  if (!names.length) return '-';
  const joined = names.join('/');
  return joined.length > SUB_TAG_COLUMN_MAX ? `${joined.slice(0, SUB_TAG_COLUMN_MAX)}…` : joined;
}
function subTagColumnFull(children) {
  return (Array.isArray(children) ? children : []).map((c) => String(c?.name || '').trim()).filter(Boolean).join('/') || '-';
}

async function renderAdminGroups(ctx) {
  const auth = ensureAuthedUserPage();
  if (auth) return auth;
  if (!isWebsiteAdminLocal()) return adminGuard('groups', '仅站点管理员可访问');
  const publicGroup = await getPublicGroupCached();

  const tabRaw = String(ctx.query.tab || '').trim();
  const reviewFlag = String(ctx.query.review || '').trim().toLowerCase() === 'pending';
  const tab = ['edit', 'review', 'tags'].includes(tabRaw) ? tabRaw : (reviewFlag ? 'review' : 'edit');

  const page = Math.max(1, Number(ctx.query.page) || 1);
  const ADMIN_GROUP_SIZES = [8, 16, 64];
  const sizeRaw = Number(ctx.query.size || 8);
  const size = ADMIN_GROUP_SIZES.includes(sizeRaw) ? sizeRaw : 8;
  const q = String(ctx.query.q || '').trim();

  const tabBtn = (key, label) => {
    // 切换 tab 时保留搜索词与每页条数，避免跨 tab 操作状态丢失
    const query = new URLSearchParams(compact({ tab: key, q: ctx.query.q || undefined, size: String(size) })).toString();
    return `<a class="pb-tab-btn ${tab === key ? 'active' : ''}" href="${hashPath('/admin/groups')}?${query}"${tab === key ? ' aria-current="page"' : ''}>${label}</a>`;
  };
  const tabsToolbar = `<div class="toolbar"><div class="is-flex-center-gap10">${tabBtn('edit', '小组编辑与查看')}${tabBtn('review', '小组申请审核')}${tabBtn('tags', '小组标签管理')}</div></div>`;

  // ===== 标签管理 =====
  if (tab === 'tags') {
    let tagsError = false;
    const [tagsResp, rulesResp] = await Promise.all([
      api('/api/group-tags/admin').catch(() => { tagsError = true; return null; }),
      api('/api/group-tags/rules').catch(() => null)
    ]);
    const list = Array.isArray(tagsResp) ? tagsResp : [];
    const rules = rulesResp && typeof rulesResp === 'object' ? rulesResp : {};
    const MAX_TAGS = Number(rules.maxTopTags ?? 15);
    const MAX_SUB = Number(rules.maxSubTags ?? 15);
    const TAG_LEN = Number(rules.tagNameLen ?? 4);
    const SUB_MIN = Number(rules.subNameMinLen ?? 1);
    const SUB_MAX = Number(rules.subNameMaxLen ?? 6);
    // 优先用后端下发的正则源（含汉字范围），避免前端再硬编码字符类
    const tagNameRe = new RegExp(rules.tagPattern || `^[\\u4e00-\\u9fa5]{${TAG_LEN}}$`);
    const subNameRe = new RegExp(rules.subPattern || `^[\\u4e00-\\u9fa5]{${SUB_MIN},${SUB_MAX}}$`);
    const atLimit = list.length >= MAX_TAGS;
    const tagRows = list
      .map(
        (t) => `<tr>
        <td class="ann-title-cell">${escapeHtml(t.name)}</td>
        <td class="ann-title-cell" title="${escapeHtml(subTagColumnFull(t.children))}">${escapeHtml(subTagColumnText(t.children))}</td>
        <td>${Number(t.usage_all ?? t.usage ?? 0)}</td>
        <td class="ann-actions"><button class="btn small" type="button" data-action="edit-tag" data-id="${escapeHtml(String(t._id))}">编辑</button><button class="btn small is-danger" type="button" data-action="del-tag" data-id="${escapeHtml(String(t._id))}">删除</button></td>
      </tr>`
      )
      .join('');
    const tbodyHtml = tagsError
      ? '<tr><td colspan="4" class="empty">标签加载失败，请稍后重试 <button type="button" class="btn small" data-action="retry-tags">重试</button></td></tr>'
      : (tagRows || '<tr><td colspan="4" class="empty">暂无标签</td></tr>');
    const contentHtml = `<section class="admin-main-drawer drawer-shell drawer-wide tags-shell">
      <div class="left">
        <h3 class="section-title">小组管理</h3>
        ${tabsToolbar}
        <div class="toolbar"><button class="btn primary small" type="button" data-action="add-tag" ${atLimit || tagsError ? 'disabled' : ''}>新增标签</button><span class="section-sub is-margin-0">最多 ${MAX_TAGS} 个，名称须为 ${TAG_LEN} 个汉字</span></div>
        <div class="table-wrap"><table class="table super-admin-table tag-admin-table"><thead><tr><th>标签</th><th>二级标签</th><th title="含已发布与未发布(pending)小组；与删除拦截口径一致">引用小组数</th><th>操作</th></tr></thead><tbody>${tbodyHtml}</tbody></table></div>
      </div>
      <aside class="right drawer-panel" role="dialog" aria-modal="true" aria-labelledby="gt-form-title">
        <div class="drawer-static-body">
          <h3 class="section-title is-mb-12" id="gt-form-title" data-role="gt-form-title">新增标签</h3>
          <form id="gt-form" class="tag-admin-form">
            <div class="form-group"><label class="form-label" for="gt-name">标签名称（${TAG_LEN} 个汉字）</label><input class="field" id="gt-name" name="name" maxlength="${TAG_LEN}" placeholder="如：高校课程" required /></div>
            <div class="form-group">
              <label class="form-label">二级标签设置（${SUB_MAX} 个汉字以内，最多 ${MAX_SUB} 个）</label>
              <div class="gt-children" data-role="gt-children"></div>
              <button class="btn small" type="button" data-action="gt-add-child" data-role="gt-add-child">+ 新增二级标签</button>
            </div>
          </form>
        </div>
        <div class="drawer-static-foot">
          <button class="btn" type="button" data-action="gt-cancel">取消</button>
          <button class="btn primary" type="submit" form="gt-form">保存</button>
        </div>
      </aside>
    </section>`;
    return {
      html: shellAdmin(contentHtml, 'groups', { publicGroup }),
      bind() {
        const drawerRoot = app.querySelector('.tags-shell');
        const form = app.querySelector('#gt-form');
        const nameInput = app.querySelector('#gt-name');
        const titleEl = app.querySelector('[data-role="gt-form-title"]');
        const childrenWrap = app.querySelector('[data-role="gt-children"]');
        const addChildBtn = app.querySelector('[data-role="gt-add-child"]');
        if (!drawerRoot || !form) return;
        let editingId = '';
        let editingChildren = [];
        const reload = () => rerenderApp();
        // 保存/删除成功后 rerender 会替换触发按钮，需在重渲染后再归还焦点到“新增标签”
        const reloadWithFocus = () => { reload(); setTimeout(() => { try { app.querySelector('[data-action="add-tag"]')?.focus(); } catch { /* ignore */ } }, 0); };
        const childRows = () => Array.from(childrenWrap?.querySelectorAll('.gt-child-row') || []);
        const refreshAddChildState = () => { if (addChildBtn) addChildBtn.disabled = childRows().length >= MAX_SUB; };
        const addChildRow = (value = '', id = '') => {
          if (!childrenWrap) return;
          if (childRows().length >= MAX_SUB) { showToast(`二级标签最多 ${MAX_SUB} 个`, 'error'); return; }
          const row = document.createElement('div');
          row.className = 'gt-child-row';
          if (id) row.dataset.id = id;
          const delLabel = `删除二级标签${value ? ' ' + String(value) : ''}`;
          row.innerHTML = `<input class="field gt-child-input" maxlength="${SUB_MAX}" aria-label="二级标签名称" placeholder="如：西南地区" value="${escapeHtml(String(value))}" /><button class="btn small is-flex-shrink-0" type="button" data-action="gt-del-child" aria-label="${escapeHtml(delLabel)}">删除</button>`;
          row.querySelector('[data-action="gt-del-child"]').addEventListener('click', () => { row.remove(); refreshAddChildState(); });
          childrenWrap.appendChild(row);
          refreshAddChildState();
        };
        const renderChildren = (children) => {
          if (!childrenWrap) return;
          childrenWrap.innerHTML = '';
          (Array.isArray(children) ? children : []).forEach((c) => addChildRow(c.name || '', c._id ? String(c._id) : ''));
          refreshAddChildState();
        };
        let formTrigger = null;
        // 焦点陷阱只作用于右侧抽屉面板（不含左侧表格），避免 Tab 跳到被遮罩的表格按钮
        const drawerPanel = drawerRoot.querySelector('.right.drawer-panel') || drawerRoot;
        const leftPane = drawerRoot.querySelector('.left');
        const sidePane = app.querySelector('.admin-side');
        let onHash = null;
        // 若存在更高层确认框（showConfirm），抽屉的 trap 不处理按键，避免 Esc 同时关闭确认框与抽屉
        const trapHandler = (e) => { if (document.querySelector('.is-confirm-overlay')) return; trapModalFocus(drawerPanel, e, closeForm); };
        const openForm = (item) => {
          editingId = item ? String(item._id) : '';
          editingChildren = item && Array.isArray(item.children) ? item.children : [];
          formTrigger = document.activeElement;
          form.reset();
          if (nameInput) nameInput.value = item ? item.name : '';
          if (titleEl) titleEl.textContent = item ? '编辑标签' : '新增标签';
          renderChildren(item ? item.children : []);
          drawerRoot.classList.add('drawer-open');
          // 背景完全惰性化（左侧表格 + 侧栏导航），焦点/读屏仅停留在抽屉内
          if (leftPane) leftPane.setAttribute('inert', '');
          if (sidePane) sidePane.setAttribute('inert', '');
          document.removeEventListener('keydown', trapHandler);
          document.addEventListener('keydown', trapHandler);
          // 路由切换时清理监听/inert（否则监听残留、且抽屉随页面消失但状态未复位）
          if (!onHash) {
            onHash = () => closeForm();
            window.addEventListener('hashchange', onHash, { once: true });
          }
          setTimeout(() => nameInput?.focus(), 0);
        };
        const closeForm = () => {
          drawerRoot.classList.remove('drawer-open');
          if (leftPane) leftPane.removeAttribute('inert');
          if (sidePane) sidePane.removeAttribute('inert');
          document.removeEventListener('keydown', trapHandler);
          if (onHash) { window.removeEventListener('hashchange', onHash); onHash = null; }
          // 关闭后归还焦点到实际触发按钮（新增或某条编辑）
          try { (formTrigger && formTrigger.isConnected ? formTrigger : app.querySelector('[data-action="add-tag"]'))?.focus(); } catch { /* ignore */ }
        };
        // 点击遮罩背景（抽屉壳空余区）关闭抽屉；点击左栏触发按钮/抽屉面板内不关闭
        drawerRoot.addEventListener('click', (e) => {
          if (!drawerRoot.classList.contains('drawer-open')) return;
          if (leftPane && leftPane.contains(e.target)) return;
          if (drawerPanel && drawerPanel.contains(e.target)) return;
          closeForm();
        });
        app.querySelector('[data-action="retry-tags"]')?.addEventListener('click', () => rerenderApp());
        app.querySelector('[data-action="add-tag"]')?.addEventListener('click', () => openForm(null));
        addChildBtn?.addEventListener('click', () => addChildRow(''));
        app.querySelector('[data-action="gt-cancel"]')?.addEventListener('click', closeForm);
        const submitBtn = app.querySelector('button[type="submit"][form="gt-form"]');
        form.addEventListener('submit', async (e) => {
          e.preventDefault();
          const name = String(nameInput?.value || '').trim();
          if (!tagNameRe.test(name)) { showToast(`标签名必须是 ${TAG_LEN} 个汉字`, 'error'); return; }
          const childEntries = childRows()
            .map((row) => ({ _id: row.dataset.id || undefined, name: String(row.querySelector('.gt-child-input')?.value || '').trim() }))
            .filter((c) => c.name);
          const childNames = childEntries.map((c) => c.name);
          if (childNames.some((cn) => !subNameRe.test(cn))) { showToast(`二级标签名必须是 ${SUB_MAX} 个汉字以内`, 'error', 10000); return; }
          if (new Set(childNames).size !== childNames.length) { showToast('二级标签名不能重复', 'error', 10000); return; }
          // 编辑时若移除了已有二级标签，先确认（这些二级所在小组将变为未分类）
          if (editingId) {
            const keptIds = new Set(childEntries.map((c) => c._id).filter(Boolean).map(String));
            const removed = editingChildren.filter((c) => c && c._id && !keptIds.has(String(c._id)));
            if (removed.length && !(await showConfirm(`将移除 ${removed.length} 个二级标签，使用它们的小组其二级标签会变为「未分类」（一级标签保留），确认保存？`))) return;
          }
          if (submitBtn) submitBtn.disabled = true;
          try {
            let cleared = 0;
            if (editingId) {
              const resp = await api(`/api/group-tags/${editingId}`, { method: 'PUT', data: { name, children: childEntries } });
              cleared = Number(resp?.cleared_groups || 0);
            } else {
              await api('/api/group-tags', { method: 'POST', data: { name, children: childEntries } });
            }
            showToast(cleared > 0 ? `标签已更新，${cleared} 个小组已变为「未分类」` : (editingId ? '标签已更新' : '标签已新增'));
            closeForm(); reloadWithFocus();
          } catch (error) { showToast(error.message || '保存失败', 'error', 10000); }
          finally { if (submitBtn) submitBtn.disabled = false; }
        });
        app.querySelectorAll('[data-action="edit-tag"]').forEach((btn) => {
          btn.addEventListener('click', () => { const item = list.find((t) => String(t._id) === btn.dataset.id); if (item) openForm(item); });
        });
        app.querySelectorAll('[data-action="del-tag"]').forEach((btn) => {
          btn.addEventListener('click', async () => {
            const id = btn.dataset.id;
            const item = list.find((t) => String(t._id) === id);
            const name = item ? item.name : '该标签';
            const usageAll = Number(item?.usage_all ?? item?.usage ?? 0);
            const confirmMsg = usageAll > 0
              ? `当前有 ${usageAll} 个小组使用「${name}」，删除后这些小组将变为“未分类”，确认删除？`
              : `确认删除标签「${name}」？`;
            if (!(await showConfirm(confirmMsg))) return;
            try {
              await api(`/api/group-tags/${id}`, { method: 'DELETE', query: usageAll > 0 ? { force: 1 } : {} });
              showToast('标签已删除'); reloadWithFocus();
            } catch (error) {
              const inUse = error?.status === 409 || error?.payload?.code === 'IN_USE';
              if (inUse) {
                const affected = Number(error?.payload?.usage || 0);
                if (await showConfirm(`当前有 ${affected} 个小组（含未发布）正在使用该标签，删除后这些小组将变为“未分类”，确认删除？`)) {
                  try { await api(`/api/group-tags/${id}`, { method: 'DELETE', query: { force: 1 } }); showToast('标签已删除，相关小组已变为未分类'); reloadWithFocus(); }
                  catch (e2) { showToast(e2.message || '删除失败', 'error', 10000); }
                }
              } else { showToast(error.message || '删除失败', 'error', 10000); }
            }
          });
        });
      }
    };
  }

  // ===== 数据（编辑与查看 / 申请审核）=====
  let closeLoadError = false;
  const closeReviewResp = await api('/api/messages', {
    query: { userId: state.user?._id, type: 'group_close_review', withCount: 1, skip: 0, limit: 200 }
  }).catch(() => { closeLoadError = true; return { list: [], total: 0 }; });
  const closeListRaw = Array.isArray(closeReviewResp) ? closeReviewResp : closeReviewResp?.list || [];
  const pendingCloseList = closeListRaw.filter((msg) => canHandleMessage(msg));
  const pendingCloseIds = new Set(pendingCloseList.map((msg) => String(msg?.payload?.groupId || '')).filter(Boolean));

  let groupsLoadError = false;
  const groupsResp = await api('/api/groups', { query: compact({ includeAll: 1, withCounts: tab === 'edit' ? 1 : undefined }) }).catch(() => { groupsLoadError = true; return []; });
  const allGroups = (Array.isArray(groupsResp) ? groupsResp : []).filter((g) => !g?.is_public);

  let rows = [];
  let headHtml = '';
  let isReview = false;

  if (tab === 'review') {
    isReview = true;
    const pendingGroups = allGroups.filter((g) => String(g.review_status || '').toLowerCase() === 'pending');
    const filteredClose = pendingCloseList.filter((msg) => {
      if (!q) return true;
      const pl = msg?.payload || {};
      return [pl.groupTitle, pl.groupName, msg?.title, msg?.content, pl.groupId].join(' ').toLowerCase().includes(q.toLowerCase());
    });
    const closeRequesterMap = await getUsersByObjectId(
      filteredClose.map((m) => m?.payload?.requesterUserId).filter((v) => v !== undefined && v !== null && String(v).trim() !== '')
    );
    const createRows = pendingGroups
      .filter((g) => !q || [g.title, g.name, g.desc, g.ID, g._id].join(' ').toLowerCase().includes(q.toLowerCase()))
      .map((group) => {
        const groupId = String(group?._id || group?.ID || '').trim();
        return {
          time: groupCreateTime(group), typeLabel: '创建', name: group.title || group.name || '-',
          summary: group.desc || '创建小组申请', requester: group.creator_nickname || '-',
          actions: `<a href="${hashPath(groupAdminPath(groupId, 'settings'))}">查看</a><a href="#" data-action="review-group" data-group-id="${escapeHtml(groupId)}" data-group-name="${escapeHtml(group.name || '')}" data-status="approved">通过</a><a href="#" data-action="review-group" data-group-id="${escapeHtml(groupId)}" data-group-name="${escapeHtml(group.name || '')}" data-status="rejected">拒绝</a>`
        };
      });
    const closeRows = filteredClose.map((msg) => {
      const pl = msg?.payload || {};
      const groupId = String(pl.groupId || '').trim();
      const requester = closeRequesterMap.get(String(pl.requesterUserId || ''));
      return {
        time: msg?.create_time, typeLabel: '关闭', name: pl.groupTitle || pl.groupName || '未知小组',
        summary: msg?.content || '小组关闭申请', requester: requester?.nickname || requester?.email || '-',
        actions: `${groupId ? `<a href="${hashPath(groupAdminPath(groupId, 'settings'))}">查看</a>` : ''}<a href="#" data-action="review-group-close" data-msg-id="${escapeHtml(msg?._id || '')}" data-msg-action="approve" data-group-id="${escapeHtml(groupId)}" data-group-name="${escapeHtml(pl.groupName || '')}">通过</a><a href="#" data-action="review-group-close" data-msg-id="${escapeHtml(msg?._id || '')}" data-msg-action="reject" data-group-id="${escapeHtml(groupId)}" data-group-name="${escapeHtml(pl.groupName || '')}">拒绝</a>`
      };
    });
    rows = [...createRows, ...closeRows].sort((a, b) => new Date(b.time || 0).getTime() - new Date(a.time || 0).getTime());
    headHtml = '<tr><th>审核类型</th><th>小组名称</th><th>说明</th><th>提交时间</th><th>提交人</th><th>操作</th></tr>';
  } else {
    rows = allGroups
      // 历史小组可能缺 review_status 字段，视为已通过；rejected 也纳入编辑 tab（此前拆分 tab 后被两边遗漏），避免后台不可见
      .filter((g) => { const st = String(g.review_status || '').toLowerCase(); return !st || st === 'approved' || st === 'rejected'; })
      .filter((g) => !q || [g.title, g.name, g.desc, g.ID, g._id].join(' ').toLowerCase().includes(q.toLowerCase()))
      .map((group) => {
        const groupId = String(group._id || '').trim();
        const closing = pendingCloseIds.has(groupId);
        const countsDegraded = group.counts_degraded === true;
        return {
          group, groupId,
          name: group.title || group.name || '-', desc: group.desc || '-',
          users: group.users?.length || 0,
          events: countsDegraded ? '—' : Number(group.event_count || 0),
          problemsets: countsDegraded ? '—' : Number(group.problemset_count || 0),
          totalContests: Number(group.contest_count ?? (Number(group.event_count || 0) + Number(group.problemset_count || 0))),
          problems: countsDegraded ? '—' : Number(group.problem_count || 0),
          time: groupCreateTime(group), creator: group.creator_nickname || '-',
          statusLabel: (String(group.review_status || '').toLowerCase() === 'rejected') ? '已拒绝' : (closing ? '申请关闭中' : (group.hidden ? '仅成员可见' : '正常展示')),
          statusCls: (String(group.review_status || '').toLowerCase() === 'rejected') ? 'danger' : (closing ? 'warning' : (group.hidden ? 'ghost' : 'success'))
        };
      });
    headHtml = '<tr><th>小组名称</th><th>小组描述</th><th>加入用户数</th><th>赛事/题单</th><th>题目数</th><th>创建时间</th><th>创建者</th><th>状态</th><th>操作</th></tr>';
  }

  const pager = pagination(rows, page, size);

  const rowsHtml = isReview
    ? (pager.rows.map((item) => `<tr>
        <td><span class="pill ${item.typeLabel === '关闭' ? 'danger' : 'warning'}">${escapeHtml(item.typeLabel)}</span></td>
        <td>${escapeHtml(item.name || '-')}</td>
        <td>${escapeHtml(item.summary || '-')}</td>
        <td>${fmtDate(item.time)}</td>
        <td>${escapeHtml(item.requester || '-')}</td>
        <td class="super-admin-action-cell">${item.actions || ''}</td>
      </tr>`).join('') || (groupsLoadError ? '<tr><td colspan="6" class="empty">小组数据加载失败，请稍后重试 <button type="button" class="btn small" data-action="retry-groups">重试</button></td></tr>' : '<tr><td colspan="6" class="empty">暂无待审核数据</td></tr>'))
    : (pager.rows.map((r) => `<tr>
        <td>
          <div class="super-admin-group-cell">
            <img class="small-avatar" src="${escapeHtml(profileAvatar({ ID: r.group?.ID || r.groupId }))}" alt="group" />
            <a class="super-admin-group-name" href="${hashPath(groupPath(r.group))}">${escapeHtml(r.name)}</a>
          </div>
        </td>
        <td title="${escapeHtml(r.desc || '')}">${escapeHtml(r.desc)}</td>
        <td>${r.users}</td>
        <td>${r.events} / ${r.problemsets}</td>
        <td>${r.problems}</td>
        <td title="${escapeHtml(fmtDate(r.time))}">${escapeHtml(fmtDate(r.time, false))}</td>
        <td title="${escapeHtml(r.creator)}">${escapeHtml(r.creator)}</td>
        <td><span class="pill ${r.statusCls}">${r.statusLabel}</span></td>
        <td class="super-admin-action-cell"><a href="${hashPath(groupPath(r.group))}">查看</a><a href="${hashPath(groupAdminPath(r.groupId, 'settings'))}">编辑</a><a href="#" class="is-danger" data-action="delete-group" data-group-id="${escapeHtml(r.groupId)}" data-group-name="${escapeHtml(r.name)}" data-events="${Number(r.totalContests || 0)}">删除</a></td>
      </tr>`).join('') || (groupsLoadError ? '<tr><td colspan="9" class="empty">小组数据加载失败，请稍后重试 <button type="button" class="btn small" data-action="retry-groups">重试</button></td></tr>' : '<tr><td colspan="9" class="empty">暂无小组数据</td></tr>'));

  const searchHtml = `<div class="toolbar"><form id="admin-group-search" class="super-admin-sub-filter"><div class="super-admin-sub-left"><span class="super-admin-search-icon" aria-hidden="true"></span><input class="field super-admin-sub-input" name="q" value="${escapeHtml(ctx.query.q || '')}" placeholder="请输入关键字搜索" aria-label="搜索关键字" /></div><input type="hidden" name="tab" value="${tab}" /><button class="icon-btn super-admin-refresh-btn" type="submit" aria-label="搜索"></button></form></div>`;
  const tableHtml = `<div class="table-wrap"><table class="table super-admin-table super-admin-table-groups ${isReview ? 'is-review' : 'is-edit'}"><thead>${headHtml}</thead><tbody>${rowsHtml}</tbody></table></div>`;
  const pagerHtml = renderFrontPager({ total: pager.total, pages: pager.pages, current: pager.current, size: pager.size }, '/admin/groups', compact({ q: ctx.query.q || '', tab }), [8, 16, 64]);

  const closeErrorHint = closeLoadError
    ? '<p class="form-hint is-form-hint-tertiary">关闭申请状态加载失败：审核列表可能缺少「关闭」项、编辑列表的「申请关闭中」状态可能不准，请刷新重试。</p>'
    : '';
  const contentHtml = `${searchHtml}${closeErrorHint}${tableHtml}${pagerHtml}`;
  return {
    html: shellAdmin(`<section class="admin-main-drawer drawer-shell"><div class="left"><h3 class="section-title">小组管理</h3>${tabsToolbar}${contentHtml}</div></section>`, 'groups', { publicGroup }),
    bind() {
      const form = app.querySelector('#admin-group-search');
      if (form) {
        form.addEventListener('submit', (event) => {
          event.preventDefault();
          navTo('/admin/groups', compact({ q: form.q.value.trim(), tab, page: 1, size }));
        });
      }
      app.querySelectorAll('[data-action="review-group"]').forEach((button) => {
        button.addEventListener('click', async (event) => {
          event.preventDefault();
          try {
            await api(`/api/groups/${button.dataset.groupId}`, { method: 'PUT', data: { review_status: button.dataset.status } });
            clearGroupCache(button.dataset.groupId || ''); clearGroupCache(button.dataset.groupName || '');
            showToast('审核状态已更新'); rerenderApp();
          } catch (error) { showToast(error.message || '操作失败', 'error'); }
        });
      });
      app.querySelectorAll('[data-action="review-group-close"]').forEach((button) => {
        button.addEventListener('click', async (event) => {
          event.preventDefault();
          try {
            await api(`/api/messages/${button.dataset.msgId}/action`, { method: 'POST', data: { userId: state.user._id, action: button.dataset.msgAction } });
            clearGroupCache(button.dataset.groupId || ''); clearGroupCache(button.dataset.groupName || '');
            showToast('审核状态已更新'); rerenderApp();
          } catch (error) { showToast(error.message || '操作失败', 'error'); }
        });
      });
      app.querySelector('[data-action="retry-groups"]')?.addEventListener('click', () => rerenderApp());
      app.querySelectorAll('[data-action="delete-group"]').forEach((a) => {
        a.addEventListener('click', async (event) => {
          event.preventDefault();
          const name = a.dataset.groupName || '该小组';
          if (!(await showConfirm(`确认删除小组「${name}」？此操作不可恢复。`))) return;
          try {
            await api(`/api/groups/${a.dataset.groupId}`, { method: 'DELETE' });
            clearGroupCache(a.dataset.groupId || ''); clearGroupCache(name);
            showToast('小组已删除'); rerenderApp();
          } catch (error) {
            // 以后端为准：仍有赛事/题单时返回 409 GROUP_NOT_EMPTY（不再依赖前端可能缺失的计数）
            const notEmpty = error?.status === 409 || error?.payload?.code === 'GROUP_NOT_EMPTY';
            const count = Number(error?.payload?.contests ?? a.dataset.events ?? 0);
            if (notEmpty) {
              showToast(`该小组下仍有 ${count} 个赛事或题单，请先在组内移除后再删除`, 'error', 10000);
            } else {
              showToast(error.message || '删除失败', 'error', 10000);
            }
          }
        });
      });
    }
  };
}


async function renderAdminSubmissions(ctx) {
  const auth = ensureAuthedUserPage();
  if (auth) return auth;
  if (!isWebsiteAdminLocal()) return adminGuard('submissions', '仅站点管理员可访问');
  const publicGroup = await getPublicGroupCached();

  const page = Number(ctx.query.page || 1);
  const size = Number(ctx.query.size || 20);
  const attr = String(ctx.query.attr || 'problem');
  const keyword = String(ctx.query.keyword || '').trim();
  const start = normalizeDateInputValue(String(ctx.query.start || '').trim());
  const end = normalizeDateInputValue(String(ctx.query.end || '').trim());

  const legacyFilter = {
    status: String(ctx.query.status || '').trim(),
    user: String(ctx.query.user || '').trim(),
    group: String(ctx.query.group || '').trim(),
    contest: String(ctx.query.contest || '').trim(),
    problem: String(ctx.query.problem || '').trim()
  };

  const apiFilter = { ...legacyFilter };
  if (keyword) {
    if (attr === 'status') apiFilter.status = keyword;
    if (attr === 'user') apiFilter.user = keyword;
    if (attr === 'group') apiFilter.group = keyword;
    if (attr === 'contest') apiFilter.contest = keyword;
    if (attr === 'problem' || attr === 'title') apiFilter.problem = keyword;
  }

  // 服务端分页/搜索：id/日期范围已由后端支持，不再走 500 条本地过滤回退
  const query = {
    withCount: 1,
    skip: (page - 1) * size,
    limit: size,
    strict: 1,
    status: apiFilter.status || '',
    user: apiFilter.user || '',
    group: apiFilter.group || '',
    contest: apiFilter.contest || '',
    problem: apiFilter.problem || ''
  };
  if (keyword && attr === 'id') query.id = keyword;
  if (start) query.start = start;
  if (end) query.end = end;
  // 日期经 URL 透传时可能非法（如手输 2026-02-31）：后端解析失败会静默丢弃，
  // 用户误以为筛选生效——与 renderAdminStats/open.js 同口径显式提示（评审 P3）
  const startTsCheck = start ? new Date(`${start}T00:00:00`).getTime() : NaN;
  const endTsCheck = end ? new Date(`${end}T23:59:59`).getTime() : NaN;
  if ((start && !Number.isFinite(startTsCheck)) || (end && !Number.isFinite(endTsCheck))) {
    const toastKey = `sub-date:${start}|${end}`;
    if (!dismissedParamToasts.has(toastKey)) {
      dismissedParamToastsCap();
          dismissedParamToasts.add(toastKey);
      showToast('日期格式无效，已忽略该时间筛选', 'warning');
    }
  }

  const response = await api('/api/submissions/global/list', { query }).catch(() => ({ list: [], total: 0 }));
  const allRows = Array.isArray(response) ? response : response.list || [];
  const total = Array.isArray(response) ? allRows.length : response.total || allRows.length;
  const totalPages = Math.max(1, Math.ceil(total / size));
  // [评审 U-P3-16] 分页超界钳制：replace 重定向到末页，消除"空表+高亮末页"矛盾
  if (total > 0 && page > totalPages) {
    navTo('/admin/submissions', compact({ page: totalPages, size, attr, keyword: keyword || undefined, start: start || undefined, end: end || undefined, strict: 1 }), { replace: true });
    // navTo 已同步触发重渲染；返回最小有效形状保持调用方契约
    return { html: '', bind() {} };
  }
  const pager = {
    total,
    pages: totalPages,
    current: page,
    size
  };

  const attrOptions = [
    { value: 'problem', label: '题名' },
    { value: 'contest', label: '所属比赛' },
    { value: 'group', label: '出题小组' },
    { value: 'user', label: '提交人' },
    { value: 'status', label: '提交状态' },
    { value: 'id', label: '提交ID' }
  ];
  const attrLabelMap = Object.fromEntries(attrOptions.map((item) => [item.value, item.label]));

  const chipNodes = [];
  if (keyword) {
    chipNodes.push(
      `<button class="super-admin-filter-chip" type="button" data-action="clear-sub-filter" data-chip="keyword"><span>${escapeHtml(
        `${attrLabelMap[attr] || '关键字'}：${keyword}`
      )}</span><b>×</b></button>`
    );
  }
  if (start || end) {
    chipNodes.push(
      `<button class="super-admin-filter-chip" type="button" data-action="clear-sub-filter" data-chip="date"><span>${escapeHtml(
        `${start || '开始日期'} - ${end || '结束日期'}`
      )}</span><b>×</b></button>`
    );
  }

  const statusNode = (status) => {
    const key = statusKey(status);
    const cls = key === 'pass' ? 'pass' : key === 'fail' || key === 'wrong' ? 'fail' : 'waiting';
    return `<span class="super-admin-status ${cls}">${escapeHtml(backendStatusText(status))}</span>`;
  };

  const html = shellAdmin(
    `<section class="admin-main-drawer drawer-shell">
      <div class="left">
        <h3 class="section-title">提交记录</h3>
        <form id="admin-submission-filter" class="super-admin-sub-filter">
          <div class="super-admin-sub-left">
            <span class="super-admin-search-icon" aria-hidden="true"></span>
            <div class="super-admin-chip-inline">${chipNodes.join('')}</div>
            <input class="field super-admin-sub-input" name="keyword" value="${escapeHtml(keyword)}" placeholder="${chipNodes.length ? '' : '请输入关键字搜索'}" aria-label="关键字" />
            <select class="select super-admin-sub-select" name="attr" aria-label="搜索属性">
              ${attrOptions
                .map((item) => `<option value="${item.value}" ${attr === item.value ? 'selected' : ''}>${item.label}</option>`)
                .join('')}
            </select>
          </div>
          <div class="super-admin-date-range">
            <input class="field super-admin-date-input" type="date" name="start" value="${escapeHtml(start)}" aria-label="开始日期" />
            <span class="super-admin-date-sep">-</span>
            <input class="field super-admin-date-input" type="date" name="end" value="${escapeHtml(end)}" aria-label="结束日期" />
          </div>
          <button class="icon-btn super-admin-refresh-btn" type="submit" aria-label="搜索"></button>
        </form>
        <div class="table-wrap super-admin-table-wrap">
          <table class="table super-admin-table super-admin-table-submissions">
            <thead><tr><th>提交ID</th><th>题名</th><th>所属比赛</th><th>小组名称</th><th>提交人</th><th>提交时间 <span class="super-admin-sort-hint">↕</span></th><th>提交状态</th><th>操作</th></tr></thead>
            <tbody>
              ${allRows
                .map(
                  (item) => {
                    const groupRef = item.group || item.group_id || '';
                    const contestRef = item.contest || item.contest_id || '';
                    const problemRef = item.problem || item.problem_id || '';
                    if (problemRef && (problemRef._id || typeof problemRef === 'string')) {
                      const problemId = String(problemRef._id || problemRef);
                      const problemToken = preferredProblemToken(problemRef, item.contest?._id || item.contest_id || '');
                      state.problemContextCache.set(problemId, {
                        groupId: String(item.group?._id || item.group_id || ''),
                        contestId: String(item.contest?._id || item.contest_id || ''),
                        problemId,
                        problemToken
                      });
                      state.submissionContextCache.set(String(item._id), {
                        groupId: String(item.group?._id || item.group_id || ''),
                        contestId: String(item.contest?._id || item.contest_id || ''),
                        problemId,
                        problemToken,
                        submissionId: String(item._id)
                      });
                    }
                    // [口径统一] 身份展示与封禁标签走 rankIdentity（与赛事提交页签一致），
                    // 单次计算供两处消费
                    const identity = rankIdentity(item.user);
                    const targetLabel = identity !== '-' ? identity : String(item.user?._id || item.user_id || '-');
                    return `<tr>
                  <td><a href="${hashPath(problemSubmissionPath(groupRef, contestRef, problemRef, item._id))}">${escapeHtml(
                      item.ID || item._id
                    )}</a></td>
                  <td title="${escapeHtml(item.problem?.title || item.problem?.name || '-')}">${escapeHtml(item.problem?.title || item.problem?.name || '-')}</td>
                  <td title="${escapeHtml(item.contest?.title || item.contest?.name || '-')}">${escapeHtml(item.contest?.title || item.contest?.name || '-')}</td>
                  <td>
                    <div class="super-admin-group-cell">
                      <img class="small-avatar" src="${escapeHtml(profileAvatar({ ID: item.group?.ID || item.group?._id || item.group_id || item._id }))}" alt="group" />
                      <span class="super-admin-group-name">${escapeHtml(item.group?.title || item.group?.name || 'Group_name')}</span>
                    </div>
                  </td>
                  <td>${renderRankIdentityCell(identity, escapeHtml, 'open-problem-rank-identity')}</td>
                  <td>${fmtDate(item.create_time)}</td>
                  <td>${statusNode(item.status)}</td>
                  <td class="super-admin-action-cell">${item.valid === false
                    ? '<span class="submission-banned-label">已封禁</span>'
                    : renderSubmissionBanAction({
                        canManage: true,
                        submissionId: item._id,
                        targetLabel,
                        escapeHtml
                      })}</td>
                </tr>`;
                  }
                )
                .join('') || '<tr><td colspan="8" class="empty">暂无提交</td></tr>'}
            </tbody>
          </table>
        </div>
        ${renderFrontPager(
          pager,
          '/admin/submissions',
          compact({ attr, keyword: keyword || undefined, start: start || undefined, end: end || undefined, strict: 1 })
        )}
      </div>
      ${renderSubmissionBanModal({ isTeamRanking: false })}
    </section>`,
    'submissions',
    { publicGroup }
  );

  return {
    html,
    bind() {
      const form = app.querySelector('#admin-submission-filter');
      if (form) {
        form.addEventListener('submit', (event) => {
          event.preventDefault();
          navTo(
            '/admin/submissions',
            compact({
              page: 1,
              size,
              attr: form.attr.value,
              keyword: form.keyword.value.trim() || undefined,
              start: form.start.value || undefined,
              end: form.end.value || undefined,
              strict: 1
            })
          );
        });
      }

      app.querySelectorAll('[data-action="clear-sub-filter"]').forEach((button) => {
        button.addEventListener('click', () => {
          const nextQuery = {
            page: 1,
            size,
            attr
          };
          if (button.dataset.chip !== 'keyword') {
            nextQuery.keyword = keyword || undefined;
          }
          if (button.dataset.chip !== 'date') {
            nextQuery.start = start || undefined;
            nextQuery.end = end || undefined;
          }
          nextQuery.strict = 1;
          navTo('/admin/submissions', compact(nextQuery));
        });
      });

      bindSubmissionBanModal({
        api,
        showToast,
        openOverlayModal,
        closeOverlayModal,
        onSuccess: () => {
          navTo('/admin/submissions', compact({ page, size, attr, keyword: keyword || undefined, start: start || undefined, end: end || undefined, strict: 1 }), { replace: true });
        }
      });
    }
  };
}

async function renderAdminStats(ctx) {
  const auth = ensureAuthedUserPage();
  if (auth) return auth;
  if (!isWebsiteAdminLocal()) return adminGuard('stats', '仅站点管理员可访问');
  const publicGroup = await getPublicGroupCached();

  const range = String(ctx.query.range || '30');
  const start = normalizeDateInputValue(String(ctx.query.start || '').trim());
  const end = normalizeDateInputValue(String(ctx.query.end || '').trim());

  const submissionsResp = await api('/api/submissions/global/list', {
    query: { withCount: 1, limit: 1200, skip: 0 }
  }).catch(() => ({ list: [], total: 0 }));

  const rawRows = Array.isArray(submissionsResp) ? submissionsResp : submissionsResp.list || [];
  const nowTs = Date.now();
  const rangeDays = Number(range) || 30;
  const rangeStartTs = nowTs - Math.max(1, rangeDays) * 24 * 3600 * 1000;
  const startTs = start ? new Date(`${start}T00:00:00`).getTime() : NaN;
  const endTs = end ? new Date(`${end}T23:59:59`).getTime() : NaN;
  const submissions = rawRows.filter((item) => {
    const ts = item.create_time ? new Date(item.create_time).getTime() : NaN;
    if (!Number.isFinite(ts)) return false;
    if (start && Number.isFinite(startTs) && ts < startTs) return false;
    if (end && Number.isFinite(endTs) && ts > endTs) return false;
    if (!start && !end && ts < rangeStartTs) return false;
    return true;
  });
  // 日期经 URL 透传时可能非法（如手输 2026-02-31）：解析失败会被静默忽略，
  // 用户误以为筛选生效——显式提示而非静默丢弃
  if ((start && !Number.isFinite(startTs)) || (end && !Number.isFinite(endTs))) {
    const toastKey = `stats-date:${start}|${end}`;
    if (!dismissedParamToasts.has(toastKey)) {
      dismissedParamToastsCap();
          dismissedParamToasts.add(toastKey);
      showToast('日期格式无效，已忽略该时间筛选', 'warning');
    }
  }
  const monthLabels = ['1月', '2月', '3月', '4月', '5月', '6月', '7月', '8月', '9月', '10月', '11月', '12月'];
  const monthValues = Array.from({ length: 12 }, () => 0);
  submissions.forEach((item) => {
    const ts = item.create_time ? new Date(item.create_time).getTime() : NaN;
    if (Number.isNaN(ts)) return;
    const m = new Date(ts).getMonth();
    monthValues[m] += 1;
  });
  const displayLabels = monthLabels;
  const displayValues = monthValues;

  const html = shellAdmin(
    `<section class="card section super-admin-card">
      <h3 class="super-admin-page-title">统计看板</h3>
      <form id="admin-stats-filter" class="super-admin-stats-filter">
        <select class="select super-admin-select super-admin-range-select" name="range" aria-label="统计时间范围">
          <option value="30" ${range === '30' ? 'selected' : ''}>近30天</option>
          <option value="90" ${range === '90' ? 'selected' : ''}>近90天</option>
          <option value="365" ${range === '365' ? 'selected' : ''}>近一年</option>
        </select>
        <div class="super-admin-date-range">
          <input class="field super-admin-date-input" type="date" name="start" value="${escapeHtml(start)}" aria-label="开始日期" />
          <span class="super-admin-date-sep">-</span>
          <input class="field super-admin-date-input" type="date" name="end" value="${escapeHtml(end)}" aria-label="结束日期" />
        </div>
        <button class="icon-btn icon-search super-admin-search-btn" type="submit" aria-label="搜索"></button>
      </form>
      <div class="chart-box super-admin-chart-box">
        <div class="super-admin-chart-title">日提交趋势图</div>
        <div class="super-admin-chart-legend"><span class="dot"></span><span>提交次数</span></div>
        <canvas id="admin-stats-chart" class="chart-canvas super-admin-chart-canvas" width="1080" height="340" role="img" aria-label="日提交趋势图"></canvas>
      </div>
    </section>`,
    'stats',
    { publicGroup }
  );

  return {
    html,
    bind() {
      const filterForm = app.querySelector('#admin-stats-filter');
      if (filterForm) {
        filterForm.addEventListener('submit', (event) => {
          event.preventDefault();
          navTo(
            '/admin/stats',
            compact({
              range: filterForm.range.value,
              start: filterForm.start.value || undefined,
              end: filterForm.end.value || undefined
            })
          );
        });
      }
      const canvas = app.querySelector('#admin-stats-chart');
      if (!canvas) return;
      const ctx = canvas.getContext('2d');
      if (!ctx) return;

      const cssVars = getComputedStyle(document.documentElement);
      const chartBg = cssVars.getPropertyValue('--chart-bg').trim() || '#f9fafc';
      const chartGrid = cssVars.getPropertyValue('--chart-grid').trim() || '#e8ebf0';
      const chartLine = cssVars.getPropertyValue('--chart-line').trim() || '#2f80ff';
      const chartText = cssVars.getPropertyValue('--chart-text').trim() || '#7f8797';

      ctx.clearRect(0, 0, canvas.width, canvas.height);
      ctx.fillStyle = chartBg;
      ctx.fillRect(0, 0, canvas.width, canvas.height);

      const left = 50;
      const top = 18;
      const width = canvas.width - 88;
      const height = canvas.height - 52;
      const maxVal = Math.max(1, ...displayValues);

      ctx.strokeStyle = chartGrid;
      ctx.lineWidth = 1;
      for (let i = 0; i <= 8; i += 1) {
        const y = top + (height / 8) * i;
        ctx.beginPath();
        ctx.moveTo(left, y);
        ctx.lineTo(left + width, y);
        ctx.setLineDash([4, 4]);
        ctx.stroke();
      }
      ctx.setLineDash([]);

      ctx.strokeStyle = chartLine;
      ctx.lineWidth = 3;
      ctx.beginPath();
      displayValues.forEach((val, idx) => {
        const x = left + (idx / (displayValues.length - 1)) * width;
        const y = top + height - (val / maxVal) * (height - 20);
        if (idx === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      });
      ctx.stroke();

      ctx.fillStyle = chartLine;
      displayValues.forEach((val, idx) => {
        const x = left + (idx / (displayValues.length - 1)) * width;
        const y = top + height - (val / maxVal) * (height - 20);
        ctx.beginPath();
        ctx.arc(x, y, 4, 0, Math.PI * 2);
        ctx.fill();
      });

      ctx.fillStyle = chartText;
      ctx.font = '12px "PingFang SC", sans-serif';
      for (let y = 0; y <= 8; y += 1) {
        const val = Math.round((maxVal / 8) * (8 - y));
        const posY = top + (height / 8) * y;
        ctx.fillText(String(val), 8, posY + 4);
      }
      displayLabels.forEach((label, idx) => {
        const x = left + (idx / (displayLabels.length - 1)) * width;
        ctx.fillText(label, x - 10, canvas.height - 8);
      });
    }
  };
}

async function renderAdminOperators(ctx) {
  const auth = ensureAuthedUserPage();
  if (auth) return auth;
  if (!isWebsiteAdminLocal()) return adminGuard('operators', '仅站点管理员可访问');
  const publicGroup = await getPublicGroupCached();

  const keyword = String(ctx.query.q || '').trim();
  const selectedType = String(ctx.query.type || '');
  const page = Number(ctx.query.page || 1);
  const size = Number(ctx.query.size || 20);

  const operators = await api('/api/operators', {
    query: {}
  }).catch(() => []);

  const allTypes = [...new Set(operators.map((op) => String(op.type || '未分类')))];
  const parseTypePath = (value) => {
    const raw = String(value || '未分类').trim();
    const splitters = ['/', '>', '::', '|'];
    let nodes = [raw];
    splitters.forEach((splitter) => {
      if (nodes.length === 1 && raw.includes(splitter)) {
        nodes = raw.split(splitter).map((item) => item.trim()).filter(Boolean);
      }
    });
    return nodes.length ? nodes : ['未分类'];
  };

  const typeTree = new Map();
  const normalizedTypeByRaw = new Map();
  allTypes.forEach((type) => {
    const path = parseTypePath(type);
    const normalizedPath = path.join('/');
    normalizedTypeByRaw.set(type, normalizedPath);
    const top = path[0];
    const sub = path[1] || '';
    const leaf = path[2] || '';
    if (!typeTree.has(top)) {
      typeTree.set(top, new Map());
    }
    if (sub) {
      if (!typeTree.get(top).has(sub)) {
        typeTree.get(top).set(sub, new Map());
      }
      if (leaf) {
        typeTree.get(top).get(sub).set(normalizedPath, leaf);
      } else {
        typeTree.get(top).get(sub).set(normalizedPath, sub);
      }
    }
  });

  const filtered = operators
    .filter((op) => {
      const rawType = String(op.type || '未分类');
      const normalizedType = normalizedTypeByRaw.get(rawType) || parseTypePath(rawType).join('/');
      if (selectedType && !normalizedType.startsWith(selectedType)) return false;
      if (!keyword) return true;
      return strictSearchMatchAny(
        [op.name, op.desc, op.type, op.group?.title, op.group?.name, op.problem?.datatype, op.ID, op._id],
        keyword
      );
    })
    .sort((a, b) => new Date(b.create_time || 0).getTime() - new Date(a.create_time || 0).getTime());
  const pager = pagination(filtered, page, size);

  const toTypeHref = (typeVal) => {
    const query = new URLSearchParams(
      compact({
        q: keyword || undefined,
        type: typeVal || undefined,
        strict: 1,
        page: 1,
        size
      })
    ).toString();
    return `#/admin/operators${query ? `?${query}` : ''}`;
  };

  const renderTree = () => {
    const blocks = [];
    typeTree.forEach((subMap, top) => {
      const topPath = top;
      const topHasChildren = subMap.size > 0;
      const topActive = selectedType === topPath || selectedType.startsWith(`${topPath}/`);
      blocks.push(
        `<div class="super-tree-block">
          <a class="super-tree-link top ${topActive ? 'active' : ''}" href="${toTypeHref(topPath)}">
            <span class="super-tree-caret ${topHasChildren ? 'open' : ''}"></span>${escapeHtml(top)}
          </a>
          ${
            topHasChildren
              ? `<div class="super-tree-sub">
                ${Array.from(subMap.entries())
                  .map(([sub, leafMap]) => {
                    const leafList = Array.from(leafMap.entries()).map(([leafType, leafText]) => ({ type: leafType, text: leafText }));
                    const subType = `${top}/${sub}`;
                    const subActive = selectedType === subType || selectedType.startsWith(`${subType}/`);
                    return `<div class="super-tree-sub-block">
                      <a class="super-tree-link mid ${subActive ? 'active' : ''}" href="${toTypeHref(subType)}">${escapeHtml(sub)}</a>
                      ${
                        leafList.length > 1
                          ? `<div class="super-tree-leaf">
                              ${leafList
                                .map(
                                  (leaf) =>
                                    `<a class="super-tree-link leaf ${selectedType === leaf.type ? 'active' : ''}" href="${toTypeHref(leaf.type)}">${escapeHtml(
                                      leaf.text
                                    )}</a>`
                                )
                                .join('')}
                            </div>`
                          : ''
                      }
                    </div>`;
                  })
                  .join('')}
              </div>`
              : ''
          }
        </div>`
      );
    });
    return blocks.join('');
  };

  const html = shellAdmin(
    `<section class="card section super-admin-card super-admin-operator-card">
      <h3 class="super-admin-page-title">算子库</h3>
      <form id="admin-operator-search" class="super-admin-sub-filter">
        <div class="super-admin-sub-left">
          <span class="super-admin-search-icon" aria-hidden="true"></span>
          <input class="field super-admin-sub-input" name="q" value="${escapeHtml(keyword)}" placeholder="请输入关键字搜索" aria-label="搜索关键字" />
        </div>
        <button class="icon-btn super-admin-refresh-btn" type="submit" aria-label="搜索"></button>
      </form>
      <div class="super-operator-layout">
        <aside class="super-operator-tree">
          <div class="super-operator-tree-title">算子列表</div>
          <div class="super-operator-tree-scroll">
            <a class="super-tree-link top ${selectedType ? '' : 'active'}" href="${toTypeHref('')}">全部</a>
            ${renderTree()}
          </div>
        </aside>
        <div class="super-operator-main">
          <div class="table-wrap super-admin-table-wrap">
            <table class="table super-admin-table">
              <thead><tr><th>题名</th><th>所属比赛/题单</th><th>小组名称</th><th>数据类型</th><th>语义</th><th>出题时间 <span class="super-admin-sort-hint">↕</span></th></tr></thead>
              <tbody>
                ${pager.rows
                  .map(
                    (op) => `<tr>
                    <td>${escapeHtml(op.name || '-')}</td>
                    <td>${escapeHtml(op.type || '-')}</td>
                    <td>
                      <div class="super-admin-group-cell">
                        <img class="small-avatar" src="${escapeHtml(profileAvatar({ ID: op.group?.ID || op.group?._id || op._id }))}" alt="group" />
                        <span class="super-admin-group-name">${escapeHtml(op.group?.title || op.group?.name || 'Group_name')}</span>
                      </div>
                    </td>
                    <td>${escapeHtml(op?.problem?.datatype || '-')}</td>
                    <td>${escapeHtml(op.desc || '-')}</td>
                    <td>${fmtDate(op.create_time)}</td>
                  </tr>`
                  )
                  .join('') || '<tr><td colspan="6" class="empty">暂无算子</td></tr>'}
              </tbody>
            </table>
          </div>
          ${renderFrontPager(
            {
              total: pager.total,
              pages: pager.pages,
            current: pager.current,
            size: pager.size
          },
          '/admin/operators',
          compact({ q: keyword || undefined, type: selectedType || undefined, strict: 1 })
        )}
        </div>
      </div>
    </section>`,
    'operators',
    { publicGroup }
  );

  return {
    html,
    bind() {
      const searchForm = app.querySelector('#admin-operator-search');
      if (searchForm) {
        searchForm.addEventListener('submit', (event) => {
          event.preventDefault();
          navTo('/admin/operators', {
            q: searchForm.q.value.trim() || undefined,
            type: selectedType || undefined,
            strict: 1,
            page: 1,
            size
          });
        });
      }
    }
  };
}

async function renderAdminJudgeMachines() {
  const auth = ensureAuthedUserPage();
  if (auth) return auth;
  if (!isWebsiteAdminLocal()) return adminGuard('judge-machines', '仅站点管理员可访问');
  const publicGroup = await getPublicGroupCached();

  const machines = await api('/api/judge-machines').catch((error) => {
    showToast(error.message || '评测机列表加载失败', 'error', 10000);
    return [];
  });
  const machineList = Array.isArray(machines) ? machines : [];
  const rows = machineList.map((machine) => {
    const machineId = String(machine?._id || '');
    const referenced = Number(machine?.problem_count || 0) > 0;
    return `<tr>
      <td><code>${escapeHtml(machine.ip || '-')}</code></td>
      <td>${escapeHtml(machine.port || '-')}</td>
      <td>${escapeHtml(String(machine.chip_type) === 'kirin9030' ? 'Kirin 9030（麒麟算子）' : 'Ascend ' + (String(machine.chip_type).includes('910c') ? '910C' : '910B') + (String(machine.chip_type).endsWith('-new') ? '（新评估系统）' : '（旧评估系统）'))}</td>
      <td>${(machine.cann_versions || []).map((version) => `<span class="judge-machine-version">${escapeHtml(version)}</span>`).join('') || '-'}</td>
      <td><span class="judge-machine-status ${machine.enabled ? 'is-enabled' : 'is-disabled'}">${machine.enabled ? '已启用' : '已停用'}</span></td>
      <td>${Number(machine.problem_count || 0)}</td>
      <td class="judge-machine-actions">
        <button class="btn small" type="button" data-action="edit-judge-machine" data-machine-id="${escapeHtml(machineId)}">编辑</button>
        <button class="btn small" type="button" data-action="toggle-judge-machine" data-machine-id="${escapeHtml(machineId)}">${machine.enabled ? '停用' : '启用'}</button>
        <button class="btn small" type="button" data-action="delete-judge-machine" data-machine-id="${escapeHtml(machineId)}" ${referenced ? 'disabled title="已有题目引用，不能删除"' : ''}>删除</button>
      </td>
    </tr>`;
  }).join('');

  const contentHtml = `<section class="admin-main-drawer drawer-shell drawer-wide judge-machine-page">
    <div class="left">
      <div class="toolbar">
        <h3 class="section-title is-mb-0">评测机管理</h3>
        <button class="btn primary small" type="button" data-action="create-judge-machine">新增评测机</button>
      </div>
      <div class="table-wrap">
        <table class="table judge-machine-table">
          <thead><tr><th>IP / 主机名</th><th>端口</th><th>芯片类型</th><th>CANN 版本</th><th>状态</th><th>引用题目</th><th>操作</th></tr></thead>
          <tbody>${rows || '<tr><td colspan="7" class="empty">暂无评测机</td></tr>'}</tbody>
        </table>
      </div>
    </div>
    <aside class="right drawer-panel">
      <div class="drawer-static-body">
        <h3 class="section-title is-mb-12" data-role="judge-machine-form-title">新增评测机</h3>
        <form id="judge-machine-form" class="judge-machine-form">
          <input type="hidden" name="machine_id" />
          <div class="form-group"><label class="form-label" for="jm-ip">IP / 主机名</label><input class="field" id="jm-ip" name="ip" placeholder="例如 10.0.0.8" required /></div>
          <div class="form-group"><label class="form-label" for="jm-port">端口</label><input class="field" id="jm-port" name="port" type="number" min="1" max="65535" required /></div>
          <div class="form-group"><label class="form-label" for="jm-chip">芯片类型与评测系统</label><select class="select" id="jm-chip" name="chip_type"><option value="ascend910b">Ascend 910B（旧评测系统）</option><option value="ascend910c">Ascend 910C（旧评测系统）</option><option value="ascend910b-new">Ascend 910B（新评测系统）</option><option value="ascend910c-new">Ascend 910C（新评测系统）</option><option value="kirin9030">Kirin 9030（麒麟算子）</option></select></div>
          <fieldset class="form-group judge-machine-version-list"><legend class="form-label">支持的 CANN 版本</legend>
            ${['8.5.0', '9.0.0', '9.1.0', '6.0.1.0', '6.1.1.0'].map((version) => `<label><input type="checkbox" name="cann_versions" value="${version}" /> ${version}</label>`).join('')}
          </fieldset>
          <label class="judge-machine-enabled"><input type="checkbox" name="enabled" checked /> 启用这台评测机</label>
        </form>
      </div>
      <div class="drawer-static-foot">
        <button class="btn" type="button" data-action="close-judge-machine-form">取消</button>
        <button class="btn primary" type="submit" form="judge-machine-form">保存</button>
      </div>
    </aside>
  </section>`;

  return {
    html: shellAdmin(contentHtml, 'judge-machines', { publicGroup }),
    bind() {
      const drawerRoot = app.querySelector('.judge-machine-page');
      const form = app.querySelector('#judge-machine-form');
      if (!drawerRoot || !form) return;
      const machineById = new Map(machineList.map((machine) => [String(machine._id), machine]));
      const openForm = (machine = null) => {
        form.reset();
        form.machine_id.value = machine?._id || '';
        form.ip.value = machine?.ip || '';
        form.port.value = machine?.port || '';
        form.chip_type.value = machine?.chip_type || 'ascend910b';
        form.enabled.checked = machine ? Boolean(machine.enabled) : true;
        form.querySelectorAll('input[name="cann_versions"]').forEach((checkbox) => {
          checkbox.checked = Boolean(machine?.cann_versions?.includes(checkbox.value));
        });
        const title = app.querySelector('[data-role="judge-machine-form-title"]');
        if (title) title.textContent = machine ? '编辑评测机' : '新增评测机';
        drawerRoot.classList.add('drawer-open');
        form.ip.focus();
      };
      const closeForm = () => drawerRoot.classList.remove('drawer-open');

      app.querySelector('[data-action="create-judge-machine"]')?.addEventListener('click', () => openForm());
      app.querySelector('[data-action="close-judge-machine-form"]')?.addEventListener('click', closeForm);
      app.querySelectorAll('[data-action="edit-judge-machine"]').forEach((button) => {
        button.addEventListener('click', () => openForm(machineById.get(button.dataset.machineId)));
      });
      const judgeMachineSubmitBtn = app.querySelector('button[type="submit"][form="judge-machine-form"]');
      form.addEventListener('submit', async (event) => {
        event.preventDefault();
        const cannVersions = Array.from(form.querySelectorAll('input[name="cann_versions"]:checked')).map((item) => item.value);
        if (!cannVersions.length) {
          showToast('请至少选择一个 CANN 版本', 'error');
          return;
        }
        const machineId = form.machine_id.value;
        if (judgeMachineSubmitBtn) judgeMachineSubmitBtn.disabled = true;
        try {
          await api(machineId ? `/api/judge-machines/${machineId}` : '/api/judge-machines', {
            method: machineId ? 'PUT' : 'POST',
            data: {
              ip: form.ip.value.trim(),
              port: Number(form.port.value),
              chip_type: form.chip_type.value,
              cann_versions: cannVersions,
              enabled: form.enabled.checked
            }
          });
          showToast(machineId ? '评测机已更新' : '评测机已创建');
          closeForm();
          rerenderApp();
        } catch (error) {
          showToast(error.message || '评测机保存失败', 'error', 10000);
        } finally {
          if (judgeMachineSubmitBtn) judgeMachineSubmitBtn.disabled = false;
        }
      });
      app.querySelectorAll('[data-action="toggle-judge-machine"]').forEach((button) => {
        button.addEventListener('click', async () => {
          const machine = machineById.get(button.dataset.machineId);
          if (!machine) return;
          try {
            await api(`/api/judge-machines/${machine._id}`, { method: 'PUT', data: { enabled: !machine.enabled } });
            showToast(machine.enabled ? '评测机已停用' : '评测机已启用');
            rerenderApp();
          } catch (error) {
            showToast(error.message || '状态更新失败', 'error', 10000);
          }
        });
      });
      app.querySelectorAll('[data-action="delete-judge-machine"]:not([disabled])').forEach((button) => {
        button.addEventListener('click', async () => {
          if (!await showConfirm('确认删除这台评测机？')) return;
          try {
            await api(`/api/judge-machines/${button.dataset.machineId}`, { method: 'DELETE' });
            showToast('评测机已删除');
            rerenderApp();
          } catch (error) {
            showToast(error.message || '评测机删除失败', 'error', 10000);
          }
        });
      });
    }
  };
  }

  async function renderAdminProblemBank(ctx) {
    const auth = ensureAuthedUserPage();
    if (auth) return auth;
    if (!isWebsiteAdminLocal()) return adminGuard('problem-bank', '仅站点管理员可访问');
    const publicGroup = await getPublicGroupCached();

    const tab = String(ctx.query.tab || '').trim();
    if (tab === 'group-browse') return await renderAdminGroupBrowseTab(ctx, publicGroup);
    return await renderAdminProblemBankTab(ctx, publicGroup);
  }

  async function renderAdminProblemBankTab(ctx, publicGroup) {
    const page = Math.max(1, Number(ctx.query.page) || 1);
    const size = Math.max(1, Math.min(Number(ctx.query.size || 20) || 20, 100));
    const selectedCat = String(ctx.query.cat || '');

    const catResp = await api('/api/problem-bank-categories', { query: { scope: 'global' } }).catch(() => ({ data: [] }));
    const categories = catResp?.data || [];
    const selectedCatData = selectedCat ? categories.find(c => String(c._id) === selectedCat) : null;
    const isSelectedLevel1 = selectedCatData?.level === 1;
    const isSelectedLevel2 = selectedCatData?.level === 2;

    const probResp = await api('/api/bank-problems', {
      query: {
        scope: 'global',
        parent_category_id: isSelectedLevel1 ? selectedCat : undefined,
        category_id: isSelectedLevel2 ? selectedCat : undefined,
        q: ctx.query.q || undefined,
        page, size,
      },
    }).catch(() => ({ data: { list: [], total: 0, page, size } }));

    const result = probResp?.data || { list: [], total: 0, page, size };

    const level1 = categories.filter(c => c.level === 1).sort((a, b) => a.name.localeCompare(b.name));
    const level2Map = {};
    categories.filter(c => c.level === 2).forEach(c => {
      const pid = String(c.parent_id);
      if (!level2Map[pid]) level2Map[pid] = [];
      level2Map[pid].push(c);
    });

    const catTreeHtml = `
      <div class="pb-cat-l1-row pb-cat-root-row">
        <span class="pb-cat-caret pb-cat-root-caret" tabindex="0" role="button" aria-label="折叠分类树" aria-expanded="true"></span>
        <div class="pb-cat-node ${!selectedCat ? 'active' : ''}" data-cat-id="" tabindex="0" role="button">全部</div>
      </div>
      ${level1.map(cat => {
        const subs = (level2Map[String(cat._id)] || []).sort((a, b) => a.name.localeCompare(b.name));
        const isExpanded = selectedCat === String(cat._id) || subs.some(s => selectedCat === String(s._id));
        return `<div class="pb-cat-l1${isExpanded ? '' : ' collapsed'}">
          <div class="pb-cat-l1-row">
            <span class="pb-cat-caret" data-cat-id="${escapeHtml(String(cat._id))}" tabindex="0" role="button" aria-label="${isExpanded ? '折叠' : '展开'}分类" aria-expanded="${isExpanded ? 'true' : 'false'}"></span>
            <span class="pb-cat-node ${selectedCat === String(cat._id) ? 'active' : ''}" data-cat-id="${escapeHtml(String(cat._id))}" tabindex="0" role="button">${escapeHtml(cat.name)}</span>
          </div>
          ${subs.map(sub => `<div class="pb-cat-node-l2 ${selectedCat === String(sub._id) ? 'active' : ''}" data-cat-id="${escapeHtml(String(sub._id))}" tabindex="0" role="button">${escapeHtml(sub.name)}</div>`).join('')}
        </div>`;
      }).join('')}
    `;

    const rows = buildProblemRows(result.list, { escapeHtml });

    const totalCount = result.total || 0;
    const pageSize = result.size || size;
    const currentPage = result.page || page;
    const pager = renderPager(
      { total: totalCount, pages: Math.ceil(totalCount / pageSize) || 1, current: currentPage, size: pageSize },
      '/admin/problem-bank',
      { cat: selectedCat || undefined, q: ctx.query.q || undefined },
    );

    const catLevel1Options = level1.map(c => `<option value="${escapeHtml(String(c._id))}">${escapeHtml(c.name)}</option>`).join('');
    const typeOptions = ['single_choice', 'multiple_choice', 'true_false', 'fill_blank']
      .map(t => `<option value="${t}">${QUESTION_TYPE_LABELS[t] || t}</option>`).join('');

    const contentHtml = `<section class="admin-main-drawer drawer-shell">
      <div class="left">
        <h3 class="section-title">全局题库管理</h3>
        <div class="toolbar">
          <div class="is-flex-center-gap10">
            <a class="pb-tab-btn active" href="#/admin/problem-bank">全局题库</a>
            <a class="btn small" href="#/admin/problem-bank?tab=group-browse">小组题目浏览</a>
          </div>
        </div>
        <div class="pb-split-layout">
          <div class="pb-cat-tree">${catTreeHtml}</div>
          <div class="pb-problem-area">
            <div class="toolbar pb-toolbar-spread">
              <button class="btn primary small" data-action="add-problem">+ 新建题目</button>
              <form class="pb-search-form">
                <input class="field pb-search-input" type="text" name="q" placeholder="搜索ID或标题" aria-label="搜索ID或标题" value="${escapeHtml(ctx.query.q || '')}" />
                <button class="btn small" type="submit">搜索</button>
              </form>
            </div>
            <div class="table-wrap">
              <table class="table">
                <thead><tr><th>ID</th><th>标题</th><th>题型</th><th>难度</th><th>操作</th></tr></thead>
                <tbody>${rows || '<tr><td colspan="5" class="empty">暂无题目</td></tr>'}</tbody>
              </table>
            </div>
            ${pager}
          </div>
        </div>
        <div class="pb-cat-actions">
          <button class="btn small" data-action="add-category" ${isSelectedLevel2 ? 'disabled' : ''}>+ 新建分类</button>
          <button class="btn small" data-action="edit-category" ${!selectedCatData ? 'disabled' : ''}>编辑分类</button>
          <button class="btn small" data-action="delete-category" ${!selectedCatData ? 'disabled' : ''}>删除分类</button>
        </div>
      </div>
      <aside class="right drawer-panel">
        <div class="drawer-static-body">
          <h3 data-role="drawer-form-title">添加题目</h3>
          <div data-role="problem-form-container" style="display:none;">
            ${buildProblemFormHtml("pb-problem-", catLevel1Options, typeOptions)}
          </div>
          <div data-role="category-form-container" style="display:none;">
            <form id="problem-bank-category-form">
              <input type="hidden" name="cat_id" />
              <input type="hidden" name="level" value="1" />
              <input type="hidden" name="parent_id" />
              <div class="form-group"><label class="form-label" for="pb-cat-name">名称 <span class="is-required">*</span></label><input class="field" id="pb-cat-name" name="name" required maxlength="100" /></div>

            </form>
          </div>
        </div>
        <div class="drawer-static-foot">
          <button class="btn" data-action="close-drawer-form">取消</button>
          <button class="btn primary" data-role="drawer-submit">保存</button>
        </div>
      </aside>
    </section>`;

    return {
      html: shellAdmin(contentHtml, 'problem-bank', { publicGroup }),
      bind() {
        const drawerRoot = app.querySelector('.drawer-shell');
        const formTitle = app.querySelector('[data-role="drawer-form-title"]');
        const problemFormContainer = app.querySelector('[data-role="problem-form-container"]');
        const categoryFormContainer = app.querySelector('[data-role="category-form-container"]');
        const submitBtn = app.querySelector('[data-role="drawer-submit"]');
        const catForm = app.querySelector('#problem-bank-category-form');

        app.querySelectorAll('.pb-cat-node, .pb-cat-node-l2').forEach(node => {
          node.addEventListener('click', () => {
            const catId = node.dataset.catId || '';
            navTo(catId ? `/admin/problem-bank?cat=${catId}` : '/admin/problem-bank');
          });
        });
        app.querySelector('.pb-cat-root-caret')?.addEventListener('click', (e) => {
          e.stopPropagation();
          const tree = app.querySelector('.pb-cat-tree');
          if (!tree) return;
          tree.classList.toggle('collapsed');
          e.currentTarget.setAttribute('aria-expanded', tree.classList.contains('collapsed') ? 'false' : 'true');
        });
        app.querySelectorAll('.pb-cat-caret:not(.pb-cat-root-caret)').forEach(caret => {
          caret.addEventListener('click', (e) => {
            e.stopPropagation();
            const l1 = caret.closest('.pb-cat-l1');
            if (!l1) return;
            l1.classList.toggle('collapsed');
            caret.setAttribute('aria-expanded', l1.classList.contains('collapsed') ? 'false' : 'true');
          });
        });
        app.querySelectorAll('.pb-cat-tree [role="button"]').forEach(el => {
          el.addEventListener('keydown', (e) => {
            if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); el.click(); }
          });
        });
        app.querySelector('.pb-search-form')?.addEventListener('submit', (e) => {
          e.preventDefault();
          const form = e.target;
          const q = form.q.value.trim();
          const params = new URLSearchParams();
          if (selectedCat) params.set('cat', selectedCat);
          if (q) params.set('q', q);
          navTo(params.toString() ? `/admin/problem-bank?${params.toString()}` : '/admin/problem-bank');
        });

        const openCategoryForm = (opts = {}) => {
          problemFormContainer.style.display = 'none';
          categoryFormContainer.style.display = '';
          catForm.reset();
          catForm.cat_id.value = opts.cat_id || '';
          catForm.level.value = String(opts.level || 1);
          catForm.parent_id.value = opts.parent_id || '';
          catForm.name.value = opts.name || '';
          formTitle.textContent = opts.cat_id ? '编辑分类' : (opts.parent_id ? '添加子分类' : '添加一级分类');
          submitBtn.setAttribute('form', 'problem-bank-category-form');
          drawerRoot.classList.add('drawer-open');
        };
        const closeDrawer = () => drawerRoot.classList.remove('drawer-open');

        app.querySelector('[data-action="close-drawer-form"]')?.addEventListener('click', closeDrawer);

        app.querySelector('[data-action="add-category"]')?.addEventListener('click', () => {
          if (isSelectedLevel1) openCategoryForm({ parent_id: selectedCat, level: 2 });
          else openCategoryForm();
        });
        app.querySelector('[data-action="edit-category"]')?.addEventListener('click', () => {
          if (!selectedCatData) return;
          openCategoryForm({
            cat_id: selectedCat, name: selectedCatData.name,
            level: selectedCatData.level,
            parent_id: selectedCatData.parent_id ? String(selectedCatData.parent_id) : '',
          });
        });
        app.querySelector('[data-action="delete-category"]')?.addEventListener('click', async () => {
          if (!selectedCatData) return;
          if (!await showConfirm(`确认删除分类"${selectedCatData.name}"？`)) return;
          try {
            await api(`/api/problem-bank-categories/${selectedCat}`, { method: 'DELETE' });
            showToast('分类已删除');
            const parentId = selectedCatData.parent_id ? String(selectedCatData.parent_id) : '';
            navTo(parentId ? `/admin/problem-bank?cat=${parentId}` : '/admin/problem-bank');
          } catch (err) {
            showToast(err.message || '删除失败', 'error', 10000);
          }
        });

        catForm.addEventListener('submit', async (e) => {
          e.preventDefault();
          submitBtn.disabled = true;
          const data = {
            scope: 'global',
            name: catForm.name.value.trim(),
            level: Number(catForm.level.value),
            parent_id: catForm.parent_id.value || undefined,
          };
          try {
            if (catForm.cat_id.value) {
              await api(`/api/problem-bank-categories/${catForm.cat_id.value}`, { method: 'PUT', data });
              showToast('分类已更新');
            } else {
              await api('/api/problem-bank-categories', { method: 'POST', data });
              showToast('分类已创建');
            }
            closeDrawer();
            rerenderApp();
          } catch (err) {
            showToast(err.message || '保存失败', 'error', 10000);
          } finally {
            submitBtn.disabled = false;
          }
        });

        bindProblemForm(app, {
          escapeHtml, api, showToast, rerenderApp, navTo,
          scope: 'global', groupId: null, categories,
          idPrefix: 'pb-problem-',
          basePath: '/admin/problem-bank',
          selectedCat: selectedCat || null,
        });
      }
    };
  }

  async function renderAdminGroupBrowseTab(ctx, publicGroup) {
    const selectedGroupId = String(ctx.query.group_id || '');
    const page = Math.max(1, Number(ctx.query.page) || 1);
    const size = 20;

    let groupsList = [];
    try {
      const resp = await api('/api/groups', { query: { includeAll: '1' } });
      groupsList = (Array.isArray(resp) ? resp : (resp?.data?.list || resp?.data || [])).filter(g => !g.is_public);
    } catch (e) { showToast('加载小组列表失败', 'error'); }

    let groupCats = [];
    let result = { list: [], total: 0, page, size };
    if (selectedGroupId) {
      try {
        const [catResp, probResp] = await Promise.all([
          api('/api/problem-bank-categories', { query: { scope: 'group', group_id: selectedGroupId } }),
          api('/api/bank-problems', {
            query: {
              scope: 'group', group_id: selectedGroupId,
              parent_category_id: ctx.query.category_id ? undefined : (ctx.query.cat_l1 || undefined),
              category_id: ctx.query.category_id || undefined,
              question_type: ctx.query.question_type || undefined,
              q: ctx.query.q || undefined,
              page, size,
            },
          }),
        ]);
        groupCats = catResp?.data || [];
        result = probResp?.data || result;
      } catch (e) { showToast('加载题目失败', 'error'); }
    }

    const groupLevel1Cats = groupCats.filter(c => c.level === 1).sort((a, b) => a.name.localeCompare(b.name));
    const groupLevel2Cats = groupCats.filter(c => c.level === 2);
    const catL1FilterOptions = groupLevel1Cats
      .map(c => `<option value="${escapeHtml(String(c._id))}" ${ctx.query.cat_l1 === String(c._id) ? 'selected' : ''}>${escapeHtml(c.name)}</option>`)
      .join('');
    const catL2FilterOptions = ctx.query.cat_l1
      ? groupLevel2Cats.filter(c => String(c.parent_id) === ctx.query.cat_l1)
          .map(c => `<option value="${escapeHtml(String(c._id))}" ${ctx.query.category_id === String(c._id) ? 'selected' : ''}>${escapeHtml(c.name)}</option>`).join('')
      : '';
    const typeOptions = ['single_choice', 'multiple_choice', 'true_false', 'fill_blank']
      .map(t => `<option value="${t}" ${ctx.query.question_type === t ? 'selected' : ''}>${QUESTION_TYPE_LABELS[t] || t}</option>`)
      .join('');

    const catNameMap = {};
    groupCats.forEach(c => { catNameMap[String(c._id)] = c.name; });

    const rows = (result.list || []).map(p => `<tr>
      <td>${escapeHtml(String(p.ID ?? p._id ?? '-'))}</td>
      <td>${escapeHtml(p.title)}</td>
      <td>${escapeHtml(QUESTION_TYPE_LABELS[p.question_type] || p.question_type || '-')}</td>
      <td>${'★'.repeat(p.difficulty || 1)}</td>
      <td>${escapeHtml(catNameMap[String(p.category_id)] || '-')}</td>
      <td><button class="btn small" data-action="archive-problem" data-problem-id="${escapeHtml(String(p._id))}" data-problem-title="${escapeHtml(p.title)}">归档</button></td>
    </tr>`).join('');

    const totalCount = result.total || 0;
    const pageSize = result.size || size;
    const currentPage = result.page || page;
    const pager = renderPager(
      { total: totalCount, pages: Math.ceil(totalCount / pageSize) || 1, current: currentPage, size: pageSize },
      '/admin/problem-bank',
      { tab: 'group-browse', group_id: selectedGroupId || undefined, q: ctx.query.q || undefined, cat_l1: ctx.query.cat_l1 || undefined, category_id: ctx.query.category_id || undefined, question_type: ctx.query.question_type || undefined },
    );

    const contentHtml = `<section class="admin-main-drawer drawer-shell">
      <div class="left">
        <h3 class="section-title">小组题目浏览</h3>
        <div class="toolbar">
          <div class="is-flex-center-gap10">
            <a class="btn small" href="#/admin/problem-bank">全局题库</a>
            <a class="pb-tab-btn active" href="#/admin/problem-bank?tab=group-browse">小组题目浏览</a>
          </div>
        </div>
        <div class="form-group">
          <label class="form-label" for="group-browse-selector">选择小组</label>
          <select class="select is-w-full-max-300" id="group-browse-selector">
            <option value="">请选择小组</option>${groupsList.map(g => `<option value="${escapeHtml(String(g._id || g.ID))}" ${selectedGroupId === String(g._id || g.ID) ? 'selected' : ''}>${escapeHtml(g.title || g.name || '-')}</option>`).join('')}
          </select>
        </div>
        ${selectedGroupId ? `
        <div class="form-group"><span class="form-label">筛选该小组题库</span></div>
        <form id="group-browse-filter" class="toolbar is-mb-10">
          <select class="select" name="cat_l1" aria-label="一级分类筛选"><option value="">全部一级</option>${catL1FilterOptions}</select>
          <select class="select" name="category_id" aria-label="二级分类筛选"><option value="">全部二级</option>${catL2FilterOptions}</select>
          <select class="select" name="question_type" aria-label="题型筛选"><option value="">全部题型</option>${typeOptions}</select>
          <input class="field" name="q" value="${escapeHtml(ctx.query.q || '')}" placeholder="搜索标题" aria-label="搜索题目" />
          <button class="btn small" type="submit">筛选</button>
        </form>
        <div class="table-wrap">
          <table class="table">
            <thead><tr><th>ID</th><th>标题</th><th>题型</th><th>难度</th><th>分类</th><th>操作</th></tr></thead>
            <tbody>${rows || '<tr><td colspan="6" class="empty">暂无题目</td></tr>'}</tbody>
          </table>
        </div>
        ${pager}
        ` : '<p class="empty">请选择小组查看题目</p>'}
      </div>
    </section>`;

    return {
      html: shellAdmin(contentHtml, 'problem-bank', { publicGroup }),
      bind() {
        const groupSel = app.querySelector('#group-browse-selector');
        if (groupSel) {
          groupSel.addEventListener('change', () => {
            const val = groupSel.value;
            navTo(val ? `/admin/problem-bank?tab=group-browse&group_id=${val}` : '/admin/problem-bank?tab=group-browse');
          });
        }
        const filterForm = app.querySelector('#group-browse-filter');
        if (filterForm) {
          const l1FilterSel = filterForm.querySelector('select[name="cat_l1"]');
          const l2FilterSel = filterForm.querySelector('select[name="category_id"]');
          if (l1FilterSel) {
            l1FilterSel.addEventListener('change', () => {
              const subs = groupLevel2Cats.filter(c => String(c.parent_id) === l1FilterSel.value);
              l2FilterSel.innerHTML = '<option value="">全部二级</option>' + subs.map(s => `<option value="${escapeHtml(String(s._id))}">${escapeHtml(s.name)}</option>`).join('');
            });
          }
          filterForm.addEventListener('submit', (e) => {
            e.preventDefault();
            const fd = new FormData(filterForm);
            const params = new URLSearchParams({ tab: 'group-browse', group_id: selectedGroupId });
            if (fd.get('cat_l1')) params.set('cat_l1', fd.get('cat_l1'));
            if (fd.get('category_id')) params.set('category_id', fd.get('category_id'));
            if (fd.get('question_type')) params.set('question_type', fd.get('question_type'));
            if (fd.get('q')) params.set('q', fd.get('q'));
            navTo(`/admin/problem-bank?${params.toString()}`);
          });
        }
        app.querySelectorAll('[data-action="archive-problem"]').forEach(btn => {
          btn.addEventListener('click', async () => {
            const problemId = btn.dataset.problemId;
            const problemTitle = btn.dataset.problemTitle;
            try {
              const catResp = await api('/api/problem-bank-categories', { query: { scope: 'global' } });
              const globalCats = catResp?.data || [];
              const globalLevel1 = globalCats.filter(c => c.level === 1).sort((a, b) => a.name.localeCompare(b.name));
              const globalLevel2 = globalCats.filter(c => c.level === 2);
              if (!globalLevel2.length) { showToast('请先创建全局二级分类', 'error', 10000); return; }

              const overlay = document.createElement('div');
              overlay.className = 'modal-mask is-archive-overlay';
              overlay.setAttribute('role', 'dialog');
              overlay.setAttribute('aria-modal', 'true');
              overlay.setAttribute('aria-label', '归档题目到全局题库');
              overlay.innerHTML = `<div class="is-archive-dialog">
                <h3 id="archive-dialog-title" class="is-confirm-dialog-title">归档"${escapeHtml(problemTitle)}"到全局题库</h3>
                <div class="form-group">
                  <label class="form-label" for="archive-cat-level1">一级分类</label>
                  <select class="select is-w-full" id="archive-cat-level1">
                    <option value="">请选择</option>${globalLevel1.map(c => `<option value="${escapeHtml(String(c._id))}">${escapeHtml(c.name)}</option>`).join('')}
                  </select>
                </div>
                <div class="form-group">
                  <label class="form-label" for="archive-cat-level2">二级分类 <span class="is-required">*</span></label>
                  <select class="select is-w-full" id="archive-cat-level2">
                    <option value="">请先选择一级</option>
                  </select>
                </div>
                <div class="is-archive-actions">
                  <button class="btn" id="archive-cancel">取消</button>
                  <button class="btn primary" id="archive-confirm" disabled>确认归档</button>
                </div>
              </div>`;
              document.body.appendChild(overlay);
              const level1Sel = overlay.querySelector('#archive-cat-level1');
              const level2Sel = overlay.querySelector('#archive-cat-level2');
              const confirmBtn = overlay.querySelector('#archive-confirm');
              const cancelBtn = overlay.querySelector('#archive-cancel');
              const archiveTrigger = btn;
              const cleanup = () => { overlay.remove(); document.removeEventListener('keydown', trapHandler); window.removeEventListener('hashchange', cleanup); if (archiveTrigger && archiveTrigger.isConnected) try { archiveTrigger.focus(); } catch {} };
              const trapHandler = (e) => trapModalFocus(overlay, e, cleanup);
              document.addEventListener('keydown', trapHandler);
              window.addEventListener('hashchange', cleanup);
              level1Sel.addEventListener('change', () => {
                const subs = globalLevel2.filter(c => String(c.parent_id) === level1Sel.value);
                level2Sel.innerHTML = '<option value="">请选择</option>' + subs.map(s => `<option value="${escapeHtml(String(s._id))}">${escapeHtml(s.name)}</option>`).join('');
                confirmBtn.disabled = true;
              });
              level2Sel.addEventListener('change', () => { confirmBtn.disabled = !level2Sel.value; });
              cancelBtn.addEventListener('click', cleanup);
              overlay.addEventListener('click', (e) => { if (e.target === overlay) cleanup(); });
              confirmBtn.addEventListener('click', async () => {
                if (!level2Sel.value) return;
                confirmBtn.disabled = true;
                try {
                  await api(`/api/bank-problems/${problemId}/archive-to-global`, {
                    method: 'POST', data: { target_category_id: level2Sel.value },
                  });
                  showToast('已归档到全局题库');
                  cleanup();
                  rerenderApp();
                } catch (err) {
                  showToast(err.message || '归档失败', 'error', 10000);
                  confirmBtn.disabled = false;
                }
              });
              cancelBtn.focus();
            } catch (err) {
              showToast(err.message || '归档失败', 'error', 10000);
            }
          });
        });
      }
    };
  }

  async function renderAdminIdentityCooldowns(ctx = {}) {
    const auth = ensureAuthedUserPage();
    if (auth) return auth;
    if (!isWebsiteAdminLocal()) return adminGuard('identity-cooldowns', '仅站点管理员可访问');
    const publicGroup = await getPublicGroupCached();
    const query = { provider: String(ctx.query?.provider || ''), released_by: String(ctx.query?.released_by || '') };
    let loadError = '';
    const response = await api('/api/admin/identity/cooldowns', { query }).catch(error => {
      loadError = error.message || '冷却记录加载失败';
      return null;
    });
    const data = response?.data || { items: [], total: 0 };
    const providers = { email: '邮箱', gitcode: 'GitCode', huawei: '华为账号' };
    const rows = (data.items || []).map(item => `<tr>
      <td>${escapeHtml(providers[item.provider] || item.provider)}</td><td>${escapeHtml(item.value)}</td>
      <td>${item.released_by_nickname ? `${escapeHtml(item.released_by_nickname)} (${escapeHtml(String(item.released_by))})` : escapeHtml(String(item.released_by))}</td>
      <td>${escapeHtml(fmtDate(item.released_at))}</td><td>${escapeHtml(fmtDate(item.available_at))}</td>
      <td><button class="btn small" type="button" data-clear-cooldown="${escapeHtml(item._id)}">解除冷却</button></td></tr>`).join('');
    return {
      html: shellAdmin(`<section class="identity-cooldown-page"><h3 class="section-title">身份冷却</h3>
        <form id="identity-cooldown-filter" class="toolbar">
          <label>身份类型 <select class="select" name="provider"><option value="">全部</option>${Object.entries(providers).map(([value, label]) =>
            `<option value="${value}" ${query.provider === value ? 'selected' : ''}>${label}</option>`).join('')}</select></label>
          <label>用户 ID <input class="field" name="released_by" type="number" min="1" value="${escapeHtml(query.released_by)}" /></label>
          <button class="btn primary" type="submit">查询</button><a href="${hashPath('/admin/identity-cooldowns')}">重置</a></form>
        ${loadError ? `<p role="alert">${escapeHtml(loadError)}</p>` : `<p>共 ${Number(data.total) || 0} 条${data.has_more ? '，当前结果已截断' : ''}</p>`}
        <div class="table-wrap"><table class="table"><thead><tr><th>类型</th><th>身份</th><th>解绑用户</th><th>解绑时间</th><th>可用时间</th><th>操作</th></tr></thead>
        <tbody>${rows || `<tr><td colspan="6" class="empty">${query.provider || query.released_by ? '无匹配记录' : '暂无冷却记录'}</td></tr>`}</tbody></table></div></section>`, 'identity-cooldowns', { publicGroup }),
      bind() {
        app.querySelector('#identity-cooldown-filter')?.addEventListener('submit', event => {
          event.preventDefault();
          const form = event.currentTarget;
          navTo('/admin/identity-cooldowns', { provider: form.provider.value, released_by: form.released_by.value });
        });
        app.querySelectorAll('[data-clear-cooldown]').forEach(button => button.addEventListener('click', async () => {
          if (button.disabled) return;
          button.disabled = true;
          try {
            if (!await showConfirm('解除此身份的解绑冷却？该身份将可立即重新绑定，此操作会记入审计日志。')) return;
            await api(`/api/admin/identity/cooldowns/${encodeURIComponent(button.dataset.clearCooldown)}`, { method: 'DELETE' });
            showToast('冷却已解除');
            rerenderApp();
          } catch (error) { showToast(error.message || '解除失败', 'error'); }
          finally { button.disabled = false; }
        }));
      }
    };
  }

  async function renderAdminAnnouncements(ctx = {}) {
    const auth = ensureAuthedUserPage();
    if (auth) return auth;
    if (!isWebsiteAdminLocal()) return adminGuard('announcements', '仅站点管理员可访问');
    const publicGroup = await getPublicGroupCached();

    const page = Math.max(1, Number(ctx?.query?.page || 1));
    const size = Math.min(100, Math.max(1, Number(ctx?.query?.size || 20)));
    const announcementsResp = await api('/api/announcements', { query: { page, limit: size, withCount: 1 } }).catch((error) => {
      showToast(error.message || '公告列表加载失败', 'error', 10000);
      return { list: [], total: 0 };
    });
    const annList = Array.isArray(announcementsResp) ? announcementsResp : (announcementsResp.list || []);
    const annTotal = Array.isArray(announcementsResp) ? annList.length : Number(announcementsResp.total || annList.length);
    const annPager = pagination(Array.from({ length: annTotal }), page, size);
    const fmtTime = (value) => {
      const time = new Date(value).getTime();
      if (!Number.isFinite(time)) return '-';
      const d = new Date(time);
      const mm = String(d.getMonth() + 1).padStart(2, '0');
      const dd = String(d.getDate()).padStart(2, '0');
      const hh = String(d.getHours()).padStart(2, '0');
      const mi = String(d.getMinutes()).padStart(2, '0');
      return `${d.getFullYear()}-${mm}-${dd} ${hh}:${mi}`;
    };
    const rows = annList.map((item) => {
      const annId = String(item?._id || '');
      return `<tr>
        <td><span class="ann-type-tag ${item.type === '活动' ? 'is-activity' : 'is-info'}">${escapeHtml(item.type || '通知')}</span></td>
        <td class="ann-title-cell" title="${escapeHtml(item.title || '')}">${escapeHtml(item.title || '-')}</td>
        <td class="ann-content-cell" title="${escapeHtml(item.content || '')}">${escapeHtml(item.content || '-')}</td>
        <td>${escapeHtml(fmtTime(item.create_time))}</td>
        <td class="ann-actions">
          <button class="btn small" type="button" data-action="edit-announcement" data-ann-id="${escapeHtml(annId)}">编辑</button>
          <button class="btn small" type="button" data-action="delete-announcement" data-ann-id="${escapeHtml(annId)}">删除</button>
        </td>
      </tr>`;
    }).join('');

    const contentHtml = `<section class="admin-main-drawer drawer-shell drawer-wide announcement-admin-page">
      <div class="left">
        <div class="toolbar">
          <h3 class="section-title is-mb-0">公告管理</h3>
          <button class="btn primary small" type="button" data-action="create-announcement">新增公告</button>
        </div>
        <div class="table-wrap">
          <table class="table announcement-admin-table">
            <thead><tr><th>类型</th><th>标题</th><th>内容</th><th>发布时间</th><th>操作</th></tr></thead>
            <tbody>${rows || '<tr><td colspan="5" class="empty">暂无公告</td></tr>'}</tbody>
          </table>
        </div>
        ${renderFrontPager(annPager, '/admin/announcements')}
      </div>
      <aside class="right drawer-panel">
        <div class="drawer-static-body">
          <h3 class="section-title is-mb-12" data-role="announcement-form-title">新增公告</h3>
          <form id="announcement-form" class="announcement-form">
            <input type="hidden" name="ann_id" />
            <div class="form-group"><label class="form-label">类型</label>
              <select class="select" name="type"><option value="通知">通知</option><option value="活动">活动</option></select>
            </div>
            <div class="form-group"><label class="form-label">标题（60 字内）</label><input class="field" name="title" maxlength="60" placeholder="请输入公告标题" required /></div>
            <div class="form-group"><label class="form-label">内容（5000 字内）</label><textarea class="textarea is-textarea-tall" name="content" rows="20" maxlength="5000" placeholder="请输入公告内容" required></textarea></div>
          </form>
        </div>
        <div class="drawer-static-foot">
          <button class="btn" type="button" data-action="close-announcement-form">取消</button>
          <button class="btn primary" type="submit" form="announcement-form">保存</button>
        </div>
      </aside>
    </section>`;

    return {
      html: shellAdmin(contentHtml, 'announcements', { publicGroup }),
      bind() {
        const drawerRoot = app.querySelector('.announcement-admin-page');
        const form = app.querySelector('#announcement-form');
        if (!drawerRoot || !form) return;
        const annById = new Map(annList.map((item) => [String(item._id), item]));
        let submitting = false;
        const panel = drawerRoot.querySelector('.drawer-panel');
        const background = [drawerRoot.querySelector('.left'), app.querySelector('.admin-side')].filter(Boolean);
        let trigger = null, previousOverflow = null;
        const trapHandler = event => {
          if (!document.querySelector('.is-confirm-overlay')) trapModalFocus(panel, event, closeForm);
        };
        const openForm = (item = null) => {
          if (submitting) return;
          trigger = document.activeElement;
          previousOverflow ??= document.body.style.overflow;
          document.body.style.overflow = 'hidden';
          background.forEach(element => element.setAttribute('inert', ''));
          panel.setAttribute('role', 'dialog');
          panel.setAttribute('aria-modal', 'true');
          panel.setAttribute('aria-label', item ? '编辑公告' : '新增公告');
          document.addEventListener('keydown', trapHandler);
          window.addEventListener('hashchange', closeForm, { once: true });
          form.reset();
          form.ann_id.value = item?._id || '';
          form.type.value = item?.type || '通知';
          form.title.value = item?.title || '';
          form.content.value = item?.content || '';
          const title = app.querySelector('[data-role="announcement-form-title"]');
          if (title) title.textContent = item ? '编辑公告' : '新增公告';
          drawerRoot.classList.add('drawer-open');
          form.title.focus();
        };
        const closeForm = () => {
          drawerRoot.classList.remove('drawer-open');
          background.forEach(element => element.removeAttribute('inert'));
          document.removeEventListener('keydown', trapHandler);
          window.removeEventListener('hashchange', closeForm);
          if (previousOverflow !== null) document.body.style.overflow = previousOverflow;
          previousOverflow = null;
          if (trigger?.isConnected) trigger.focus();
        };
        const reload = () => rerenderApp();

        app.querySelector('[data-action="create-announcement"]')?.addEventListener('click', () => openForm());
        app.querySelector('[data-action="close-announcement-form"]')?.addEventListener('click', closeForm);
        app.querySelectorAll('[data-action="edit-announcement"]').forEach((button) => {
          button.addEventListener('click', () => openForm(annById.get(button.dataset.annId)));
        });
        app.querySelectorAll('[data-action="delete-announcement"]').forEach((button) => {
          button.addEventListener('click', async () => {
            const item = annById.get(button.dataset.annId);
            if (!item) return;
            if (!(await showConfirm(`确定删除公告「${item.title}」吗？`))) return;
            try {
              await api(`/api/announcements/${button.dataset.annId}`, { method: 'DELETE' });
              showToast('公告已删除');
              reload();
            } catch (error) {
              showToast(error.message || '删除失败', 'error', 10000);
            }
          });
        });
        form.addEventListener('submit', async (event) => {
          event.preventDefault();
          if (submitting) return;
          const payload = {
            type: form.type.value,
            title: form.title.value.trim(),
            content: form.content.value.trim()
          };
          if (!payload.title || !payload.content) {
            showToast('标题和内容不能为空', 'error');
            return;
          }
          const editingId = form.ann_id.value;
          submitting = true;
          const submitButton = drawerRoot.querySelector('[type="submit"][form="announcement-form"]');
          if (submitButton) submitButton.disabled = true;
          try {
            if (editingId) {
              await api(`/api/announcements/${editingId}`, { method: 'PUT', data: payload });
              showToast('公告已更新');
            } else {
              await api('/api/announcements', { method: 'POST', data: payload });
              showToast('公告已创建');
            }
            closeForm();
            reload();
          } catch (error) {
            showToast(error.message || '保存失败', 'error', 10000);
          } finally {
            submitting = false;
            if (submitButton) submitButton.disabled = false;
          }
        });
        return closeForm;
      }
    };
  }

  return {
    adminGuard,
    ensureGroupAdminPage,
    renderAdminGroups,
    renderAdminSubmissions,
    renderAdminStats,
    renderAdminOperators,
    renderAdminJudgeMachines,
    renderAdminProblemBank,
    renderAdminAnnouncements,
    renderAdminIdentityCooldowns
  };
}
