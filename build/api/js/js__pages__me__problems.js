export function createMeProblemPages(deps) {
  const {
    app,
    api,
    hashPath,
    escapeHtml,
    ensureAuthedUserPage,
    rerenderApp,
    meProfileShell,
    bindMeProfileShell,
    mePager,
    formatInt,
    formatPercent,
    dateOnly,
    settle,
    failedRow,
    getMeOverview
  } = deps;

  const PAGE_SIZE = 10;

  const toPage = (value, fallback = 1) => {
    const num = Number(value);
    if (!Number.isFinite(num) || num < 1) return fallback;
    return Math.floor(num);
  };

  // 参与的题目：样式沿用个人中心表格，列由需求固定
  async function renderMeProblems(ctx) {
    const auth = ensureAuthedUserPage();
    if (auth) return auth;

    const page = toPage(ctx?.query?.ppPage);
    // 评审 B2/D1：失败与空数据分开——失败显示「加载失败 + 重试」，
    // 只有请求成功且为空才显示「还没有参与过题目」
    const [overviewResult, payloadResult] = await Promise.all([
      getMeOverview(),
      settle(api('/api/me/participated-problems', { query: { page, size: PAGE_SIZE } }))
    ]);
    const overview = overviewResult.ok ? overviewResult.data : null;
    const payload = payloadResult.ok ? payloadResult.data : null;

    const items = Array.isArray(payload?.items) ? payload.items : [];
    const head = `<thead><tr>
      <th scope="col">状态</th><th scope="col">题目</th><th scope="col" class="r">题目ID</th>
      <th scope="col" class="r" title="该题参与者中通过的比例（按人数去重，与名片的「提交通过率」不同口径）">题目通过率</th>
      <th scope="col" class="r" title="该题已通过的独立用户数；封榜期间冻结为封榜时刻的值">通过人数</th>
      <th scope="col" class="r" title="提交过该题的独立用户数；封榜期间冻结为封榜时刻的值">参与人数</th>
      <th scope="col" class="r" title="我在该题上的提交次数">提交次数</th>
      <th scope="col" class="r" title="我在该题参与者中的名次">排名</th>
      <th scope="col" class="r">出题时间</th>
    </tr></thead>`;
    // 列宽百分比固定；常规尺寸（>720px）不横向滚动，装不下的表头用省略号 + title 兜底，
    // 手机档（≤720px）允许横向滚动保可读（口径见 me-profile.css 顶部注释）。
    // 「我的提交次数」「我的排名」去掉「我的」前缀（表本身即"我的"视角），
    // 否则 6 个汉字在 768 下只有 85px 会被截成「我的提交…」。
    const cols = `<colgroup>
      <col style="width:11%" /><col style="width:18%" /><col style="width:9%" /><col style="width:12%" /><col style="width:10%" />
      <col style="width:10%" /><col style="width:11%" /><col style="width:7%" /><col style="width:12%" />
    </colgroup>`;

    const rows =
      !payloadResult.ok || (payload?.degraded === true && !Number(payload?.total || 0))
        ? failedRow(9)
        : items.length
        ? items
            .map((item) => {
              const done = item.status === 'done';
              const title = item.title || item.name || '';
              // 评审 B-P1-1：封榜期后端会把他人维度覆盖为「封榜时刻快照值」；有值就显示并加「冻结」标记，
              // 只有快照不可用(null)时才显示「封榜中」，不再一律把快照值丢弃成「封榜中」。
              const frozen = item.frozen === true;
              const frozenBadge = frozen ? ' <span class="pf-frozen pf-frozen-inline">冻结</span>' : '';
              const frozenCell = '<span class="pf-frozen">封榜中</span>';
              const frozenAware = (value, fmt) =>
                value != null ? escapeHtml(fmt(value)) + frozenBadge : frozen ? frozenCell : '—';
              return `<tr>
              <td><span class="pf-state ${done ? 'done' : 'fail'}">${done ? '已完成' : '未通过'}</span></td>
              <td class="pf-cell-title" title="${escapeHtml(title)}"><a href="${hashPath(`/problem/${item.problemId}`)}">${escapeHtml(
                title
              )}</a></td>
              <td class="r mono">${item.ID != null ? escapeHtml(item.ID) : '-'}</td>
              <td class="r mono">${frozenAware(item.passRate, (v) => formatPercent(v, 1))}</td>
              <td class="r mono">${frozenAware(item.passUserCount, formatInt)}</td>
              <td class="r mono">${frozenAware(item.attemptUserCount, formatInt)}</td>
              <td class="r mono">${escapeHtml(formatInt(item.mySubmissions))}</td>
              <td class="r mono">${frozen ? frozenCell : item.myRank != null ? escapeHtml(item.myRank) : '<span title="该题未开放排行或暂无排行">未开放</span>'}</td>
              <td class="r mono">${escapeHtml(dateOnly(item.createTime) || '-')}</td>
            </tr>`;
            })
            .join('')
        : `<tr><td colspan="9" class="pf-empty">${Number(payload?.total || 0) > 0 ? '本页没有数据，请返回上一页' : '还没有参与过题目'}</td></tr>`;

    const content = `<section class="pf-card pf-block">
      <div class="pf-block-head">
        <h3>参与的题目</h3>
        <span class="pf-block-meta">含题库、赛事与小组题目</span>
      </div>
      <div class="pf-table-wrap" tabindex="0" role="region" aria-label="数据表格，可横向滚动">
        <table class="pf-table pf-table--problems" aria-label="参与的题目表">${cols}${head}<tbody>${rows}</tbody></table>
      </div>
      <p class="pf-sr-only">「题目通过率」按该题参与者人数去重计算，与名片上的「提交通过率」口径不同。</p>
      ${payloadResult.ok ? mePager({ total: payload?.total, page: payload?.page, size: payload?.size ?? PAGE_SIZE }, '/me/problems', 'pp') : ''}
    </section>`;

    return {
      html: meProfileShell(content, 'problems', { overview }),
      bind() {
        bindMeProfileShell();
        (app || document).querySelectorAll('[data-action="me-retry"]').forEach((button) => {
          button.addEventListener('click', () => rerenderApp());
        });
      }
    };
  }

  return {
    renderMeProblems
  };
}
