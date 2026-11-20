export function createMeContestPages(deps) {
  const {
    app,
    api,
    hashPath,
    escapeHtml,
    ensureAuthedUserPage,
    rerenderApp,
    detectContestStatus,
    meProfileShell,
    bindMeProfileShell,
    mePager,
    formatInt,
    minuteText,
    settle,
    failedBlock,
    getMeOverview
  } = deps;

  const PAGE_SIZE = 6;

  const toPage = (value, fallback = 1) => {
    const num = Number(value);
    if (!Number.isFinite(num) || num < 1) return fallback;
    return Math.floor(num);
  };

  const statusMeta = (status) => {
    if (status === 'upcoming') return { text: '即将举办', cls: 'upcoming' };
    if (status === 'ended') return { text: '已结束', cls: 'ended' };
    return { text: '进行中', cls: 'active' };
  };

  // 参赛记录：把「我参加过的比赛」按卡片列出（小组 Tab 已移至「我的小组」）
  async function renderMeContests(ctx) {
    const auth = ensureAuthedUserPage();
    if (auth) return auth;

    const page = toPage(ctx?.query?.pcPage);
    // 评审 B2/D1：失败与空数据分开，失败给重试入口
    const [overviewResult, payloadResult] = await Promise.all([
      getMeOverview(),
      settle(api('/api/me/contests', { query: { page, size: PAGE_SIZE } }))
    ]);
    const overview = overviewResult.ok ? overviewResult.data : null;
    const payload = payloadResult.ok ? payloadResult.data : null;

    const items = Array.isArray(payload?.items) ? payload.items : [];
    const cards =
      !payloadResult.ok || (payload?.degraded === true && !Number(payload?.total || 0))
        ? failedBlock()
        : items.length
        ? items
            .map((item) => {
              const status = detectContestStatus({
                ongoing: item.ongoing,
                start_time: item.startTime,
                end_time: item.endTime
              });
              const meta = statusMeta(status);
              const teamMode = String(item.organizationMode || 'individual') !== 'individual';
              // 评审 B-P1-1：封榜期后端返回的是「封榜时刻快照值」（非 null）；有值就正常显示，
              // 只有快照不可用(null)时才显示「封榜中」。不能再无视 value 一律显示封榜中
              // （那会把后端算好的快照值整体丢弃，并拼出「封榜中 人参与」病句）。
              const frozen = item.frozen === true;
              const frozenBadge = '<span class="pf-frozen pf-frozen-inline">冻结</span>';
              const metric = (value, unit) =>
                value == null
                  ? frozen
                    ? '<span class="pf-frozen">封榜中</span>'
                    : '—'
                  : `${escapeHtml(formatInt(value))} ${unit}${frozen ? frozenBadge : ''}`;
              return `<article class="pf-camp">
              <div class="pf-camp-head">
                <span class="pf-tag ${teamMode ? 'orange' : 'gray'}">${teamMode ? '团队赛' : '个人赛'}</span>
                <a class="pf-camp-title" href="${hashPath(`/contest/${item.contestId}`)}" title="${escapeHtml(item.title)}">${escapeHtml(item.title)}</a>
                <span class="pf-state ${meta.cls}">${meta.text}</span>
              </div>
              <p class="pf-camp-desc">${escapeHtml(item.desc || '暂无赛事简介')}</p>
              <div class="pf-camp-meta">
                <span>${escapeHtml(minuteText(item.startTime) || '-')} ~ ${escapeHtml(minuteText(item.endTime) || '-')}</span>
                <span title="赛事当前展示题数（与排行榜/官方统计同源）">${item.problemCount == null ? '—' : escapeHtml(formatInt(item.problemCount))} 题</span>
                <span>${metric(item.participantCount, '人参与')}</span>
                <span>${metric(item.submissionCount, '次提交')}</span>
              </div>
            </article>`;
            })
            .join('')
        : `<div class="pf-empty pf-empty-block">${Number(payload?.total || 0) > 0 ? '本页没有数据，请返回上一页' : `还没有参加过比赛，去 <a href="${hashPath('/contests')}">开放赛事</a> 看看吧`}</div>`;

    const content = `<section class="pf-card pf-block">
      <div class="pf-block-head">
        <h3>参赛记录</h3>
        <span class="pf-block-meta">按参赛时间倒序</span>
      </div>
      <div class="pf-camp-list">${cards}</div>
      ${
        payloadResult.ok
          ? mePager(
              { total: payload?.total, page: payload?.page, size: payload?.size ?? PAGE_SIZE, unit: '场' },
              '/me/contests',
              'pc'
            )
          : ''
      }
    </section>`;

    return {
      html: meProfileShell(content, 'contests', { overview }),
      bind() {
        bindMeProfileShell();
        (app || document).querySelectorAll('[data-action="me-retry"]').forEach((button) => {
          button.addEventListener('click', () => rerenderApp());
        });
      }
    };
  }

  return {
    renderMeContests
  };
}
