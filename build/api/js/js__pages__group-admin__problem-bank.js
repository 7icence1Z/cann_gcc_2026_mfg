import { buildProblemRows, buildProblemFormHtml, bindProblemForm } from '../theory-problem-form.js';
import { QUESTION_TYPE_LABELS, showConfirm } from '../theory-constants.js';

export function createGroupAdminProblemBankPages(deps) {
  const {
    app, navTo, rerenderApp, escapeHtml, fmtDate,
    shellGroupAdmin, api, showToast, ensureGroupAdminPage,
    groupAdminPath, hashPath, renderPager,
  } = deps;

  async function renderGroupAdminProblemBank(ctx) {
    const groupId = ctx.params.groupId;
    const guard = await ensureGroupAdminPage(groupId, 'problem-bank', { requireAdmin: true });
    if (guard.blocked) return guard.response;
    const group = guard.group;

    const tab = String(ctx.query.tab || '').trim();

    if (tab === 'import') return await renderImportTab(groupId, group, ctx);
    return await renderProblemBankTab(groupId, group, ctx);
  }

  async function renderProblemBankTab(groupId, group, ctx) {
    const page = Math.max(1, Number(ctx.query.page) || 1);
    const size = Math.max(1, Math.min(Number(ctx.query.size || 20) || 20, 100));
    const selectedCat = String(ctx.query.cat || '');

    const catResp = await api('/api/problem-bank-categories', { query: { scope: 'group', group_id: groupId } }).catch(() => ({ data: [] }));
    const categories = catResp?.data || [];
    const selectedCatData = selectedCat ? categories.find(c => String(c._id) === selectedCat) : null;
    const isSelectedLevel1 = selectedCatData?.level === 1;
    const isSelectedLevel2 = selectedCatData?.level === 2;

    const probResp = await api('/api/bank-problems', {
      query: {
        scope: 'group', group_id: groupId,
        parent_category_id: isSelectedLevel1 ? selectedCat : undefined,
        category_id: isSelectedLevel2 ? selectedCat : undefined,
        q: ctx.query.q || undefined,
        page, size,
      },
    }).catch(() => ({ data: { list: [], total: 0, page, size } }));

    const result = probResp?.data || { list: [], total: 0, page, size };

    const level1 = categories.filter(c => c.level === 1).sort((a, b) => a.name.localeCompare(b.name));
    const level2Cats = categories.filter(c => c.level === 2);
    const level2Map = {};
    level2Cats.forEach(c => {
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
      groupAdminPath(groupId, 'problem-bank'),
      { cat: selectedCat || undefined, q: ctx.query.q || undefined },
    );

    const catLevel1Options = level1.map(c => `<option value="${escapeHtml(String(c._id))}">${escapeHtml(c.name)}</option>`).join('');
    const typeOptions = ['single_choice', 'multiple_choice', 'true_false', 'fill_blank']
      .map(t => `<option value="${t}">${QUESTION_TYPE_LABELS[t] || t}</option>`).join('');

    const contentHtml = `<section class="admin-main-drawer drawer-shell">
      <div class="left">
        <h3 class="section-title">本组题库管理</h3>
        <div class="toolbar">
          <div class="is-flex-center-gap10">
            <a class="pb-tab-btn active" href="${hashPath(groupAdminPath(groupId, 'problem-bank'))}">本组题库</a>
            <a class="btn small" href="${hashPath(groupAdminPath(groupId, 'problem-bank'))}?tab=import">从公开题库导入</a>
          </div>
        </div>
        <div class="pb-split-layout">
          <div class="pb-cat-tree">
            ${catTreeHtml}
          </div>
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
              <div class="form-group">
                <label class="form-label" for="pb-cat-name">分类名称 <span class="is-required">*</span></label>
                <input class="field" id="pb-cat-name" name="name" required maxlength="100" />
              </div>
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
      html: shellGroupAdmin(contentHtml, 'problem-bank', groupId, group.title || group.name, { group }),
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
            navTo(catId ? `${hashPath(groupAdminPath(groupId, 'problem-bank'))}?cat=${catId}` : hashPath(groupAdminPath(groupId, 'problem-bank')));
          });
        });
        app.querySelector('.pb-cat-root-caret')?.addEventListener('click', (e) => {
          e.stopPropagation();
          const tree = app.querySelector('.pb-cat-tree');
          if (!tree) return;
          tree.classList.toggle('collapsed');
          e.target.setAttribute('aria-expanded', tree.classList.contains('collapsed') ? 'false' : 'true');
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
          const base = hashPath(groupAdminPath(groupId, 'problem-bank'));
          navTo(params.toString() ? `${base}?${params.toString()}` : base);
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
            const base = hashPath(groupAdminPath(groupId, 'problem-bank'));
            navTo(parentId ? `${base}?cat=${parentId}` : base);
          } catch (err) {
            showToast(err.message || '删除失败', 'error', 10000);
          }
        });

        catForm.addEventListener('submit', async (e) => {
          e.preventDefault();
          submitBtn.disabled = true;
          const data = {
            scope: 'group', group_id: groupId,
            name: catForm.name.value.trim(),
            level: Number(catForm.level.value),
          };
          if (catForm.parent_id.value) data.parent_id = catForm.parent_id.value;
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
          scope: 'group', groupId, categories,
          idPrefix: 'pb-problem-',
          basePath: groupAdminPath(groupId, 'problem-bank'),
          selectedCat: selectedCat || null,
        });
      }
    };
  }


  async function renderImportTab(groupId, group, ctx) {
    const page = Math.max(1, Number(ctx.query.page) || 1);
    const size = 20;

    const [globalCatResp, groupCatResp, globalProbResp] = await Promise.all([
      api('/api/problem-bank-categories', { query: { scope: 'global' } }).catch(() => ({ data: [] })),
      api('/api/problem-bank-categories', { query: { scope: 'group', group_id: groupId } }).catch(() => ({ data: [] })),
      api('/api/bank-problems', {
        query: {
          scope: 'global',
          parent_category_id: ctx.query.global_cat_l2 ? undefined : (ctx.query.global_cat_l1 || undefined),
          category_id: ctx.query.global_cat_l2 || undefined,
          question_type: ctx.query.question_type || undefined,
          q: ctx.query.q || undefined,
          page, size,
        },
      }).catch(() => ({ data: { list: [], total: 0, page, size } })),
    ]);

    const globalCats = globalCatResp?.data || [];
    const globalLevel1 = globalCats.filter(c => c.level === 1).sort((a, b) => a.name.localeCompare(b.name));
    const globalLevel2 = globalCats.filter(c => c.level === 2);
    const groupCats = groupCatResp?.data || [];
    const groupLevel1 = groupCats.filter(c => c.level === 1).sort((a, b) => a.name.localeCompare(b.name));
    const groupLevel2 = groupCats.filter(c => c.level === 2);
    const result = globalProbResp?.data || { list: [], total: 0, page, size };

    const typeOptions = ['single_choice', 'multiple_choice', 'true_false', 'fill_blank']
      .map(t => `<option value="${t}" ${ctx.query.question_type === t ? 'selected' : ''}>${QUESTION_TYPE_LABELS[t] || t}</option>`).join('');

    const globalCatNameMap = {};
    globalCats.forEach(c => { globalCatNameMap[String(c._id)] = c.name; });

    const rows = (result.list || []).map(p => `<tr>
      <td class="is-w-36"><input type="checkbox" class="import-item" data-id="${escapeHtml(String(p._id))}" /></td>
      <td>${escapeHtml(String(p.ID ?? p._id ?? '-'))}</td>
      <td>${escapeHtml(p.title)}</td>
      <td>${escapeHtml(QUESTION_TYPE_LABELS[p.question_type] || p.question_type || '-')}</td>
      <td>${'★'.repeat(p.difficulty || 1)}</td>
      <td>${escapeHtml(globalCatNameMap[String(p.category_id)] || '-')}</td>
    </tr>`).join('');

    const totalCount = result.total || 0;
    const pageSize = result.size || size;
    const currentPage = result.page || page;
    const pager = renderPager(
      { total: totalCount, pages: Math.ceil(totalCount / pageSize) || 1, current: currentPage, size: pageSize },
      groupAdminPath(groupId, 'problem-bank'),
      { tab: 'import', global_cat_l1: ctx.query.global_cat_l1 || undefined, global_cat_l2: ctx.query.global_cat_l2 || undefined, question_type: ctx.query.question_type || undefined, q: ctx.query.q || undefined },
    );

    const contentHtml = `<section class="admin-main-drawer drawer-shell">
      <div class="left">
        <h3 class="section-title">从公开题库导入到本组</h3>
        <div class="toolbar">
          <div class="is-flex-center-gap10">
            <a class="btn small" href="${hashPath(groupAdminPath(groupId, 'problem-bank'))}">本组题库</a>
            <a class="pb-tab-btn active" href="${hashPath(groupAdminPath(groupId, 'problem-bank'))}?tab=import">从公开题库导入</a>
          </div>
        </div>
        <form id="import-filter" class="toolbar is-mb-10">
          <select class="select" name="global_cat_l1" aria-label="全局一级分类">
            <option value="">全局全部分类</option>${globalLevel1.map(c => `<option value="${escapeHtml(String(c._id))}" ${ctx.query.global_cat_l1 === String(c._id) ? 'selected' : ''}>${escapeHtml(c.name)}</option>`).join('')}
          </select>
          <select class="select" name="global_cat_l2" aria-label="全局二级分类">
            <option value="">全部</option>${ctx.query.global_cat_l1 ? globalLevel2.filter(c => String(c.parent_id) === ctx.query.global_cat_l1).map(c => `<option value="${escapeHtml(String(c._id))}" ${ctx.query.global_cat_l2 === String(c._id) ? 'selected' : ''}>${escapeHtml(c.name)}</option>`).join('') : ''}
          </select>
          <select class="select" name="question_type" aria-label="题型筛选"><option value="">全部题型</option>${typeOptions}</select>
          <input class="field" name="q" value="${escapeHtml(ctx.query.q || '')}" placeholder="搜索标题" aria-label="搜索题目" />
          <button class="btn small" type="submit">筛选</button>
        </form>
        <div class="form-group">
          <span class="form-label">放入本组分类</span>
          <div class="is-flex-gap8">
            <select class="select is-flex-1" id="import-target-l1" aria-label="放入本组一级分类">
              <option value="">请选择一级</option>${groupLevel1.map(c => `<option value="${escapeHtml(String(c._id))}">${escapeHtml(c.name)}</option>`).join('')}
            </select>
            <select class="select is-flex-1" id="import-target-l2" aria-label="放入本组二级分类">
              <option value="">请先选择一级</option>
            </select>
          </div>
        </div>
        <div class="table-wrap">
          <table class="table">
            <thead><tr><th class="is-w-36"><input type="checkbox" id="import-select-all" aria-label="全选" /></th><th>ID</th><th>标题</th><th>题型</th><th>难度</th><th>分类</th></tr></thead>
            <tbody>${rows || '<tr><td colspan="6" class="empty">暂无题目</td></tr>'}</tbody>
          </table>
        </div>
        ${pager}
        <div class="is-mt-12">
          <button class="btn primary" id="import-confirm" disabled>导入到本组</button>
        </div>
      </div>
    </section>`;

    return {
      html: shellGroupAdmin(contentHtml, 'problem-bank', groupId, group.title || group.name, { group }),
      bind() {
        const filterForm = app.querySelector('#import-filter');
        if (filterForm) {
          const filterL1 = filterForm.querySelector('select[name="global_cat_l1"]');
          const filterL2 = filterForm.querySelector('select[name="global_cat_l2"]');
          if (filterL1 && filterL2) {
            filterL1.addEventListener('change', () => {
              const subs = globalLevel2.filter(c => String(c.parent_id) === filterL1.value);
              filterL2.innerHTML = '<option value="">全部</option>' + subs.map(s => `<option value="${escapeHtml(String(s._id))}">${escapeHtml(s.name)}</option>`).join('');
            });
          }
          filterForm.addEventListener('submit', (e) => {
            e.preventDefault();
            const fd = new FormData(filterForm);
            const params = new URLSearchParams({ tab: 'import' });
            for (const [k, v] of fd.entries()) { if (v) params.set(k, v); }
            navTo(`${hashPath(groupAdminPath(groupId, 'problem-bank'))}?${params.toString()}`);
          });
        }
        const l1Sel = app.querySelector('#import-target-l1');
        const l2Sel = app.querySelector('#import-target-l2');
        const confirmBtn = app.querySelector('#import-confirm');
        const selectAll = app.querySelector('#import-select-all');
        const itemCheckboxes = app.querySelectorAll('.import-item');
        const updateConfirm = () => {
          const hasChecked = Array.from(itemCheckboxes).some(cb => cb.checked);
          confirmBtn.disabled = !l2Sel.value || !hasChecked;
        };
        if (l1Sel) {
          l1Sel.addEventListener('change', () => {
            const subs = groupLevel2.filter(c => String(c.parent_id) === l1Sel.value);
            l2Sel.innerHTML = '<option value="">请选择</option>' + subs.map(s => `<option value="${escapeHtml(String(s._id))}">${escapeHtml(s.name)}</option>`).join('');
            updateConfirm();
          });
        }
        if (l2Sel) l2Sel.addEventListener('change', updateConfirm);
        if (selectAll) {
          selectAll.addEventListener('change', () => {
            itemCheckboxes.forEach(cb => { cb.checked = selectAll.checked; });
            updateConfirm();
          });
        }
        itemCheckboxes.forEach(cb => cb.addEventListener('change', updateConfirm));
        if (confirmBtn) {
          confirmBtn.addEventListener('click', async () => {
            const selectedIds = Array.from(itemCheckboxes).filter(cb => cb.checked).map(cb => cb.dataset.id);
            if (!l2Sel.value || !selectedIds.length) return;
            confirmBtn.disabled = true;
            try {
              await api('/api/bank-problems/sync-to-group', {
                method: 'POST', data: { source_ids: selectedIds, target_group_id: groupId, target_category_id: l2Sel.value },
              });
              showToast(`已导入 ${selectedIds.length} 道题目到本组`);
              rerenderApp();
            } catch (err) {
              showToast(err.message || '导入失败', 'error', 10000);
              confirmBtn.disabled = false;
            }
          });
        }
      }
    };
  }

  return { renderGroupAdminProblemBank };
}
