export function createMeHomePages(deps) {
  const {
    app,
    state,
    api,
    hashPath,
    escapeHtml,
    ensureAuthedUserPage,
    problemStatusMeta,
    openStatusChip,
    fmtScore,
    meProfileShell,
    bindMeProfileShell,
    mePager,
    renderMeHeatmap,
    formatInt,
    minuteText,
    settle,
    failedRow,
    rerenderApp,
    getMeOverview
  } = deps;

  const RANK_PAGE_SIZE = 5;
  const SUBMISSION_PAGE_SIZE = 10;

  // settle/failedRow 统一从 profile-shell 复用（评审 C17/D12），不再各页复制一份

  const toPage = (value, fallback = 1) => {
    const num = Number(value);
    if (!Number.isFinite(num) || num < 1) return fallback;
    return Math.floor(num);
  };

  /** 只把非首页的分页参数带进链接，保持地址干净并避免互相覆盖 */
  const pageQuery = (paging, skipKey) => {
    const query = {};
    Object.entries(paging).forEach(([key, value]) => {
      if (key === skipKey) return;
      if (Number(value) > 1) query[key] = value;
    });
    return query;
  };

  /** 提交记录的题目来源：公共小组下按题单/赛事区分，其余归为小组题目 */
  const submissionSource = (item) => {
    // 评审 A10：题目已删除（problem 为 null）→ 来源未知，显示「—」，不能误标成「公开赛事」
    if (!item?.problem) return '—';
    // 评审 U24：无 group（开放题库/公开赛事，或小组已删）时不能误判为「小组题目」
    if (!item?.group) return item?.contest?.ongoing === true ? '开放题库' : '公开赛事';
    if (item.group.is_public !== true) return '小组题目';
    return item?.contest?.ongoing === true ? '开放题库' : '公开赛事';
  };

  /** 题目开启/关闭：题单恒为开启，赛事题目按结束时间与时间窗判定 */
  const problemOpenLabel = (item) => {
    // 评审 A#16/U26：题目缺失（历史遗留已删/归档不可解析）时不要再冒充「开启」
    if (!item?.problem) return '—';
    const meta = problemStatusMeta(item?.problem, item?.contest);
    return meta?.key === 'active' ? '开启' : '关闭';
  };

  const emptyRow = (colspan, text) => `<tr><td colspan="${colspan}" class="pf-empty">${text}</td></tr>`;

  // 列宽用百分比固定（table-layout:fixed），保证永远不会撑出横向滚动条
  const PROBLEM_RANK_COLS = `<colgroup><col style="width:58%" /><col style="width:14%" /><col style="width:15%" /><col style="width:13%" /></colgroup>`;
  const CONTEST_RANK_COLS = `<colgroup><col style="width:40%" /><col style="width:16%" /><col style="width:13%" /><col style="width:17%" /><col style="width:14%" /></colgroup>`;
  // 操作列要放得下「详情」（6% 在 780 最小宽度下只有 47px，去掉内边距只剩一个字）
  const SUBMISSION_COLS = `<colgroup><col style="width:10%" /><col style="width:20%" /><col style="width:10%" /><col style="width:10%" /><col style="width:11%" /><col style="width:15%" /><col style="width:16%" /><col style="width:8%" /></colgroup>`;

  function renderProblemRankTable(payload, paging, failed = false) {
    const items = Array.isArray(payload?.items) ? payload.items : [];
    const head = `<thead><tr><th scope="col">题目</th><th scope="col" class="r">题目ID</th><th scope="col" class="r">提交次数</th><th scope="col" class="r">排名</th></tr></thead>`;
    if (failed) {
      return `<div class="pf-table-wrap" tabindex="0" role="region" aria-label="数据表格，可横向滚动"><table class="pf-table pf-table--mine" aria-label="已做题目排名表">${PROBLEM_RANK_COLS}${head}<tbody>${failedRow(4)}</tbody></table></div>`;
    }
    if (!items.length) {
      // 页码越界（total > 0 但本页为空）时仍要渲染分页器，否则用户会被困在空页、无路可退
      return `<div class="pf-table-wrap" tabindex="0" role="region" aria-label="数据表格，可横向滚动"><table class="pf-table pf-table--mine" aria-label="已做题目排名表">${PROBLEM_RANK_COLS}${head}<tbody>${emptyRow(
        4,
        Number(payload?.total || 0) > 0 ? '本页没有数据，请返回上一页' : '开放题库里还没有已完成或提交过的题目'
      )}</tbody></table></div>
      ${
        Number(payload?.total || 0) > 0
          ? mePager(
              { total: payload?.total, page: payload?.page, size: payload?.size ?? RANK_PAGE_SIZE },
              '/me',
              'pr',
              pageQuery(paging, 'prPage')
            )
          : ''
      }`;
    }
    const rows = items
      .map(
        (item) => `<tr>
          <td class="pf-cell-title" title="${escapeHtml(item.title || item.name || '')}"><a href="${hashPath(`/problem/${item.problemId}`)}">${escapeHtml(item.title || item.name)}</a></td>
          <td class="r mono">${item.ID != null ? escapeHtml(item.ID) : '-'}</td>
          <td class="r mono">${escapeHtml(formatInt(item.submissions))}</td>
          <td class="r mono">${item.rank != null ? escapeHtml(item.rank) : '<span title="该题未开放排行或暂无排行">未开放</span>'}</td>
        </tr>`
      )
      .join('');
    return `<div class="pf-table-wrap" tabindex="0" role="region" aria-label="数据表格，可横向滚动"><table class="pf-table pf-table--mine" aria-label="已做题目排名表">${PROBLEM_RANK_COLS}${head}<tbody>${rows}</tbody></table></div>
      ${mePager({ total: payload?.total, page: payload?.page, size: payload?.size ?? RANK_PAGE_SIZE }, '/me', 'pr', pageQuery(paging, 'prPage'))}`;
  }

  function renderContestRankTable(payload, paging, failed = false) {
    const items = Array.isArray(payload?.items) ? payload.items : [];
    const head = `<thead><tr><th scope="col">赛事</th><th scope="col" class="r" title="已完成题数 / 赛事总题数（均按当前展示版本统计，口径一致）">完成数量</th><th scope="col" class="r">得分</th><th scope="col" class="r">提交次数</th><th scope="col" class="r">排名</th></tr></thead>`;
    if (failed) {
      return `<div class="pf-table-wrap" tabindex="0" role="region" aria-label="数据表格，可横向滚动"><table class="pf-table pf-table--ranks" aria-label="参赛排名表">${CONTEST_RANK_COLS}${head}<tbody>${failedRow(5)}</tbody></table></div>`;
    }
    if (!items.length) {
      return `<div class="pf-table-wrap" tabindex="0" role="region" aria-label="数据表格，可横向滚动"><table class="pf-table pf-table--ranks" aria-label="参赛排名表">${CONTEST_RANK_COLS}${head}<tbody>${emptyRow(
        5,
        Number(payload?.total || 0) > 0 ? '本页没有数据，请返回上一页' : '还没有参加过赛事'
      )}</tbody></table></div>
      ${
        Number(payload?.total || 0) > 0
          ? mePager(
              { total: payload?.total, page: payload?.page, size: payload?.size ?? RANK_PAGE_SIZE, unit: '场' },
              '/me',
              'cr',
              pageQuery(paging, 'crPage')
            )
          : ''
      }`;
    }
    const rows = items
      .map((item) => {
        const solved = Number(item.solved || 0);
        const total = item.problemCount == null ? '—' : formatInt(item.problemCount);
        return `<tr>
          <td class="pf-cell-title" title="${escapeHtml(item.title || '')}"><a href="${hashPath(`/contest/${item.contestId}`)}">${escapeHtml(item.title)}</a></td>
          <td class="r mono">${escapeHtml(`${formatInt(solved)} / ${total}`)}</td>
          <td class="r mono">${item.score == null ? '—' : escapeHtml(fmtScore(item.score, 2))}</td>
          <td class="r mono">${escapeHtml(formatInt(item.submissions))}</td>
          <td class="r mono">${item.frozen === true
            ? '<span class="pf-frozen">封榜中</span>'
            : item.rank != null
              ? escapeHtml(item.rank)
              : '-'}</td>
        </tr>`;
      })
      .join('');
    return `<div class="pf-table-wrap" tabindex="0" role="region" aria-label="数据表格，可横向滚动"><table class="pf-table pf-table--ranks" aria-label="参赛排名表">${CONTEST_RANK_COLS}${head}<tbody>${rows}</tbody></table></div>
      ${mePager({ total: payload?.total, page: payload?.page, size: payload?.size ?? RANK_PAGE_SIZE, unit: '场' }, '/me', 'cr', pageQuery(paging, 'crPage'))}`;
  }

  function renderSubmissionTable(payload, paging, failed = false) {
    const list = Array.isArray(payload) ? payload : payload?.list || [];
    const total = Array.isArray(payload) ? list.length : payload?.total || list.length;
    const head = `<thead><tr>
      <th scope="col">提交ID</th><th scope="col">题目</th><th scope="col" class="r">题目ID</th><th scope="col">题目状态</th><th scope="col">来源</th><th scope="col">提交时间</th><th scope="col">状态</th><th scope="col" class="r">操作</th>
    </tr></thead>`;
    if (failed) {
      return `<div class="pf-table-wrap" tabindex="0" role="region" aria-label="数据表格，可横向滚动"><table class="pf-table pf-table--submissions" aria-label="提交记录表">${SUBMISSION_COLS}${head}<tbody>${failedRow(8)}</tbody></table></div>`;
    }
    if (!list.length) {
      return `<div class="pf-table-wrap" tabindex="0" role="region" aria-label="数据表格，可横向滚动"><table class="pf-table pf-table--submissions" aria-label="提交记录表">${SUBMISSION_COLS}${head}<tbody>${emptyRow(
        8,
        total > 0 ? '本页没有数据，请返回上一页' : '暂无提交记录'
      )}</tbody></table></div>
      ${
        total > 0
          ? mePager(
              { total, page: payload?.page ?? paging.spPage, size: payload?.size ?? SUBMISSION_PAGE_SIZE },
              '/me',
              'sp',
              pageQuery(paging, 'spPage')
            )
          : ''
      }`;
    }
    const rows = list
      .map((item) => {
        const problemId = item?.problem?._id || '';
        const problemTitle = item?.problem?.title || item?.problem?.name || '-';
        const open = problemOpenLabel(item);
        return `<tr>
          <td class="mono">${escapeHtml(item.ID != null ? `#${item.ID}` : '-')}</td>
          <td class="pf-cell-title" title="${escapeHtml(problemTitle)}">${
            problemId
              ? `<a href="${hashPath(`/problem/${problemId}`)}">${escapeHtml(problemTitle)}</a>`
              : escapeHtml(problemTitle)
          }</td>
          <td class="r mono">${item?.problem?.ID != null ? escapeHtml(item.problem.ID) : '-'}</td>
          <td>${open === '—' ? '<span class="pf-muted">—</span>' : `<span class="pf-state ${open === '开启' ? 'on' : 'off'}">${open}</span>`}</td>
          <td>${escapeHtml(submissionSource(item))}</td>
          <td class="mono" title="${escapeHtml(minuteText(item.create_time) || '-')}">${escapeHtml(minuteText(item.create_time) || '-')}</td>
          <td title="${escapeHtml(item.status || '')}">${openStatusChip(item.status)}</td>
          <td class="r"><a class="pf-link" href="${hashPath(`/submission/${item._id}`)}" aria-label="查看提交 ${escapeHtml(item.ID != null ? `#${item.ID}` : '')} 详情">详情</a></td>
        </tr>`;
      })
      .join('');
    return `<div class="pf-table-wrap" tabindex="0" role="region" aria-label="数据表格，可横向滚动"><table class="pf-table pf-table--submissions" aria-label="提交记录表">${SUBMISSION_COLS}${head}<tbody>${rows}</tbody></table></div>
      ${mePager({ total, page: payload?.page ?? paging.spPage, size: SUBMISSION_PAGE_SIZE }, '/me', 'sp', pageQuery(paging, 'spPage'))}`;
  }

  async function renderMeHome(ctx) {
    const auth = ensureAuthedUserPage();
    if (auth) return auth;

    const paging = {
      prPage: toPage(ctx?.query?.prPage),
      crPage: toPage(ctx?.query?.crPage),
      spPage: toPage(ctx?.query?.spPage)
    };

    const [overviewResult, problemResult, contestResult, submissionResult] = await Promise.all([
      getMeOverview(),
      settle(api('/api/me/problem-ranks', { query: { page: paging.prPage, size: RANK_PAGE_SIZE } })),
      settle(api('/api/me/contest-ranks', { query: { page: paging.crPage, size: RANK_PAGE_SIZE } })),
      settle(
        api(`/api/submissions/user/${state.user._id}`, {
          query: {
            withCount: 1,
            limit: SUBMISSION_PAGE_SIZE,
            skip: (paging.spPage - 1) * SUBMISSION_PAGE_SIZE
          }
        })
      )
    ]);

    const overview = overviewResult.ok ? overviewResult.data : null;
    const heatmap = overview?.heatmap || null;

    const content = `
      <section class="pf-card pf-block">
        <div class="pf-block-head">
          <h3>提交热力图</h3>
          <span class="pf-block-meta">${
            overviewResult.ok && heatmap
              ? `共 ${escapeHtml(formatInt(heatmap?.total || 0))} 次提交 · 活跃 ${escapeHtml(
                  formatInt(heatmap?.activeDays || 0)
                )} 天`
              : '加载失败'
          }</span>
        </div>
        ${renderMeHeatmap(heatmap, !overviewResult.ok || (overviewResult.ok && overview?.heatmap === null))}
      </section>

      <div class="pf-grid2">
        <section class="pf-card pf-block">
          <div class="pf-block-head">
            <h3>已做题目排名</h3>
            <span class="pf-block-meta">开放题库 · 按提交过的题目</span>
          </div>
          ${renderProblemRankTable(problemResult.data, paging, !problemResult.ok || (problemResult.ok && problemResult.data?.degraded === true && !problemResult.data?.total))}
        </section>
        <section class="pf-card pf-block">
          <div class="pf-block-head">
            <h3>参赛排名</h3>
            <span class="pf-block-meta">赛事完成数量 / 得分 / 排名</span>
          </div>
          ${renderContestRankTable(contestResult.data, paging, !contestResult.ok || (contestResult.ok && contestResult.data?.degraded === true && !contestResult.data?.total))}
        </section>
      </div>

      <section class="pf-card pf-block">
        <div class="pf-block-head">
          <h3>提交记录</h3>
          <span class="pf-block-meta">最近的提交，按时间倒序</span>
        </div>
        ${renderSubmissionTable(submissionResult.data, paging, !submissionResult.ok)}
      </section>`;

    return {
      html: meProfileShell(content, 'home', { overview }),
      bind() {
        bindMeProfileShell();
        // 任一区块失败后可以就地重试（整页重渲染，失败请求没有进缓存）
        (app || document).querySelectorAll('[data-action="me-retry"]').forEach((button) => {
          button.addEventListener('click', () => rerenderApp());
        });
      }
    };
  }

  return {
    renderMeHome
  };
}
