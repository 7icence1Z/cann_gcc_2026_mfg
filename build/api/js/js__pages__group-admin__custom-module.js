export function createGroupAdminCustomModulePages(deps) {
  const {
    app,
    shellGroupAdmin,
    renderProblemDescriptionMarkdown,
    bindMathTypeset,
    api,
    showToast,
    escapeHtml,
    ensureGroupAdminPage,
    fmtDate,
    navTo,
    groupAdminPath,
    hashPath
  } = deps;

  // 100KB, keep in sync with backend controllers/Group.ts
  const MAX_CONTENT_BYTES = 102400;

  async function renderGroupAdminCustomModule(ctx) {
    const groupId = ctx.params.groupId;
    const guard = await ensureGroupAdminPage(groupId, 'custom-module');
    if (guard.blocked) return guard.response;
    const group = guard.group;

    let data = null;
    let loadError = false;
    try {
      data = await api(`/api/groups/${groupId}/custom-module`);
    } catch (_e) {
      loadError = true;
    }

    const enabled = data?.enabled === true;
    let serverContent = data?.content || '';
    const contentUpdatedAt = data?.content_updated_at ?? null;

    const draftKey = `custom-module-draft-${groupId}`;
    const draftContent = (() => {
      try { return sessionStorage.getItem(draftKey); } catch (_e) { return null; }
    })();
    const hasDraft = draftContent !== null && draftContent !== serverContent;
    const content = hasDraft ? draftContent : serverContent;

    const noticeHtml = !enabled && !loadError
      ? `<p class="section-sub is-mt-8 custom-module-notice">模块当前未开启，保存内容后需在<a href="${hashPath(groupAdminPath(groupId, 'settings'))}" class="is-link-inherit-underline">设置页</a>开启才会显示</p>`
      : '';

    const draftNoticeHtml = hasDraft
      ? `<p id="custom-module-draft-notice" class="section-sub is-mt-8 custom-module-notice">已恢复未保存的编辑内容</p>`
      : '';

    const editorDisabled = loadError ? 'disabled' : '';
    const saveDisabled = loadError ? 'disabled' : '';
    const loadErrorHtml = loadError
      ? `<p class="section-sub custom-module-error">加载失败，请刷新页面重试。编辑和保存已禁用以保护原有内容。</p>`
      : '';

    const updatedHtml = contentUpdatedAt
      ? `<p id="custom-module-updated-at" class="section-sub is-mt-8 custom-module-updated-at">内容上次更新于 ${escapeHtml(fmtDate(contentUpdatedAt))}</p>`
      : '';

    const html = shellGroupAdmin(
      `<section class="card section">
        <h3 class="section-title is-section-title-24-14">模块内容编辑</h3>
        ${loadErrorHtml}
        ${noticeHtml}
        ${draftNoticeHtml}
        <div class="custom-module-editor-grid" role="group" aria-label="Markdown 编辑器与预览">
          <textarea id="custom-module-editor-textarea" ${editorDisabled} aria-label="模块内容编辑器" placeholder="请输入 Markdown 内容…">${escapeHtml(content)}</textarea>
          <div class="custom-module-preview" aria-label="预览" aria-live="off">
            <div class="open-problem-markdown">
              ${renderProblemDescriptionMarkdown(content, '请输入 Markdown 内容，预览将在此显示')}
            </div>
          </div>
        </div>
        <div class="form-actions is-mt-12">
          <button class="btn" type="button" data-action="cancel-custom-module-content" ${saveDisabled}>返回设置</button>
          <button class="btn primary" type="button" data-action="save-custom-module-content" ${saveDisabled}>保存内容</button>
          <span id="custom-module-size-label" class="section-sub is-ml-auto-self-center"></span>
        </div>
        ${updatedHtml}
      </section>`,
      'custom-module',
      groupId,
      group.title || group.name,
      { group }
    );

    return {
      html,
      bind() {
        const textarea = app.querySelector('#custom-module-editor-textarea');
        const preview = app.querySelector('.custom-module-preview .open-problem-markdown');
        const saveBtn = app.querySelector('[data-action="save-custom-module-content"]');
        const cancelBtn = app.querySelector('[data-action="cancel-custom-module-content"]');
        const sizeLabel = app.querySelector('#custom-module-size-label');
        if (!textarea || !saveBtn) return;

        let dirty = hasDraft;
        let debounceTimer = null;

        const updateSizeLabel = () => {
          if (!sizeLabel) return;
          const bytes = new Blob([textarea.value]).size;
          const kb = (bytes / 1024).toFixed(1);
          const maxKb = (MAX_CONTENT_BYTES / 1024).toFixed(1);
          sizeLabel.textContent = `${kb} / ${maxKb} KB${bytes > MAX_CONTENT_BYTES ? ' (超出限制)' : ''}`;
          sizeLabel.classList.toggle('custom-module-error', bytes > MAX_CONTENT_BYTES);
        };

        const updatePreview = () => {
          if (preview) {
            preview.innerHTML = renderProblemDescriptionMarkdown(textarea.value, '请输入 Markdown 内容，预览将在此显示');
            bindMathTypeset(preview.parentElement);
          }
        };

        updateSizeLabel();
        if (hasDraft) updatePreview();
        else if (preview) bindMathTypeset(preview.parentElement);

        textarea.addEventListener('input', (event) => {
          dirty = true;
          updateSizeLabel();
          if (event.isComposing) return;
          if (debounceTimer) clearTimeout(debounceTimer);
          debounceTimer = setTimeout(updatePreview, 300);
        });

        const beforeUnloadHandler = (e) => {
          if (dirty) {
            try { sessionStorage.setItem(draftKey, textarea.value); } catch (_e) {}
            e.preventDefault(); e.returnValue = '';
          }
        };
        window.addEventListener('beforeunload', beforeUnloadHandler);

        if (cancelBtn) {
          cancelBtn.addEventListener('click', () => {
            dirty = false;
            try { sessionStorage.removeItem(draftKey); } catch (_e) {}
            navTo(groupAdminPath(groupId, 'settings'));
          });
        }

        saveBtn.addEventListener('click', async () => {
          const contentValue = textarea.value;
          if (new Blob([contentValue]).size > MAX_CONTENT_BYTES) {
            showToast('内容过长，请控制在 100KB 以内', 'error');
            return;
          }
          saveBtn.disabled = true;
          if (cancelBtn) cancelBtn.disabled = true;
          textarea.disabled = true;
          const originalText = saveBtn.textContent;
          saveBtn.textContent = '保存中…';
          try {
            const result = await api(`/api/groups/${groupId}/custom-module/content`, {
              method: 'PUT',
              data: { content: contentValue }
            });
            serverContent = contentValue;
            dirty = false;
            try { sessionStorage.removeItem(draftKey); } catch (_e) {}
            showToast('内容已保存');
            const draftNoticeEl = app.querySelector('#custom-module-draft-notice');
            if (draftNoticeEl) draftNoticeEl.remove();
            if (result?.content_updated_at) {
              const section = textarea.closest('.card.section');
              let updatedP = section?.querySelector('#custom-module-updated-at');
              if (!updatedP && section) {
                updatedP = document.createElement('p');
                updatedP.id = 'custom-module-updated-at';
                updatedP.className = 'section-sub is-mt-8 custom-module-updated-at';
                section.appendChild(updatedP);
              }
              if (updatedP) {
                updatedP.textContent = `内容上次更新于 ${fmtDate(result.content_updated_at)}`;
              }
            }
          } catch (error) {
            const errorMap = {
              'content too large': '内容过长，请控制在 100KB 以内',
              'invalid content': '内容无效'
            };
            showToast(errorMap[error.message] || error.message || '保存失败', 'error');
          } finally {
            saveBtn.disabled = false;
            if (cancelBtn) cancelBtn.disabled = false;
            textarea.disabled = false;
            saveBtn.textContent = originalText;
          }
        });

        return () => {
          if (debounceTimer) clearTimeout(debounceTimer);
          window.removeEventListener('beforeunload', beforeUnloadHandler);
          if (dirty) {
            try { sessionStorage.setItem(draftKey, textarea.value); } catch (_e) {}
          }
        };
      }
    };
  }

  return {
    renderGroupAdminCustomModule
  };
}
