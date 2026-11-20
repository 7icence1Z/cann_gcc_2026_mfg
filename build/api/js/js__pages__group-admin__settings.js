import { showConfirm } from '../theory-constants.js';

export function createGroupAdminSettingsPages(deps) {
  const {
    app,
    state,
    rerenderApp,
    clearGroupCache,
    escapeHtml,
    profileAvatar,
    shellGroupAdmin,
    listGroupContests,
    api,
    showToast,
    ensureGroupAdminPage,
    groupAdminPath,
    hashPath
  } = deps;

  async function renderGroupAdminSettings(ctx) {
    const groupId = ctx.params.groupId;
    const guard = await ensureGroupAdminPage(groupId, 'settings');
    if (guard.blocked) return guard.response;
    const group = guard.group;
    // 标签列表加载失败时不可静默清空已有分类：记录失败态并在提交时跳过 tag_id
    let tagsLoaded = true;
    const tags = await api('/api/group-tags').catch(() => { tagsLoaded = false; return []; });

    const contests = await listGroupContests(groupId);
    // 题目数统一采用后端权威口径（按 version_root 去重），避免逐个赛事求和/N+1
    const groupCounts = await api(`/api/groups/${groupId}/counts`).catch(() => null);
    const problemTotal = groupCounts
      ? Number(groupCounts.problem_count || 0)
      : contests.reduce((sum, contest) => sum + Number(contest?.problemCount || contest?.problems?.length || 0), 0);

    const submissionResp = await api('/api/submissions/global/list', {
      query: {
        groupId,
        withCount: 1,
        skip: 0,
        limit: 1
      }
    }).catch(() => ({ list: [], total: 0 }));
    const submissionTotal = Array.isArray(submissionResp)
      ? submissionResp.length
      : Number(submissionResp.total || submissionResp.list?.length || 0);

    const tagList = Array.isArray(tags) ? tags : [];
    const currentTagId = String(group.tag_id || '');
    const currentTagObj = tagList.find((t) => String(t._id) === currentTagId) || null;
    const currentChildren = Array.isArray(currentTagObj?.children) ? currentTagObj.children : [];
    const hasChildren = currentChildren.length > 0;
    const currentSubTagId = String(group.sub_tag_id || '');
    const currentTagPresent = tagList.some((t) => String(t._id) === currentTagId);

    const html = shellGroupAdmin(
      `<section class="card section is-group-header">
        <img src="${escapeHtml(profileAvatar({ ID: group.ID || group._id }))}" alt="group" class="is-avatar-86" />
        <div>
          <h3 class="section-title is-group-title-36">${escapeHtml(group.title || group.name)}</h3>
          <p class="section-sub is-mb-10">${escapeHtml(group.desc || '暂无小组描述')}</p>
          <div class="metrics">
            <span class="metric-item">🟢 正常运营</span>
            <span class="metric-item">👥 ${group.users?.length || 0} 人</span>
            <span class="metric-item">🏁 ${contests.length} 场</span>
            <span class="metric-item">📘 ${problemTotal} 题</span>
            <span class="metric-item">📄 ${submissionTotal} 次提交</span>
          </div>
        </div>
      </section>
      <section class="card section">
        <h3 class="section-title is-section-title-24-14">小组基本信息</h3>
        <form id="group-admin-settings-form" class="is-max-width-560">
          <div class="form-group">
            <label class="form-label">小组头像</label>
            <div class="is-flex-center-gap12">
              <img src="${escapeHtml(profileAvatar({ ID: group.ID || group._id }))}" alt="group avatar" class="is-avatar-84" />
              <button class="btn small" type="button" data-action="change-group-avatar">更换</button>
            </div>
          </div>
          <div class="form-group"><label class="form-label">*小组名称</label><input class="field" name="title" value="${escapeHtml(
            group.title || ''
          )}" placeholder="请输入小组名称" required /></div>
          <div class="form-group"><label class="form-label">小组描述</label><textarea class="textarea" name="desc" placeholder="请输入小组描述">${escapeHtml(
            group.desc || ''
          )}</textarea></div>
          <div class="form-group is-mt-16">
            <h4 class="is-h4-24">成员加入设置</h4>
            <label class="is-inline-flex-center-gap6-mr14"><input type="radio" name="allow_join" value="1" ${
              group.allow_join ? 'checked' : ''
            } />允许加入</label>
            <label class="is-inline-flex-center-gap6"><input type="radio" name="allow_join" value="0" ${
              group.allow_join ? '' : 'checked'
            } />关闭加入</label>
            <p class="section-sub is-mt-8">允许用户自主加入小组成为成员</p>
          </div>
          <div class="form-group is-mt-16">
            <h4 class="is-h4-24">分类标签</h4>
            ${tagsLoaded
              ? `<select class="select" name="tag_id" aria-label="分类标签">
              <option value="" ${(!currentTagId || !currentTagPresent) ? 'selected' : ''}>未分类</option>
              ${tagList
                .map((t) => `<option value="${escapeHtml(String(t._id))}" ${currentTagId === String(t._id) ? 'selected' : ''}>${escapeHtml(t.name)}</option>`)
                .join('')}
              </select>
              ${currentTagId && !currentTagPresent ? '<p class="section-sub is-mt-8">原分类标签已失效，保存后将归为“未分类”。</p>' : ''}`
              : `<input class="field" value="当前分类加载失败，已保留原分类（保存不会改动）" disabled aria-label="当前分类（加载失败）" />
              <p class="section-sub is-mt-8">标签列表加载失败，已保留当前分类；请稍后重试。</p>`}
          </div>
          <div class="form-group is-mt-16${hasChildren ? '' : ' is-hidden'}" data-role="sub-tag-wrap">
            <h4 class="is-h4-24">二级标签</h4>
            <select class="select" name="sub_tag_id" aria-label="二级标签">
              <option value="" ${currentSubTagId ? '' : 'selected'}>未分类</option>
              ${(Array.isArray(currentChildren) ? currentChildren : [])
                .map((c) => `<option value="${escapeHtml(String(c._id))}" ${currentSubTagId === String(c._id) ? 'selected' : ''}>${escapeHtml(c.name)}</option>`)
                .join('')}
            </select>
          </div>
          ${!group.is_public ? `<div class="form-group is-mt-16">
            <h4 class="is-h4-24">小组可见性</h4>
            <label class="is-inline-flex-center-gap6-mr14"><input type="radio" name="hidden" value="0" ${
              group.hidden ? '' : 'checked'
            } />公开可见</label>
            <label class="is-inline-flex-center-gap6"><input type="radio" name="hidden" value="1" ${
              group.hidden ? 'checked' : ''
            } />仅成员可见</label>
            <p class="section-sub is-mt-8">仅成员可见时，非成员无法在小组列表中看到该小组，需管理员邀请加入</p>
          </div>` : ''}
          ${guard.isAdmin ? `<div class="form-group is-mt-16">
            <h4 class="is-h4-24">自定义模块</h4>
            <label class="is-inline-flex-center-gap6-mr14"><input type="radio" name="custom_module_enabled" value="1" ${
              group.custom_module_enabled ? 'checked' : ''
            } />开启</label>
            <label class="is-inline-flex-center-gap6"><input type="radio" name="custom_module_enabled" value="0" ${
              group.custom_module_enabled ? '' : 'checked'
            } />关闭</label>
            <p class="section-sub is-mt-8">开启后小组首页将显示自定义模块</p>
          </div>
          <div class="form-group">
            <label class="form-label">模块名称（不超过 2 个字符）</label>
            <div class="is-flex-center-gap8">
              <input class="field" name="custom_module_name" value="${escapeHtml(group.custom_module_name || '')}" placeholder="如：公告、说明" />
              ${guard.isManager ? `<a class="btn small" href="${hashPath(groupAdminPath(groupId, 'custom-module'))}">编辑内容</a>` : ''}
            </div>
          </div>` : ''}
          <div class="form-actions is-form-actions-divider">
            <button class="btn" type="button" data-action="reset-group-settings">取消</button>
            <button class="btn primary" type="submit">保存</button>
            <button class="btn" type="button" data-action="delete-group">申请关闭小组</button>
          </div>
        </form>
      </section>
      ${(!guard.isAdmin && guard.isManager) ? `<section class="card section">
        <h3 class="section-title is-section-title-24-14">模块内容</h3>
        <a class="btn" href="${hashPath(groupAdminPath(groupId, 'custom-module'))}">编辑模块内容</a>
      </section>` : ''}`,
      'settings',
      groupId,
      group.title || group.name,
      { group }
    );

    return {
      html,
      bind() {
        const form = app.querySelector('#group-admin-settings-form');
        if (form) {
          const submitBtn = form.querySelector('button[type="submit"]');
          const tagSelect = form.querySelector('[name="tag_id"]');
          const subWrap = form.querySelector('[data-role="sub-tag-wrap"]');
          const subSelect = form.querySelector('[name="sub_tag_id"]');
          const refreshSub = () => {
            if (!subWrap || !subSelect) return;
            const tag = tagList.find((t) => String(t._id) === String(tagSelect?.value || ''));
            const children = Array.isArray(tag?.children) ? tag.children : [];
            const prev = String(subSelect.value || currentSubTagId || '');
            subSelect.innerHTML = `<option value="">未分类</option>`
              + children.map((c) => `<option value="${escapeHtml(String(c._id))}">${escapeHtml(c.name)}</option>`).join('');
            subSelect.value = (prev && children.some((c) => String(c._id) === prev)) ? prev : '';
            subWrap.classList.toggle('is-hidden', children.length === 0);
          };
          tagSelect?.addEventListener('change', refreshSub);
          refreshSub();
          form.addEventListener('submit', async (event) => {
            event.preventDefault();
            let cmEnabled, cmName;
            if (guard.isAdmin) {
              cmEnabled = form.querySelector('input[name="custom_module_enabled"]:checked')?.value === '1';
              cmName = form.custom_module_name?.value.trim() || '';
              if (cmEnabled && !cmName) {
                showToast('开启自定义模块时需填写模块名称', 'error');
                return;
              }
            }
            const tagPayload = {};
            if (form.tag_id && tagsLoaded) {
              // 标签列表加载失败时不下发 tag_id，避免静默清空已有分类
              tagPayload.tag_id = form.tag_id.value || null;
              const showSub = Boolean(subWrap && !subWrap.classList.contains('is-hidden'));
              const subVal = String(form.sub_tag_id?.value || '');
              tagPayload.sub_tag_id = showSub && subVal ? subVal : null;
            }
            const data = {
              title: form.title.value.trim(),
              desc: form.desc.value.trim(),
              allow_join: form.allow_join.value === '1',
              ...tagPayload
            };
            const hiddenChecked = form.querySelector('input[name="hidden"]:checked');
            if (!group.is_public && hiddenChecked) {
              const willHidden = hiddenChecked.value === '1';
              if (willHidden && !group.hidden && !(await showConfirm('开启后，小组及所有赛事、题目、提交、排行榜仅成员和管理员可见。确认开启？'))) {
                return;
              }
              data.hidden = willHidden;
            }
            submitBtn.disabled = true;
            const originalText = submitBtn.textContent;
            submitBtn.textContent = '保存中…';
            try {
              try {
                await api(`/api/groups/${groupId}`, { method: 'PUT', data });
              } catch (error) {
                showToast(error.message || '保存失败', 'error');
                return;
              }
              if (guard.isAdmin) {
                try {
                  await api(`/api/groups/${groupId}/custom-module/settings`, {
                    method: 'PUT',
                    data: { enabled: cmEnabled, name: cmName }
                  });
                } catch (error) {
                  const cmErrorMap = {
                    'name too long': '模块名称不超过 2 个字符',
                    'module name required when enabled': '开启自定义模块时需填写模块名称',
                    'invalid enabled': '启用状态无效',
                    'invalid name': '模块名称无效'
                  };
                  const friendlyMsg = cmErrorMap[error.message] || error.message || '未知错误';
                  showToast(`小组基本信息已保存，但自定义模块设置保存失败：${friendlyMsg}`, 'error');
                  clearGroupCache(group);
                  rerenderApp();
                  return;
                }
              }
              showToast('小组设置已保存');
              clearGroupCache(group);
              rerenderApp();
            } finally {
              submitBtn.disabled = false;
              submitBtn.textContent = originalText;
            }
          });

          const resetBtn = form.querySelector('[data-action="reset-group-settings"]');
          if (resetBtn) {
            resetBtn.addEventListener('click', () => {
              form.title.value = group.title || '';
              form.desc.value = group.desc || '';
              form.allow_join.value = group.allow_join ? '1' : '0';
              form.querySelectorAll('[name="allow_join"]').forEach((node) => {
                node.checked = node.value === (group.allow_join ? '1' : '0');
              });
              if (form.tag_id) form.tag_id.value = group.tag_id ? String(group.tag_id) : '';
              refreshSub();
              if (form.sub_tag_id) form.sub_tag_id.value = currentSubTagId || '';
              if (!group.is_public) {
                form.querySelectorAll('[name="hidden"]').forEach((node) => {
                  node.checked = node.value === (group.hidden ? '1' : '0');
                });
              }
              form.querySelectorAll('[name="custom_module_enabled"]').forEach((node) => {
                node.checked = node.value === (group.custom_module_enabled ? '1' : '0');
              });
              if (form.custom_module_name) {
                form.custom_module_name.value = group.custom_module_name || '';
              }
            });
          }
        }

        const avatarBtn = app.querySelector('[data-action="change-group-avatar"]');
        if (avatarBtn) {
          avatarBtn.addEventListener('click', () => {
            showToast('当前后端未提供小组头像上传接口', 'error');
          });
        }

        const deleteBtn = app.querySelector('[data-action="delete-group"]');
        if (deleteBtn) {
          deleteBtn.addEventListener('click', async () => {
            if (!(await showConfirm('确认申请关闭该小组？提交后会通知管理员审核，审核通过后才会真正关闭。'))) return;
            try {
              const result = await api(`/api/groups/${groupId}/close-request`, {
                method: 'POST',
                data: {}
              });
              if (result?.review_status === 'pending') {
                showToast('关闭申请已提交，且已通知管理员审核');
              } else {
                showToast('关闭申请已提交');
              }
            } catch (error) {
              showToast(error.message || '关闭失败', 'error');
            }
          });
        }
      }
    };
  }

  return {
    renderGroupAdminSettings
  };
}
