/**
 * 个人中心外壳（设计稿版）：名片 + 答题情况 + 顶部 Tab + 内容区。
 *
 * - 个人中心五个页签（总览 / 参与的题目 / 参赛记录 / 我的小组 / 账号设置）使用本外壳；
 * - 名片只做展示：头像（按性别）/ 昵称 / 签名（两行截断）/ 注册时间；
 *   昵称、签名统一在「账号设置」里编辑（所在地字段已移除）。
 */
export function createMeProfileShell(deps) {
  const {
    app,
    state,
    hashPath,
    navTo,
    escapeHtml,
    profileAvatar,
    shellDefault
  } = deps;

  const PROFILE_TABS = [
    { key: 'home', label: '总览', path: '/me' },
    { key: 'problems', label: '参与的题目', path: '/me/problems' },
    { key: 'contests', label: '参赛记录', path: '/me/contests' },
    { key: 'groups', label: '我的小组', path: '/me/groups' },
    { key: 'settings', label: '账号设置', path: '/me/settings' }
  ];
  // 消息入口保持在「名字旁边的铃铛」（ui/shared.js 的 icon-bell 弹窗 → 查看全部消息），
  // 不设为页签——曾短暂加过第六个页签，产品口径确认消息只挂铃铛，已撤（见 FIX-REPORT）。
  // /me/messages 页面本身保留，由铃铛弹窗进入，页内提供返回链路。

  // 评审 D12：日期统一按北京时间格式化，与后端热力图的日界口径一致
  //（此前用浏览器本地时区，非 UTC+8 用户会看到「注册时间」与「哪天有提交」差一天）。
  // sv-SE locale + timeZone 输出稳定的 YYYY-MM-DD [HH:mm]，不受运行环境影响。
  const BEIJING_TZ = "Asia/Shanghai";
  const beijingFormat = (value, withTime) => {
    if (!value) return "";
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return "";
    return new Intl.DateTimeFormat("sv-SE", {
      timeZone: BEIJING_TZ,
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
      ...(withTime ? { hour: "2-digit", minute: "2-digit" } : {})
    }).format(date);
  };
  const dateOnly = (value) => beijingFormat(value, false);
  const minuteText = (value) => beijingFormat(value, true);

  const formatInt = (value) => {
    const num = Number(value);
    if (!Number.isFinite(num)) return "0";
    return num.toLocaleString("en-US");
  };

  // null / undefined = 没有可算的分母（无人参与、封榜中），必须与真实的 0% 区分开，
  // 否则「没人做过」会显示成「通过率 0%」，被误读成「全都没过」。
  // 评审 D12：固定 1 位小数——同列出现「50%」与「33.3%」混排时小数点不对齐
  const formatPercent = (value, digits = 1) => {
    if (value === null || value === undefined || value === "") return "—";
    const num = Number(value);
    if (!Number.isFinite(num)) return "—";
    if (num <= 0) return "0%";
    return `${(num * 100).toFixed(digits)}%`;
  };

  // 评审 B2/D1：把「接口失败」与「确实没数据」区分开的统一三态助手。
  // 四个子页（参与的题目/参赛记录/我的小组/消息）与总览共用同一套语义：
  // 失败 → failedRow/failedBlock + 重试按钮；只有 ok===true 且为空才显示业务空态。
  const settle = (promise) =>
    Promise.resolve(promise)
      .then((data) => ({ ok: true, data }))
      .catch(() => ({ ok: false, data: null }));
  const failedRow = (colspan) => `<tr><td colspan="${colspan}" class="pf-empty pf-load-failed" role="alert">加载失败
      <button type="button" class="pf-retry" data-action="me-retry">重试</button></td></tr>`;
  const failedBlock = () => `<div class="pf-empty pf-empty-block pf-load-failed" role="alert">加载失败
      <button type="button" class="pf-retry" data-action="me-retry">重试</button></div>`;

  /** 答题情况：去掉「全站排名」「当前积分」后剩余四项 */
  function renderMeStats(stats) {
    // stats 为 null = 接口失败：显示「—」而不是 0，避免用户以为数据被清空
    const unavailable = !stats;
    const safe = stats || {};
    const rate = Number(safe.acceptRate);
    const statValue = (value) => (unavailable ? '—' : formatInt(value));
    const items = [
      { label: '已完成题目', value: statValue(safe.solvedProblemCount), unit: '题' },
      { label: '已做题目', value: statValue(safe.attemptedProblemCount), unit: '题' },
      {
        label: '提交次数',
        value: statValue(safe.submissionCount),
        unit: '次',
        // 评审 A3：与「提交记录」列表（含已删题目、全量）口径可能略有差异，
        // 这里明确本卡口径，避免同屏数字对不上被当成 BUG
        title: '此处统计有对应题目的提交（不含被判无效/封禁的提交，也不含已删除题目）；与下方「提交记录」列表的统计范围可能不同',
        extra:
          !unavailable && Number.isFinite(rate) && safe.submissionCount > 0
            ? `提交通过率 ${formatPercent(rate)}`
            : ''
      },
      { label: '参赛次数', value: statValue(safe.contestCount), unit: '场' }
    ];
    return items
      .map(
        (item) => {
          // 评审 D-07/U18：失败时用 title/aria-label 区分「接口失败」与「确实为 0」
          const title = item.title || (unavailable ? '数据加载失败，请刷新或稍后重试' : '');
          return `<div class="pf-stat"${title ? ` title="${escapeHtml(title)}"` : ''}${unavailable ? ' aria-label="数据加载失败"' : ''}>
          <div class="pf-stat-label">${escapeHtml(item.label)}</div>
          <div class="pf-stat-value">${escapeHtml(item.value)}${
            unavailable ? '' : `<small>${escapeHtml(item.unit)}</small>`
          }</div>
          ${item.extra ? `<div class="pf-stat-extra">${escapeHtml(item.extra)}</div>` : ''}
        </div>`;
        }
      )
      .join('');
  }

  const HEAT_LEVELS = 5;
  // 左侧星期标签：只标周一/周三/周五，避免 7 行都写字太挤
  const HEAT_WEEKDAYS = ['一', '', '三', '', '五', '', ''];

  /**
   * 提交热力图：53 列 × 7 行（最近 371 天），顶部标月份、左侧标星期。
   * 数据来自 /api/me/overview 的 heatmap.days（北京时间日界，缺日补 0）。
   */
  function renderMeHeatmap(heatmap, failed = false) {
    if (failed) {
      return `<div class="pf-heat-failed">热力图加载失败
        <button type="button" class="pf-retry" data-action="me-retry">重试</button></div>`;
    }
    const days = Array.isArray(heatmap?.days) ? heatmap.days : [];
    if (!days.length) {
      return '<div class="pf-heat-empty">暂无提交记录</div>';
    }
    const total = days.reduce((acc, item) => acc + Number(item?.count || 0), 0);
    const max = days.reduce((acc, item) => Math.max(acc, Number(item?.count || 0)), 0);
    const levelOf = (count) => {
      const value = Number(count || 0);
      if (value <= 0) return 0;
      if (max <= HEAT_LEVELS - 1) return Math.min(HEAT_LEVELS - 1, value);
      const step = max / (HEAT_LEVELS - 1);
      return Math.min(HEAT_LEVELS - 1, Math.max(1, Math.ceil(value / step)));
    };

    // 以周一为每列起点：首日按星期补前置空格，保证 7 行对齐
    const first = new Date(`${days[0].date}T00:00:00Z`);
    const firstWeekday = Number.isNaN(first.getTime()) ? 0 : (first.getUTCDay() + 6) % 7;
    const cells = [];
    for (let i = 0; i < firstWeekday; i += 1) {
      cells.push('<i class="pf-heat-cell blank" aria-hidden="true"></i>');
    }
    days.forEach((item) => {
      const count = Number(item?.count || 0);
      const level = levelOf(count);
      // 评审 D7：外层是 role="img"，逐格 aria-label 按规范会被忽略、白写一屏字符串；
      // 保留 title 给鼠标悬浮，读屏走外层的总述 aria-label
      const title = `${item.date} · ${count > 0 ? `${count} 次提交` : "无提交"}`;
      cells.push(`<i class="pf-heat-cell lv-${level}" title="${escapeHtml(title)}"></i>`);
    });
    const columns = Math.ceil(cells.length / 7);

    // 月份标签：取每列首日所在月，月份变化处打一个标签，跨度为到下一个标签的距离
    const monthOfColumn = (col) => {
      const index = Math.min(days.length - 1, Math.max(0, col * 7 - firstWeekday));
      const date = new Date(`${days[index].date}T00:00:00Z`);
      return Number.isNaN(date.getTime()) ? null : date.getUTCMonth() + 1;
    };
    const monthStarts = [];
    let prevMonth = null;
    for (let col = 0; col < columns; col += 1) {
      const month = monthOfColumn(col);
      if (month && month !== prevMonth) {
        monthStarts.push({ col, month });
        prevMonth = month;
      }
    }
    // 月份标签：取每列首日所在月，月份变化处打一个标签，跨度为到下一个标签的距离；
    // 只占 1 列的残月不标（太窄会跟相邻标签挤在一起），交给前一个标签覆盖
    const visibleStarts = monthStarts.filter((item, index) => {
      const nextCol = monthStarts[index + 1]?.col ?? columns;
      return nextCol - item.col >= 2;
    });
    const monthCells = visibleStarts
      .map((item, index) => {
        const nextCol = visibleStarts[index + 1]?.col ?? columns;
        const span = Math.max(1, nextCol - item.col);
        return `<span style="grid-column:${item.col + 1} / span ${span}">${item.month}月</span>`;
      })
      .join('');

    const weekdayCells = HEAT_WEEKDAYS.map((label, index) =>
      label ? `<span style="grid-row:${index + 1}">${label}</span>` : ''
    ).join('');

    const rangeFrom = String(days[0].date || "").slice(0, 7).replace("-", ".");
    const rangeTo = String(days[days.length - 1].date || "").slice(0, 7).replace("-", ".");
    // 评审 D7：读屏只听这一句总述（含总量），不逐格念 371 条
    const aria = `最近 ${days.length} 天提交热力图，共 ${total} 次提交，${days[0].date} 至 ${days[days.length - 1].date}`;

    // 评审 U12：原外层 role="img" 把可聚焦的滚动容器「吞进」image 语义（ARIA 反模式：
    // image 的后代会被当作呈现内容，滚动区域无法被读屏识别）。改为：滚动容器作带名的
    // region，热力网格本身标记 aria-hidden（逐格仅有 title，读屏走 region 名称里的总述）
    return `<div class="pf-heat-wrap" style="--pf-heat-cols:${columns}">
      <div class="pf-heat-scroll" tabindex="0" role="region" aria-label="${escapeHtml(aria)}">
        <div class="pf-heat-months" aria-hidden="true">${monthCells}</div>
        <div class="pf-heat-rows">
          <div class="pf-heat-weekdays" aria-hidden="true">${weekdayCells}</div>
          <div class="pf-heat" aria-hidden="true">${cells.join("")}</div>
        </div>
      </div>
      <details class="pf-heat-details"><summary>每日提交明细</summary><ul>${days.map(item => `<li>${escapeHtml(item.date)}：${Number(item.count) || 0} 次提交</li>`).join('')}</ul></details>
      <div class="pf-heat-legend">
        <span class="pf-heat-range" title="统计最近 ${days.length} 天的全部提交（含已删除题目的提交），与上方「提交次数」卡片口径不同">近 ${days.length} 天 · 共 ${formatInt(total)} 次提交 · ${escapeHtml(rangeFrom)} ~ ${escapeHtml(rangeTo)}</span>
        <span class="pf-heat-scale">
          <span>少</span>
          ${Array.from({ length: HEAT_LEVELS }, (_, idx) => `<i class="pf-heat-cell lv-${idx}"></i>`).join("")}
          <span>多</span>
        </span>
      </div>
    </div>`;
  }

  /**
   * 个人中心内的小分页（设计稿样式）：`‹ [x] / M ›`，右侧「共 X 条」。
   * - 页码可填写，回车/失焦跳转（页数多时逐个翻页不现实）；
   * - 只有一页时只保留「共 X 条」，不渲染无意义的翻页控件；
   * - prefix 为模块前缀（pr/cr/sp/pp/pc/gp），页码参数为 `${prefix}Page`。
   */
  function mePager(pager, routePath, prefix, extraQuery = {}) {
    const total = Math.max(0, Number(pager?.total || 0));
    const size = Math.max(1, Number(pager?.size || 1));
    const pages = Math.max(1, Number(pager?.pages || Math.ceil(total / size) || 1));
    // 兼容两种入参：{ current } 与 { page }（此前只读 current，导致页码不生效）
    const current = Math.min(pages, Math.max(1, Number(pager?.current ?? pager?.page ?? 1)));
    const unit = String(pager?.unit || '条');

    const baseQuery = { ...extraQuery };
    // 评审 A7/B-P3-1/D14：第 1 页不写页码参数（与 commit() 的干净 URL 口径一致）
    const toHref = (pageNo) =>
      hashPath(
        routePath,
        pageNo <= 1 ? baseQuery : { ...baseQuery, [`${prefix}Page`]: pageNo }
      );

    const arrow = (pageNo, label, glyph) =>
      pageNo
        ? `<a class="pf-pager-arrow" href="${toHref(pageNo)}" aria-label="${label}">${glyph}</a>`
        : `<span class="pf-pager-arrow is-disabled" aria-hidden="true">${glyph}</span>`;

    const control =
      pages > 1
        ? `<div class="pf-pager-main">
            ${arrow(current > 1 ? current - 1 : 0, '上一页', '‹')}
            <input class="pf-pager-input" type="text" inputmode="numeric" data-action="pf-pager-go"
              value="${current}" style="width:${38 + Math.max(0, String(pages).length - 3) * 8}px"
              aria-label="跳转到页码，共 ${formatInt(pages)} 页" />
            <span class="pf-pager-slash">/ ${formatInt(pages)}</span>
            ${arrow(current < pages ? current + 1 : 0, '下一页', '›')}
          </div>`
        : '';

    return `<div class="pf-pager" data-route="${escapeHtml(routePath)}" data-prefix="${escapeHtml(prefix)}" data-pages="${pages}" data-current="${current}" data-base-query="${escapeHtml(
      encodeURIComponent(JSON.stringify(baseQuery))
    )}">
      ${control}
      <span class="pf-pager-total">共 ${formatInt(total)} ${escapeHtml(unit)}</span>
    </div>`;
  }

  function meProfileShell(contentHtml, active = 'home', options = {}) {
    const overview = options.overview || null;
    // overview 接口失败时用本地登录态兜底，名片至少还能显示昵称/头像，
    // 而不是变成空白（统计区会用「—」表达失败）
    const fallback = state?.user || {};
    const profile = overview?.profile || {
      _id: fallback._id || '',
      ID: fallback.ID ?? 0,
      nickname: fallback.nickname || '',
      introduction: fallback.introduction || '',
      gender: fallback.gender || '',
      createTime: fallback.create_time || null
    };
    const user = state.user || {};
    const nickname = String(profile.nickname || user.nickname || `用户${user.ID || ''}`);
    // 用 ?? 而不是 ||：用户主动清空签名（空串）时不能用本地缓存回填旧值
    const introduction = String(profile.introduction ?? user.introduction ?? '');
    const createdAt = dateOnly(profile.createTime || user.create_time);
    const userId = profile.ID || user.ID || '';
    // 默认头像按性别生成（gender 由 overview.profile 提供；缺省按 ID 兜底）
    const avatar = profileAvatar({ ID: userId || user.ID || 1, gender: profile.gender || user.gender });
    // 评审 D4：子页 h1 反映当前页主题（不再恒为「个人中心」）
    const activeTab = PROFILE_TABS.find((tab) => tab.key === active);

    const signHtml = introduction
      ? `<p class="pf-sign-text" data-role="pf-sign-text" title="${escapeHtml(introduction)}">${escapeHtml(introduction)}</p>`
      : '<p class="pf-sign-text is-empty" data-role="pf-sign-text">暂时没有签名</p>';

    // 名片底部只展示注册时间（所在地字段已从产品移除）
    const metaHtml =
      createdAt
        ? `<div class="pf-id-meta">
            <span class="pf-meta-item" data-role="pf-registered">
              <span class="pf-meta-text">注册时间 ${escapeHtml(createdAt)}</span>
            </span>
          </div>`
        : '';

    return shellDefault(
      `<main class="page-main me-profile-page">
        <h1 class="pf-sr-only">个人中心${escapeHtml(options.pageLabel ? ` · ${options.pageLabel}` : activeTab && activeTab.key !== 'home' ? ` · ${activeTab.label}` : '')}</h1>
        <div class="pf-wrap">
          <section class="pf-hero">
            <div class="pf-card pf-id">
              <div class="pf-id-main">
                <img class="pf-avatar" src="${escapeHtml(avatar)}" alt="" />
                <div class="pf-id-body">
                  <p class="pf-id-name" title="${escapeHtml(nickname)}">${escapeHtml(nickname)}</p>
                  ${signHtml}
                </div>
              </div>
              ${metaHtml}
            </div>
            <div class="pf-card pf-stats">
              <div class="pf-stats-head">
                <h3>答题情况</h3>
                <a class="pf-stats-more" href="${hashPath('/me/problems')}">查看参与的题目 ›</a>
              </div>
              <div class="pf-statrow">${renderMeStats(overview?.stats)}</div>
            </div>
          </section>

          <div class="pf-tabs-row">
            <nav class="pf-tabs" aria-label="个人中心导航">
              ${PROFILE_TABS.map(
                (tab) =>
                  `<a class="${tab.key === active ? 'on' : ''}" href="${hashPath(tab.path)}"${
                    tab.key === active ? ' aria-current="page"' : ''
                  }>${escapeHtml(tab.label)}</a>`
              ).join('')}
            </nav>
          </div>

          <div class="pf-body">${contentHtml}</div>
        </div>
      </main>`,
      { top: 'none' }
    );
  }

  /**
   * 绑定外壳内的交互：目前只剩分页的「填写页码跳转」。
   * 各页面 bind() 里统一调用（名字沿用 bindMeProfileShell，避免全量改名）。
   */
  function bindMeProfileShell() {
    // 评审 D-A3：表格容器默认都带 tabindex=0，但不溢出的表格会变成多余的 Tab 停靠点。
    // 渲染后按真实布局判断：仅在确实横向溢出时保留可聚焦（下一帧测量，避免布局未就绪误判）。
    const wraps = [...app.querySelectorAll('.pf-table-wrap, .pf-heat-scroll')];
    const syncOverflow = () => wraps.forEach(wrap => {
      if (wrap.clientWidth > 0 && wrap.scrollWidth > wrap.clientWidth + 1) wrap.setAttribute('tabindex', '0');
      else wrap.removeAttribute('tabindex');
    });
    requestAnimationFrame(syncOverflow);
    if (typeof ResizeObserver !== 'undefined') {
      const observer = new ResizeObserver(syncOverflow);
      wraps.forEach(wrap => observer.observe(wrap));
      window.addEventListener('hashchange', () => observer.disconnect(), { once: true });
    }
    app.querySelectorAll('.pf-pager[data-prefix]').forEach((pager) => {
      if (pager.dataset.bound === '1') return;
      pager.dataset.bound = '1';

      const input = pager.querySelector('[data-action="pf-pager-go"]');
      if (!input) return;

      const routePath = pager.dataset.route || '/me';
      const prefix = pager.dataset.prefix || '';
      const pages = Math.max(1, Number(pager.dataset.pages || 1));
      const current = Math.max(1, Number(pager.dataset.current || 1));
      let baseQuery = {};
      try {
        baseQuery = JSON.parse(decodeURIComponent(pager.dataset.baseQuery || '%7B%7D')) || {};
      } catch {
        baseQuery = {};
      }

      const commit = () => {
        const raw = String(input.value || '').trim();
        const parsed = Number(raw);
        if (!raw || !Number.isFinite(parsed)) {
          input.value = String(current);
          return;
        }
        const target = Math.min(pages, Math.max(1, Math.floor(parsed)));
        input.value = String(target);
        if (target === current) return;
        // 第 1 页不带参数，保持地址干净（与页码链接同一口径）
        navTo(routePath, { ...baseQuery, [`${prefix}Page`]: target > 1 ? target : undefined });
      };

      input.addEventListener('focus', () => input.select());
      input.addEventListener('keydown', (event) => {
        if (event.key !== 'Enter') return;
        event.preventDefault();
        // 评审 B4：不要在这里 blur()——blur 监听会再 commit 一次，
        // 一次回车 = 两轮完整渲染（/me 页 8 个 API 请求），白白烧限流配额
        commit();
      });
      input.addEventListener('blur', event => {
        if (event.relatedTarget?.closest('.pf-pager') === pager) return;
        commit();
      });
    });
  }

  return {
    meProfileShell,
    bindMeProfileShell,
    mePager,
    renderMeStats,
    renderMeHeatmap,
    dateOnly,
    minuteText,
    formatInt,
    formatPercent,
    settle,
    failedRow,
    failedBlock
  };
}
