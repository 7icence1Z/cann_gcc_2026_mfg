/**
 * 赛事/题单"提交记录"页签共享模块（产品决策：仅管理角色可见）
 *
 * 从 open.js 提取（原内联约 260 行），供 open.js（开放赛事）与 group.js（小组赛事/题单）
 * 共用：列表 + 服务端搜索（id/题名/提交人/时间/状态 + 日期范围）+ 分页 +
 * 管理员封禁操作列/弹窗。
 *
 * 可见性口径（产品语义）：普通用户在题目页可查自己的提交（getUserProblemSubmissions），
 * 无需浏览他人提交列表——页签与后端 getGlobalSubmissions contestId 分支均仅管理角色
 * （组长/站点管理员/contest_admin）可见。封榜不遮蔽管理员（管理功能）。
 */
import { renderSubmissionBanAction, renderSubmissionBanModal, bindSubmissionBanModal } from './submission-ban.js';
import { rankIdentity, renderRankIdentityCell } from '../core/shared.js';
import { renderHiddenResultReview } from './problem/submission.js';

export function createContestSubmissionsTab(deps) {
  const {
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
    // [白屏修复] clearContestStatsCache 经 foundation 展开进各页 deps 传入——
    // 它是 createServiceTools 内部函数，不是 services/shared.js 模块级导出
    clearContestStatsCache
  } = deps;

  // 非法 URL 参数的提示去重：参数存留期间每次渲染都重新 toast 会重复播报，
  // 同一参数组合会话内只提示一次
  const dismissedParamToasts = new Set();
// [评审 A-P3-9] 容量上限：key 含用户可控自由文本，防长会话无界增长
const dismissedParamToastsCap = () => { if (dismissedParamToasts.size > 100) dismissedParamToasts.clear(); };

  /**
   * 渲染提交记录 tab。
   * options：ctx / contestId / contestGroupId / contest / canModerate（列可见，含已封禁只读标签）/
   *          canBan（封禁写操作：按钮/弹窗/绑定——组长/超管/contest_admin，助教只读不可封禁）/
   *   makeNav(extraQuery) → { path, query }（分页与搜索提交的导航目标，
   *   由调用方决定路径形态：公开赛事用 /status 路径或 ?tab=submissions，
   *   小组空间用 /:group/:contest/status 路径）
   * 返回 { body, bindHandlers }
   */
  async function render(options) {
      // [评审 U-P3-13] NaN 防护：?page=abc 使 Math.max(1, NaN)=NaN 透传后端（skip=NaN）
      // 且分页器双向箭头异常——非有限值回落默认
      const pageRaw = Number(options.ctx.query.page || 1);
      const page = Number.isFinite(pageRaw) ? Math.max(1, pageRaw) : 1;
      const sizeRaw = Number(options.ctx.query.size || 20);
      const size = Number.isFinite(sizeRaw) ? Math.max(1, sizeRaw) : 20;
      // 渲染产物与绑定函数（原 open.js 内联代码依赖外层函数的 let 声明，
      // 提取为模块后必须自带声明——P0-1 回归修复）
      let body = '';
      let bindHandlers = () => {};
      const attrOptions = [
        ['id', '提交ID'],
        ['problem', '题名'],
        ['user', '提交人'],
        ['time', '提交时间'],
        ['status', '提交状态']
      ];
      const attrRaw = String(options.ctx.query.attr || 'problem');
      const attr = attrOptions.some(([key]) => key === attrRaw) ? attrRaw : 'problem';
      const keyword = String(options.ctx.query.keyword || '').trim();
      const start = normalizeDateInputValue(String(options.ctx.query.start || '').trim());
      const end = normalizeDateInputValue(String(options.ctx.query.end || '').trim());
      const startTsRaw = start ? new Date(`${start}T00:00:00`).getTime() : NaN;
      const endTsRaw = end ? new Date(`${end}T23:59:59.999`).getTime() : NaN;
      const hasStart = Number.isFinite(startTsRaw);
      const hasEnd = Number.isFinite(endTsRaw);
      // 服务端分页/搜索：id/time/日期范围已由后端支持，不再走 500 条本地过滤回退
      const requestQuery = {
        withCount: 1,
        contestId: String(options.contestId || ''),
        skip: (page - 1) * size,
        limit: size
      };
      // time 搜索：将日期前缀转为范围（后端 q 不搜时间，直接传 q 会匹配题名/用户名）
      let timeKeywordIgnored = false;
      if (keyword) {
        if (attr === 'problem') requestQuery.problem = keyword;
        if (attr === 'user') requestQuery.user = keyword;
        // [评审 F-P3-1] 附带 strict=1：后端非 strict 的 status 为大小写敏感精确匹配，
        // 输入小写 "pass" 会 0 结果静默退化（旧前端为大小写不敏感子串）；strict 分支
        // 为大小写不敏感精确，与 admin.js 同口径
        if (attr === 'status') {
          requestQuery.status = keyword;
          requestQuery.strict = 1;
        }
        if (attr === 'id') requestQuery.id = keyword;
        if (attr === 'time') {
          if (hasStart || hasEnd) {
            // [评审 U-P3-11] 日期选择器与 time 关键字互斥：选择器优先（其值在下方
            // 无条件覆盖关键字派生值），关键字被忽略——显式提示且不渲染关键字 chip，
            // 避免"chip 双显、实际只有选择器生效"的误导
            timeKeywordIgnored = true;
          } else if (/^\d{4}-\d{2}-\d{2}$/.test(keyword)) {
            requestQuery.start = keyword;
            requestQuery.end = keyword;
          } else if (/^\d{4}-\d{2}$/.test(keyword)) {
            // 月末按真实天数计算：固定拼 -31 在 2 月/小月会得到非法日期，
            // 后端解析失败会静默丢弃上界，返回"该月起至今"的错误结果
            const [yearRaw, monthRaw] = keyword.split('-').map(Number);
            const lastDay = new Date(yearRaw, monthRaw, 0).getDate();
            requestQuery.start = `${keyword}-01`;
            requestQuery.end = `${keyword}-${String(lastDay).padStart(2, '0')}`;
          } else if (/^\d{4}$/.test(keyword)) {
            requestQuery.start = `${keyword}-01-01`;
            requestQuery.end = `${keyword}-12-31`;
          } else {
            // 非日期格式不加过滤：显式提示且不渲染筛选 chip，
            // 避免"chip 显示筛选中、实际返回全量"的误导（评审 P1-F）
            timeKeywordIgnored = true;
          }
        }
        if (timeKeywordIgnored && !dismissedParamToasts.has(`time:${keyword}`)) {
          dismissedParamToastsCap();
          dismissedParamToasts.add(`time:${keyword}`);
          if (hasStart || hasEnd) {
            showToast('已使用日期选择器的时间范围，提交时间关键字被忽略', 'warning');
          } else {
            const exampleYear = new Date().getFullYear();
            showToast(`提交时间搜索仅支持 ${exampleYear} / ${exampleYear}-03 / ${exampleYear}-03-15 格式，已忽略该关键字`, 'warning');
          }
        }
      }
      if (hasStart) requestQuery.start = start;
      if (hasEnd) requestQuery.end = end;
      // 日期选择器输入经 URL 透传时可能非法（如手输 2026-02-31）：解析失败会被
      // 静默忽略，用户误以为筛选生效——显式提示而非静默丢弃
      if ((start && !hasStart) || (end && !hasEnd)) {
        const toastKey = `date:${start}|${end}`;
        if (!dismissedParamToasts.has(toastKey)) {
          dismissedParamToastsCap();
          dismissedParamToasts.add(toastKey);
          showToast('日期格式无效，已忽略该时间筛选', 'warning');
        }
      }

      const listData = await api('/api/submissions/global/list', {
        query: requestQuery
      }).catch((err) => {
        if (err?.status === 401) { navTo('/auth/login', { returnUrl: location.hash.slice(1) || '/contests' }); }
        return { list: [], total: 0 };
      });

      const fetchedList = Array.isArray(listData) ? listData : listData.list || [];
      const fetchedTotal = Array.isArray(listData) ? fetchedList.length : Number(listData.total || fetchedList.length);

      const totalPages = Math.max(1, Math.ceil(Math.max(0, fetchedTotal) / size));
      // [评审 U-P3-16] 分页超界钳制：URL 手输 ?page=999 时请求按原页发出返回空表，
      // 而分页器显示钳到最后一页——"空表+高亮末页"矛盾。replace 重定向到末页重渲染
      // [评审 F-P3-13] total=0 也钳制到 page=1（原条件漏掉，URL 残留 page=999）
      if (page > totalPages) {
        // [评审 U-P2-1] 钳制重定向必须保留全部筛选参数（此前只带 page，
        // 搜索条件被静默清空）——与 admin.js 钳制口径对齐
        const clampTarget = options.makeNav({
          attr,
          keyword: keyword || undefined,
          start: start || undefined,
          end: end || undefined,
          size,
          page: totalPages
        });
        navTo(clampTarget.path, clampTarget.query, { replace: true });
        return { body: '<section class="card contest-detail-card"></section>', bindHandlers() {} };
      }
      const pager = {
        total: Math.max(0, fetchedTotal),
        pages: totalPages,
        current: Math.min(Math.max(1, page), totalPages),
        size,
        rows: fetchedList
      };

      pager.rows.forEach((item) => {
        const sid = String(item?._id || '');
        const pid = String(item?.problem?._id || item?.problem_id || '');
        if (!sid || !pid) return;
        const problemToken = preferredProblemToken(item?.problem || pid, String(options.contestId));
        state.problemContextCache.set(pid, {
          groupId: options.contestGroupId,
          contestId: String(options.contestId),
          problemId: pid,
          problemToken
        });
        state.submissionContextCache.set(sid, {
          groupId: options.contestGroupId,
          contestId: String(options.contestId),
          problemId: pid,
          problemToken,
          submissionId: sid
        });
      });

      const attrLabelMap = Object.fromEntries(attrOptions);
      const filterTags = [];
      // 被忽略的 time 关键字不渲染 chip：避免"显示筛选中、实际全量"的误导
      if (keyword && !timeKeywordIgnored) filterTags.push(`${attrLabelMap[attr]}: ${keyword}`);
      if (start || end) filterTags.push(`${start || '开始日期'} - ${end || '结束日期'}`);

      body = `<section class="card contest-detail-card">
        <div class="contest-detail-card-head">
          <h3>${pager.total}次提交</h3>
        </div>
        <div class="contest-submission-filter-row">
          <form id="contest-submission-search" class="contest-submission-search">
            <div class="contest-submission-search-main">
              <span class="contest-search-icon" aria-hidden="true"></span>
              <select name="attr" class="contest-submission-attr" aria-label="搜索属性">
                ${attrOptions
                  .map(([key, label]) => `<option value="${key}" ${key === attr ? 'selected' : ''}>${label}</option>`)
                  .join('')}
              </select>
              <input name="keyword" placeholder="${attr === 'id' ? '完整提交 ID 精确匹配' : (attr === 'user' ? (options.hasGroupNickname ? '按昵称/邮箱搜索（含组内昵称）' : '按昵称/邮箱搜索') : '搜索')}" value="${escapeHtml(keyword)}" aria-label="搜索关键字" />
            </div>
            <label class="contest-submission-date"><input name="start" type="date" value="${escapeHtml(start)}" aria-label="开始日期" /></label>
            <span class="contest-submission-date-sep">-</span>
            <label class="contest-submission-date"><input name="end" type="date" value="${escapeHtml(end)}" aria-label="结束日期" /></label>
          </form>
          ${
            filterTags.length
              ? `<div class="contest-submission-active-filters">${filterTags
                  .map((text) => `<span class="contest-filter-chip">${escapeHtml(text)}</span>`)
                  .join('')}</div>`
              : ''
          }
        </div>
        <div class="table-wrap contest-detail-table-wrap">
          <table class="contest-detail-table contest-detail-submission-table">
            <thead>
              <tr>
                <th>提交ID</th>
                <th>题名</th>
                <th>提交人</th>
                <th>提交时间</th>
                <th>提交状态</th>
                ${options.canModerate ? '<th>操作</th>' : ''}
              </tr>
            </thead>
            <tbody>
              ${
                pager.rows
                  .map((item) => {
                    const sid = String(item?._id || '');
                    const pid = String(item?.problem?._id || item?.problem_id || '');
                    const hasLink = Boolean(sid && pid);
                    const problemRef = item?.problem && typeof item.problem === 'object' ? item.problem : pid;
                    const href = hasLink
                      ? hashPath(problemSubmissionPath(options.contestGroupId, options.contest, problemRef, sid))
                      : '';
                    const isSelf = state.user && String(state.user._id) === String(item?.user?._id || item?.user_id || '');
                    // [口径统一] 身份展示与封禁标签统一走 rankIdentity（组内昵称优先，
                    // 回退平台昵称），与排名页签一致——同一人在两个页签显示同一个名字
                    const identity = rankIdentity(item?.user);
                    // [展示口径] 展示列直接用 identity（renderRankIdentityCell 对 '-'
                    // 已有兜底）；封禁标签用 user_id 兜底（操作精确性）——目的不同
                    const targetLabel = identity !== '-' ? identity : String(item?.user_id || '-');
                    return `<tr class="${isSelf ? 'self' : ''}">
                      <td>${hasLink ? `<a href="${href}">${escapeHtml(item?.ID || sid)}</a>` : escapeHtml(item?.ID || sid || '-')}</td>
                      <td>${escapeHtml(item?.problem?.title || item?.problem?.name || '-')}</td>
                      <td>${renderRankIdentityCell(identity, escapeHtml, 'open-problem-rank-identity')}${
                        isSelf ? '<span class="open-self-tag">我</span>' : ''
                      }</td>
                      <td>${fmtDate(item?.create_time)}</td>
                      <td>${openStatusChip(item?.status)}${renderHiddenResultReview(item?.hidden_result_review_required)}</td>
                      ${options.canModerate ? `<td>${item?.valid === false ? '<span class="submission-banned-label">已封禁</span>' : (options.canBan ? renderSubmissionBanAction({ canManage: true, submissionId: sid, targetLabel, escapeHtml }) : '<span class="form-hint is-form-hint-tertiary">—</span>')}</td>` : ''}
                    </tr>`;
                  })
                  .join('') || `<tr><td colspan="${5 + (options.canModerate ? 1 : 0)}" class="empty">暂无提交记录</td></tr>`
              }
            </tbody>
          </table>
        </div>
        ${(() => {
          const target = options.makeNav({
            attr,
            keyword: keyword || undefined,
            start: start || undefined,
            end: end || undefined
          });
          return renderFrontPager(pager, target.path, target.query);
        })()}
      </section>${options.canBan ? renderSubmissionBanModal({ isTeamRanking: false }) : ''}`;

      bindHandlers = () => {
        const form = app.querySelector('#contest-submission-search');
        if (!form) return;
        const attrInput = form.querySelector('[name="attr"]');
        const keywordInput = form.querySelector('[name="keyword"]');
        const startInput = form.querySelector('[name="start"]');
        const endInput = form.querySelector('[name="end"]');

        const commit = () => {
          const target = options.makeNav({
            attr: attrInput?.value || 'problem',
            keyword: keywordInput?.value?.trim() || undefined,
            start: startInput?.value || undefined,
            end: endInput?.value || undefined,
            page: 1,
            size
          });
          navTo(target.path, target.query);
        };

        form.addEventListener('submit', (event) => {
          event.preventDefault();
          commit();
        });

        if (keywordInput) {
          keywordInput.addEventListener('keydown', (event) => {
            if (event.key === 'Enter') {
              event.preventDefault();
              commit();
            }
          });
        }

        [attrInput, startInput, endInput].forEach((node) => {
          if (!node) return;
          node.addEventListener('change', () => {
            // 搜索属性切换时同步 placeholder（ID 为完整精确匹配，评审清单 2）
            if (node === attrInput && keywordInput) {
              keywordInput.placeholder = attrInput.value === 'id' ? '完整提交 ID 精确匹配' : (attrInput.value === 'user' ? (options.hasGroupNickname ? '按昵称/邮箱搜索（含组内昵称）' : '按昵称/邮箱搜索') : '搜索');
            }
            commit();
          });
        });

        if (options.canBan) {
          bindSubmissionBanModal({
            api,
            showToast,
            openOverlayModal,
            closeOverlayModal,
            onSuccess: () => {
              // [评审 F-P3-7] 封禁使提交 valid:false，计数应下降——清除 30s stats
              // 缓存避免"已封禁"标签与旧计数短时矛盾
              if (options.contestId) clearContestStatsCache(String(options.contestId));
              const target = options.makeNav({
                attr,
                keyword: keyword || undefined,
                start: start || undefined,
                end: end || undefined,
                page,
                size
              });
              navTo(target.path, target.query, { replace: true });
            }
          });
        }
      };

    return { body, bindHandlers };
  }

  return { render };
}
