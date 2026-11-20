import { createFocusTrap } from '../../ui/shared.js';

export function createGroupAdminMemberPages(deps) {
  const {
    app,
    state,
    navTo,
    rerenderApp,
    compact,
    groupAdminPath,
    escapeHtml,
    fmtDate,
    shellGroupAdmin,
    pagination,
    groupMembership,
    isWebsiteAdminLocal,
    normalizeObjectIdToken,
    renderPager,
    api,
    showToast,
    isBlockingErrorModalOpen,
    lockBodyForModal,
    unlockBodyForModal,
    getUsersByObjectId,
    ensureGroupAdminPage,
    clearGroupCache
  } = deps;

async function renderGroupAdminMembers(ctx) {
  const groupId = ctx.params.groupId;
  const keyword = String(ctx.query.q || '').trim().toLowerCase();
  const page = Math.max(1, Number(ctx.query.page || 1));
  const size = Math.max(1, Number(ctx.query.size || 20));
  const guard = await ensureGroupAdminPage(groupId, 'members');
  if (guard.blocked) return guard.response;
  const group = guard.group;
  const currentMember = state.user ? groupMembership(group, state.user._id) : null;
  const canAdjustPrivilege = isWebsiteAdminLocal() || Number(currentMember?.privilege) === 0;
  const canRemoveMembers = isWebsiteAdminLocal() || Number(currentMember?.privilege) === 0;
  // [唯一管理员保护] 组内 privilege=0 成员数（用于移除/降级禁用判断）
  const adminCount = (group.users || []).filter((u) => Number(u?.privilege) === 0).length;
  // [助教权限] 助教(1)可编辑权限低于自己的成员(2)的昵称；组长(0)/站点管理员可编辑任何人。
  // 自助例外：任何角色都可编辑自己的昵称（后端 isSelf 同款口径），助教不必绕道概览页 chip
  const myPrivilege = Number(currentMember?.privilege);
  const canEditTarget = (targetPrivilege, targetUserId) => {
    if (isWebsiteAdminLocal()) return true;
    if (state.user && String(targetUserId) === String(state.user._id)) return true; // 自己
    if (myPrivilege === 0) return true;                        // 组长：任何人（含共同组长，保留旧能力）
    if (myPrivilege === 1) return Number(targetPrivilege) > 1; // 助教：仅无权限成员
    return false;
  };
  const users = group.users || [];
  const userMap = await getUsersByObjectId(users.map((item) => item.user_id));
  const memberPrivilegeLabel = (value) => {
    if (Number(value) === 0) return '管理员';
    if (Number(value) === 1) return '助教';
    return '无权限';
  };

  const memberIdSet = new Set(users.map((item) => String(item.user_id)));
  const pendingResp = await api(`/api/groups/${groupId}/invitations`, {
    query: { operatorId: state.user?._id }
  }).catch(() => []);
  const pendingInvites = (Array.isArray(pendingResp) ? pendingResp : []).filter(
    (item) => item && item.userId && !memberIdSet.has(String(item.userId))
  );
  const pendingUserMap = await getUsersByObjectId(pendingInvites.map((item) => item.userId));
  const displayUserId = (profile, fallbackValue) => {
    const candidate = profile?.ID ?? profile?.id;
    if (candidate !== undefined && candidate !== null && String(candidate).trim() !== '') {
      return String(candidate).trim();
    }
    const raw = String(fallbackValue ?? '').trim();
    if (!raw) return '-';
    if (/^\d+$/.test(raw)) return raw;
    if (normalizeObjectIdToken(raw)) return '-';
    return raw;
  };

  const filteredMembers = users.filter((member) => {
    if (!keyword) return true;
    const profile = userMap.get(String(member.user_id));
    const rawId = displayUserId(profile, member.user_id);
    // [null 语义] 新语义下 member.nickname 可为 null——join 会产生字面量 "null"，
    // 搜索 "null" 会误命中所有未设置昵称的成员；各段显式兜底空串
    return [profile?.nickname || '', profile?.email || '', member.nickname || '', rawId].join(' ').toLowerCase().includes(keyword);
  });
  const pager = pagination(filteredMembers, page, size);

  const html = shellGroupAdmin(
    `${pendingInvites.length ? `<section class="card section is-mb-12">
      <h3 class="section-title is-section-title-24-12">待接受邀请用户</h3>
      <div class="table-wrap">
        <table class="table">
          <thead><tr><th>用户名</th><th>用户ID</th><th>权限</th><th>操作</th></tr></thead>
          <tbody>
            ${pendingInvites
              .map((item) => {
                const profile = pendingUserMap.get(String(item.userId));
                const idText = displayUserId(profile, item.userId);
                return `<tr>
                <td>${escapeHtml(profile?.nickname || profile?.email || item.userId)}</td>
                <td>${escapeHtml(idText)}</td>
                <td>${escapeHtml(memberPrivilegeLabel(item.privilege))}</td>
                <td><a href="#" data-action="withdraw-invite" data-user-id="${item.userId}" data-message-id="${item.messageId || ''}">撤销邀请</a></td>
              </tr>`;
              })
              .join('')}
          </tbody>
        </table>
      </div>
    </section>` : ''}
    <section class="admin-main-drawer drawer-shell">
      <div class="left">
        <div class="toolbar">
          <button class="btn primary small" data-action="focus-invite-member" aria-haspopup="dialog">添加成员</button>
          <form id="group-admin-member-search" class="is-flex1-search">
            <input class="field" name="q" value="${escapeHtml(ctx.query.q || '')}" placeholder="输入用户名/组内昵称/邮箱/ID" aria-label="搜索用户名、昵称、邮箱或用户ID" />
            <button class="btn small" type="submit">搜索</button>
          </form>
        </div>
        <div class="table-wrap">
          <table class="table">
            <thead><tr><th>用户名</th><th>用户ID</th>${!group?.is_public ? '<th>组内昵称</th>' : ''}<th>加入时间</th><th>权限</th><th>操作</th></tr></thead>
            <tbody>
              ${pager.rows
                .map((member) => {
                  const profile = userMap.get(String(member.user_id));
                  const idText = displayUserId(profile, member.user_id);
                  return `<tr>
                  <td>${escapeHtml(profile?.nickname || profile?.email || String(member.user_id))}</td>
                  <td>${escapeHtml(idText)}</td>
                  ${!group?.is_public ? `<td><span class="member-nickname-cell" title="${escapeHtml(member.nickname || '-')}">${escapeHtml(member.nickname || '-')}</span></td>` : ''}
                  <td>${fmtDate(member.join_time)}</td>
                  <td>${escapeHtml(memberPrivilegeLabel(member.privilege))}</td>
                  <td class="is-flex-gap10">
                    ${
                      canEditTarget(member.privilege, member.user_id)
                        ? `<a href="#" data-action="edit-member" data-user-id="${member.user_id}" data-privilege="${[0,1,2].includes(Number(member.privilege)) ? Number(member.privilege) : 2}" data-nickname="${escapeHtml(member.nickname || '')}" data-username="${escapeHtml(profile?.nickname || profile?.email || String(member.user_id))}" data-sole-admin="${Number(member.privilege) === 0 && adminCount === 1 && !group?.is_public ? '1' : ''}">编辑</a>`
                        : ''
                    }
                    ${canRemoveMembers && !(Number(member.privilege) === 0 && adminCount === 1 && !group?.is_public) ? `<a href="#" data-action="remove-member" data-user-id="${member.user_id}" data-username="${escapeHtml(profile?.nickname || profile?.email || String(member.user_id))}">移除</a>` : ''}
                  </td>
                </tr>`;
                })
                .join('') || `<tr><td colspan="${!group?.is_public ? 6 : 5}" class="empty">暂无成员</td></tr>`}
            </tbody>
          </table>
        </div>
        ${renderPager(pager, groupAdminPath(group, 'members'), compact({ q: ctx.query.q || undefined, size }))}
      </div>
      <aside class="right drawer-panel" id="group-admin-member-drawer" role="dialog" aria-modal="true" aria-hidden="true" aria-label="添加成员" tabindex="-1" data-role="member-drawer">
        <div class="drawer-static-body">
          <h3 class="section-title is-mb-12" data-role="member-form-title">添加成员</h3>
          <form id="group-admin-member-form">
            <input type="hidden" name="user_id" />
            <p class="section-sub" data-role="edit-identity-line" style="display:none;margin-bottom:12px;"></p>
            <div class="form-group" data-role="invite-email-group"><label class="form-label" for="member-email-input">被邀请组织成员邮箱</label><input class="field" id="member-email-input" type="email" name="email" placeholder="请输入成员邮箱" required /></div>
            <div class="form-group" data-role="edit-nickname-group" style="display:none"><label class="form-label" for="member-nickname-input">组内昵称</label><input class="field" id="member-nickname-input" name="nickname" maxlength="100" placeholder="留空则清除昵称" autocomplete="off" aria-describedby="member-nickname-help" /><p class="section-sub is-mt-8" id="member-nickname-help">该昵称显示在本组榜单与提交记录中；留空则清除；不能使用邮箱或手机号格式。</p></div>
            <div class="form-group" data-role="privilege-group"><label class="form-label" for="member-privilege-select">权限</label>
              <select class="select" id="member-privilege-select" name="privilege">
                ${
                  canAdjustPrivilege
                    ? `<option value="0">管理员</option>
                <option value="1">助教</option>
                <option value="2" selected>无权限</option>`
                    : '<option value="2" selected>无权限</option>'
                }
              </select>
              ${canAdjustPrivilege ? '' : '<p class="section-sub is-mt-8">助教不可修改成员权限，默认以无权限邀请</p>'}
            </div>
          </form>
        </div>
        <div class="drawer-static-foot">
          <button class="btn" type="button" data-action="reset-member-form">取消</button>
          <button class="btn primary" type="submit" form="group-admin-member-form">确定</button>
        </div>
      </aside>
    </section>
    `,
    'members',
    groupId,
    group.title || group.name,
    { group }
  );

  return {
    html,
    bind() {
      const searchForm = app.querySelector('#group-admin-member-search');
      if (searchForm) {
        searchForm.addEventListener('submit', (event) => {
          event.preventDefault();
          navTo(groupAdminPath(group, 'members'), {
            q: searchForm.q.value.trim()
          });
        });
      }

      const drawerRoot = app.querySelector('.admin-main-drawer.drawer-shell');
      const drawerPanel = app.querySelector('[data-role="member-drawer"]');
      // [D2 模态语义] 记录触发元素用于焦点归还；开/关切换 aria-hidden（关闭态对读屏隐藏）
      let drawerTriggerBtn = null;
      const openDrawer = () => {
        // [IME 复位] 每次打开抽屉复位组词标志
        app.__memberComposing = false;
        if (drawerRoot) drawerRoot.classList.add('drawer-open');
        if (drawerPanel) drawerPanel.setAttribute('aria-hidden', 'false');
        // [a11y 对齐] 抽屉标注了 aria-modal，行为须与语义一致：打开时锁定背景滚动
        //（与平台 overlay 弹窗的 lockBodyForModal 同款，reason 计数支持嵌套弹层）
        lockBodyForModal('member-drawer');
      };
      // [部分失败刷新] 权限步已生效但昵称步失败时保留抽屉供重试；用户若直接关闭
      // 抽屉，已生效的权限变更需在关闭时刷新表格（否则页面保持旧值直到下次导航）
      let privilegeDirty = false;
      // [in-flight 全路径防护] 标志声明在 bind() 顶层所有引用之前（对齐 group.js
      // 的 P0 修复口径——此前声明在引用之后，Esc 处理器闭包虽延迟执行不踩 TDZ，
      // 但同步 dispatchEvent 即踩 ReferenceError）
      let memberSubmitInFlight = false;
      const guardCloseDuringSubmit = () => {
        if (memberSubmitInFlight) {
          showToast('操作进行中，请等待完成', 'warning');
          return true;
        }
        return false;
      };
      const closeDrawer = () => {
        if (drawerRoot) drawerRoot.classList.remove('drawer-open');
        if (drawerPanel) drawerPanel.setAttribute('aria-hidden', 'true');
        unlockBodyForModal('member-drawer');
        if (privilegeDirty) {
          privilegeDirty = false;
          clearGroupCache(groupId);
          rerenderApp();
        }
        if (drawerTriggerBtn && drawerTriggerBtn.isConnected) {
          try { drawerTriggerBtn.focus({ preventScroll: true }); } catch (_) { drawerTriggerBtn.focus(); }
        }
        drawerTriggerBtn = null;
        // [已知限制] 提交成功/失败路径随后的 rerenderApp 会销毁触发元素，焦点回落 body——
        // 这是平台所有 rerenderApp 流程的普遍现状，接受（防陈旧回滚的刷新优先级更高）
      };
      // [可访问性] Esc 关闭抽屉（对齐旧编辑弹窗的键盘能力）。
      // [监听器去重] app 元素跨 rerenderApp 持久存在，bind 每次渲染都会执行：
      // 把处理器引用挂在元素自身，先移除旧再绑定新，避免跨渲染无限累积
      // （与 contest-detail.js 的 prevXxxKeydownHandler 惯例同款）。
      // 挂 document 而非 app：焦点落在 body 时 keydown 不经过 app 会失效
      if (app.__memberEscHandler) {
        document.removeEventListener('keydown', app.__memberEscHandler);
      }
      app.__memberEscHandler = (event) => {
        // [IME] 组词期 Esc（isComposing）不关闭抽屉；[层级互斥] 阻断式错误弹窗
        // 打开期间让位（防"关闭错误弹窗的同一按键连带关抽屉、丢失待重试表单"）
        if (event.isComposing) return;
        // [跨页面残留守卫] 导航离开本页后 drawerRoot 已脱离文档（isConnected=false）：
        // 不拦截 Esc、不操作分离节点（否则会在其他页面吞掉 Esc 的浏览器默认行为）
        if (event.key === 'Escape' && !isBlockingErrorModalOpen() && drawerRoot && drawerRoot.isConnected && drawerRoot.classList.contains('drawer-open')) {
          if (guardCloseDuringSubmit()) return;
          event.preventDefault();
          closeDrawer();
        }
      };
      document.addEventListener('keydown', app.__memberEscHandler);
      // [D2 焦点圈围] 抽屉打开时 Tab 循环圈在抽屉内（共享函数）；
      // 阻断式错误弹窗打开期间挂起（防 Tab 被拽回遮罩后方）
      createFocusTrap(app, drawerPanel, () => !isBlockingErrorModalOpen() && drawerRoot && drawerRoot.classList.contains('drawer-open'));

      // [抽屉双模式] 添加成员与编辑成员共用右侧抽屉面板（与超级后台"公告编辑"同款交互）：
      // 隐藏 user_id 区分模式，邮箱/组内昵称两组字段按模式显隐，标题随模式切换。
      const memberForm = app.querySelector('#group-admin-member-form');
      const memberFormTitle = app.querySelector('[data-role="member-form-title"]');
      const inviteEmailGroup = app.querySelector('[data-role="invite-email-group"]');
      const editNicknameGroup = app.querySelector('[data-role="edit-nickname-group"]');
      const memberSubmitBtn = app.querySelector('button[form="group-admin-member-form"]');
      const editIdentityLine = app.querySelector('[data-role="edit-identity-line"]');
      const setMemberFormMode = (mode) => {
        if (memberFormTitle) memberFormTitle.textContent = mode === 'edit' ? '编辑成员' : '添加成员';
        if (drawerPanel) drawerPanel.setAttribute('aria-label', mode === 'edit' ? '编辑成员' : '添加成员');
        if (editIdentityLine) editIdentityLine.style.display = mode === 'edit' ? '' : 'none';

        // [助教权限] 助教无权改权限：编辑模式隐藏权限组，仅可改昵称
        // [唯一管理员保护] 唯一管理员不能自我降级：编辑模式禁用权限下拉
        const privilegeGroup = app.querySelector('[data-role="privilege-group"]');
        if (privilegeGroup) privilegeGroup.style.display = (mode === 'edit' && !canAdjustPrivilege) ? 'none' : '';
        const privilegeSelect = app.querySelector('#member-privilege-select');
        if (privilegeSelect) privilegeSelect.disabled = (mode === 'edit' && memberForm?.dataset.soleAdmin === '1');
        if (inviteEmailGroup) inviteEmailGroup.style.display = mode === 'edit' ? 'none' : '';
        if (editNicknameGroup) editNicknameGroup.style.display = (mode === 'edit' && !group?.is_public) ? '' : 'none';
        // [表单校验修复] 隐藏的 required 邮箱框会静默拦截编辑模式的提交（浏览器约束校验
        // 不豁免 display:none 字段）；编辑模式下禁用邮箱输入——disabled 字段不参与校验。
        if (memberForm && memberForm.email) memberForm.email.disabled = mode === 'edit';
      };
      const openInviteForm = (triggerBtn) => {
        if (!memberForm) return;
        memberForm.reset();
        memberForm.user_id.value = '';
        // [残留清理] reset() 只清表单控件不清 dataset：上一次编辑的 currentNickname/
        // currentPrivilege/soleAdmin 残留会让邀请模式误走编辑分支（当前靠 mode 判断
        // 恰好未触发，属脆弱的隐式正确）——显式清除
        delete memberForm.dataset.currentNickname;
        delete memberForm.dataset.currentPrivilege;
        delete memberForm.dataset.soleAdmin;
        setMemberFormMode('invite');
        if (memberForm.privilege) memberForm.privilege.value = '2';
        drawerTriggerBtn = triggerBtn || null;
        openDrawer();
        // [口径] 与昵称弹窗同款 preventScroll，避免打开抽屉时页面滚动跳动
        setTimeout(() => { if (drawerRoot?.classList.contains('drawer-open')) { try { memberForm.email?.focus({ preventScroll: true }); } catch { memberForm.email?.focus(); } } }, 60);
      };
      const openEditForm = (dataset, triggerBtn) => {
        if (!memberForm) return;
        memberForm.reset();
        drawerTriggerBtn = triggerBtn || null;
        memberForm.user_id.value = dataset.userId || '';
        memberForm.dataset.currentNickname = dataset.nickname || '';
        memberForm.dataset.currentPrivilege = dataset.privilege || '2';
        memberForm.dataset.soleAdmin = dataset.soleAdmin || '';
        if (editIdentityLine) {
          editIdentityLine.textContent = `正在编辑：${dataset.username || ''}`;
        }
        setMemberFormMode('edit');
        // [脏数据守卫] privilege 非法（undefined/非数值→NaN）时兜底为 '2'（无权限），
        // 防止 select 无匹配项落空串 → Number('')=0 → 静默提权为管理员
        if (memberForm.privilege) {
          const parsedPriv = Number(dataset.privilege);
          memberForm.privilege.value = [0,1,2].includes(parsedPriv) ? String(parsedPriv) : '2';
        }
        if (memberForm.nickname) memberForm.nickname.value = dataset.nickname || '';
        openDrawer();
        // [口径] 与昵称弹窗同款 preventScroll
        setTimeout(() => { if (drawerRoot?.classList.contains('drawer-open')) { try { memberForm.nickname?.focus({ preventScroll: true }); } catch { memberForm.nickname?.focus(); } } }, 60);
      };

      const inviteBtn = app.querySelector('[data-action="focus-invite-member"]');
      if (inviteBtn) inviteBtn.addEventListener('click', () => {
        if (guardCloseDuringSubmit()) return;
        openInviteForm(inviteBtn);
      });
      const memberCancelBtn = app.querySelector('[data-action="reset-member-form"]');
      if (memberCancelBtn) memberCancelBtn.addEventListener('click', () => {
        if (guardCloseDuringSubmit()) return;
        closeDrawer();
      });
      app.querySelectorAll('[data-action="edit-member"]').forEach((button) => {
        button.addEventListener('click', (event) => {
          event.preventDefault();
          if (guardCloseDuringSubmit()) return;
          openEditForm(button.dataset, button);
        });
      });

      if (memberForm) {
        // [IME·正确实现] SubmitEvent 无 isComposing——输入框 keydown 置标志法
        //（与昵称弹窗同款），submit 入口读标志拦截
        const memberNicknameInput = memberForm.nickname;
        const memberEmailInput = memberForm.email;
        [memberNicknameInput, memberEmailInput].filter(Boolean).forEach((input) => {
          input.addEventListener('keydown', (e) => {
            app.__memberComposing = Boolean(e.isComposing || e.keyCode === 229);
          });
          input.addEventListener('keyup', () => { app.__memberComposing = false; });
          // [IME 三重防护] compositionend 权威信号（防 keyup 配对断裂）
          input.addEventListener('compositionend', () => { app.__memberComposing = false; });
        });
        memberForm.addEventListener('submit', async (event) => {
          event.preventDefault();
          // [重入守卫] 与关闭路径的标志检查对称
          if (memberSubmitInFlight) return;
          if (app.__memberComposing) { showToast('输入法组词中，请先确认输入', 'warning'); return; }
          const editingUserId = String(memberForm.user_id.value || '').trim();
          if (memberSubmitBtn) memberSubmitBtn.disabled = true;
          memberSubmitInFlight = true;
          // [作用域修复] 标志必须在 try 外声明（catch 需要读取），且记录"结果"而非"意图"
          let privilegeStepSucceeded = false;
          let attemptedPrivilege = null;
          try {
            if (editingUserId) {
              // [两步写修复] 权限未变更则跳过 PUT：不为改昵称重发权限写，
              // 消除"昵称步失败→重试时用陈旧权限回滚"的窗口。
              // [助教自编辑修复] 无权限调整权限的角色（助教）编辑模式下权限组已隐藏，
              // 且受限 select 可能不含目标当前权限（如助教编辑自己 privilege=1 时
              // 选项只有 2）→ select 值不可信，一律视为未变更、不发权限步——
              // 否则必然触发多余的 PUT /privilege → 403，昵称步永远执行不到
              // [脏数据守卫] 非整数 privilege 一律视为"未变更"，不发权限步
              //（防止 NaN !== 0 → privilegeChanged=true → 静默提权）
              // [白名单守卫] 仅 {0,1,2} 合法——isFinite/isInteger 不够：
              // 越界有限值（3, -1, 1.5）经 select 落空串 → Number('')=0 → 静默提权
              const rawNextPrivilege = Number(memberForm.privilege.value);
              const rawCurrentPrivilege = Number(memberForm.dataset.currentPrivilege ?? rawNextPrivilege);
              const nextPrivilege = [0,1,2].includes(rawNextPrivilege) ? rawNextPrivilege : null;
              const currentPrivilege = [0,1,2].includes(rawCurrentPrivilege) ? rawCurrentPrivilege : null;
              attemptedPrivilege = nextPrivilege;
              const editNickname = String(memberForm.nickname?.value || '').trim();
              // [空白僵尸态] 存量值带首尾空白（迁移前遗留）时 trim 后与输入相等会
              // 误判"未检测到变更"导致无法归一化——原始值 ≠ trim 值时视为可变更
              const rawCurrentNickname = String(memberForm.dataset.currentNickname || '');
              const editCurrentNickname = rawCurrentNickname.trim();
              const privilegeChanged = canAdjustPrivilege
                && nextPrivilege !== null && currentPrivilege !== null
                && (nextPrivilege !== currentPrivilege);
              // [空输入=清除] 留空提交即清除昵称，与 placeholder 文案一致
              // [公开组守卫] 公开组编辑抽屉的昵称输入框虽隐藏但值仍填充——
              // 不加此前缀时，部署→迁移窗口内改权限会附带发昵称 PUT → 403 误报"部分失败"
              const nicknameChanged = !group?.is_public
                && (editNickname !== editCurrentNickname || rawCurrentNickname !== editCurrentNickname);
              if (!privilegeChanged && !nicknameChanged) {
                showToast('未检测到变更');
                closeDrawer();
                return;
              }
              if (privilegeChanged) {
                await api(`/api/groups/${groupId}/users/${editingUserId}/privilege`, {
                  method: 'PUT',
                  data: {
                    privilege: nextPrivilege
                  }
                });
                privilegeStepSucceeded = true;
              }
              if (nicknameChanged) {
                await api(`/api/groups/${groupId}/users/${editingUserId}/nickname`, {
                  method: 'PUT',
                  query: {},
                  data: { nickname: editNickname }
                });
              }
              // [反馈准确性] toast 按实际执行的步骤组合：仅权限→"权限已更新"；
              // 仅昵称→与 chip 弹窗同款"昵称已更新/已清除"；两者→"成员信息已更新"。
              // 此前自助场景恒报"昵称已更新"，改权限不改昵称时反馈与事实相反
              const isSelfEdit = state.user && String(editingUserId) === String(state.user._id);
              if (privilegeChanged && nicknameChanged) {
                showToast('成员信息已更新');
              } else if (privilegeChanged) {
                showToast('权限已更新');
              } else if (isSelfEdit) {
                showToast(editNickname ? '昵称已更新' : '昵称已清除');
              } else {
                showToast('成员已更新');
              }
            } else {
              const email = String(memberForm.email?.value || '').trim();
              if (!email) {
                showToast('请输入成员邮箱', 'error');
                memberForm.email?.focus();
                return;
              }
              const invitePrivilege = canAdjustPrivilege ? Number(memberForm.privilege.value) : 2;
              const inviteResp = await api(`/api/groups/${groupId}/invitations`, {
                method: 'POST',
                data: {
                  email,
                  privilege: invitePrivilege
                }
              });
              const targetUserId = String(inviteResp?.targetUserId || '').trim();
              if (!targetUserId) {
                throw new Error('邀请失败：未获取到目标用户');
              }
              showToast('邀请已发送');
            }
            // [组数据缓存] 编辑/邀请成功后清除组缓存，否则 rerenderApp 仍渲染旧成员数据
            privilegeDirty = false;
            clearGroupCache(groupId);
            closeDrawer();
            rerenderApp();
          } catch (error) {
            if (editingUserId && privilegeStepSucceeded) {
              // [两步写·部分失败] 权限步已生效、昵称步失败：保留抽屉与已输入内容供重试
              // （不再 rerenderApp 销毁表单），同步 dataset 防重试时重发权限写；
              // 提示必须区分"部分成功"，不能让用户误以为权限也没改成
              if (attemptedPrivilege != null) {
                memberForm.dataset.currentPrivilege = String(attemptedPrivilege);
              }
              privilegeDirty = true;
              showToast(`权限已更新，但昵称修改失败：${error.message || '请重试'}`, 'error');
            } else if (!editingUserId && error?.status === 409) {
              // [邀请 409 双语义] "user already in group"（已是成员）与
              // "invite already exists"（已有待接受邀请）是两种不同事实——
              // 统一映射为"已在小组中"会把后者误诊（成员列表查无此人）
              const inviteMsg = error?.payload?.message || '';
              showToast(
                inviteMsg === 'invite already exists'
                  ? '已向该用户发出邀请，待对方接受'
                  : '该用户已在小组中',
                'error'
              );
            } else {
              // 全失败（权限 PUT 本身被拒/网络错误）：保留表单与已输入内容，仅提示。
              // [并发信号] 编辑模式下 409/404 说明组数据已被他人并发修改（唯一管理员
              // 竞态/目标被移出），关闭抽屉时应刷新表格——与后端"请刷新后重试"语义对齐
              if (editingUserId && (error?.status === 409 || error?.status === 404)) {
                privilegeDirty = true;
              }
              showToast(error.message || '操作失败', 'error');
            }
          } finally {
            if (memberSubmitBtn) memberSubmitBtn.disabled = false;
            memberSubmitInFlight = false;
          }
        });
      }

      app.querySelectorAll('[data-action="remove-member"]').forEach((button) => {
        button.addEventListener('click', async (event) => {
          event.preventDefault();
          // [连点防护] in-flight 期间忽略重复点击，防双 DELETE
          if (button.dataset.inFlight === '1') return;
          if (!confirm(`确认移除该成员（${button.dataset.username || ''}）？`)) return;
          button.dataset.inFlight = '1';
          button.classList.add('is-pointer-events-none', 'is-opacity-05');
          try {
            await api(`/api/groups/${groupId}/users/${button.dataset.userId}`, {
              method: 'DELETE',
              query: {}
            });
            showToast('成员已移除');
            clearGroupCache(groupId);
            rerenderApp();
          } catch (error) {
            button.dataset.inFlight = '';
            button.classList.remove('is-pointer-events-none', 'is-opacity-05');
            showToast(error.message || '移除失败', 'error');
          }
        });
      });

      app.querySelectorAll('[data-action="withdraw-invite"]').forEach((button) => {
        button.addEventListener('click', async (event) => {
          event.preventDefault();
          // [连点防护] 与 remove-member 同款：in-flight 期间忽略重复点击，防双 DELETE
          if (button.dataset.inFlight === '1') return;
          const userId = String(button.dataset.userId || '');
          const messageId = String(button.dataset.messageId || '');
          button.dataset.inFlight = '1';
          button.classList.add('is-pointer-events-none', 'is-opacity-05');
          try {
            if (!messageId) {
              // [假成功修复] 无消息标识的邀请无法定位撤销目标——如实报错而非假装成功；
              // 复位防护允许重试（无 catch 兜底此路径）
              button.dataset.inFlight = '';
              button.classList.remove('is-pointer-events-none', 'is-opacity-05');
              showToast('该邀请缺少消息标识，无法撤销', 'error');
              return;
            }
            await api(`/api/messages/${messageId}`, {
              method: 'DELETE',
              query: { userId }
            });
            showToast('邀请已撤销');
            rerenderApp();
          } catch (error) {
            // [防护复位] 失败时恢复按钮允许重试（成功路径随 rerenderApp 重建按钮）
            button.dataset.inFlight = '';
            button.classList.remove('is-pointer-events-none', 'is-opacity-05');
            showToast(error.message || '撤销失败', 'error');
          }
        });
      });
    }
  };
}

  return {
    renderGroupAdminMembers
  };
}
