/**
 * 赛事截止提醒弹窗
 *
 * 进入赛事详情页时调用 maybeShowContestDeadlineRemind(contest)：
 * 赛事开启截止提醒（is_deadline_remind）且当前时间进入
 * 截止前 deadline_remind_day 天窗口内时弹窗提示剩余天数。
 * 勾选"今天内不再提醒"后当天不再弹出，次日恢复（localStorage 按天记忆）。
 * 弹窗视觉与首页公告弹窗（home.css 的 home-modal）同款，样式见 group-ui.css。
 */

const STORAGE_KEY_PREFIX = 'cannjudge_deadline_remind_hide_';
const SESSION_KEY_PREFIX = 'cannjudge_deadline_remind_shown_';
const MODAL_ID = 'contest-deadline-remind-modal';
const TODAY_CHECK_ID = 'contest-deadline-remind-today';
const DAY_MS = 24 * 60 * 60 * 1000;

const ICON_CLOSE =
  '<svg width="24" height="24" viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18" stroke="rgb(0,0,0)" stroke-width="1.4" stroke-linecap="round"/></svg>';
const ICON_NOTICE =
  '<svg width="16" height="16" viewBox="0 0 16 16" fill="none" aria-hidden="true"><rect x="1.5" y="3" width="13" height="10.5" rx="2" stroke="rgb(250,100,1)"/><path d="M1.5 6.5h13M4.5 4.5V2M8 4.5V2M11.5 4.5V2" stroke="rgb(250,100,1)" stroke-width="1"/></svg>';

function todayStr() {
  const now = new Date();
  const month = String(now.getMonth() + 1).padStart(2, '0');
  const date = String(now.getDate()).padStart(2, '0');
  return `${now.getFullYear()}-${month}-${date}`;
}

function fmtDateTime(value) {
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return '';
  const pad = (n) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

function escapeHtml(text) {
  return String(text == null ? '' : text)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function isDismissedToday(contestId) {
  try {
    return localStorage.getItem(STORAGE_KEY_PREFIX + contestId) === todayStr();
  } catch {
    return false;
  }
}

function dismissToday(contestId) {
  try {
    localStorage.setItem(STORAGE_KEY_PREFIX + contestId, todayStr());
  } catch {
    /* localStorage 不可用时静默降级：下次进入继续提醒 */
  }
}

// 会话级去重：同一浏览会话内对同一赛事只弹一次，避免在同一赛事页切页签/翻排行榜/刷新时反复弹
function isShownThisSession(contestId) {
  try {
    return sessionStorage.getItem(SESSION_KEY_PREFIX + contestId) === '1';
  } catch {
    return false;
  }
}

function markShownThisSession(contestId) {
  try {
    sessionStorage.setItem(SESSION_KEY_PREFIX + contestId, '1');
  } catch {
    /* sessionStorage 不可用则退化为「每次渲染都可能弹」 */
  }
}

// 离开该赛事（或换赛事）时由 app 路由调用：清掉"本会话已展示"标记，使重新进入会再弹
export function resetContestDeadlineRemindDedupe() {
  try {
    const keys = [];
    for (let i = 0; i < sessionStorage.length; i += 1) {
      const key = sessionStorage.key(i);
      if (key && key.startsWith(SESSION_KEY_PREFIX)) keys.push(key);
    }
    keys.forEach((key) => sessionStorage.removeItem(key));
  } catch {
    /* sessionStorage 不可用则跳过 */
  }
}

// 任意方式关闭（按钮/右上角/Esc/点遮罩）都遵循勾选状态：
// 勾了"今天内不再提醒"就记录当天，否则仅关闭
function closeModal() {
  const modal = document.getElementById(MODAL_ID);
  if (modal) {
    const checked = modal.querySelector(`#${TODAY_CHECK_ID}`)?.checked === true;
    if (checked && modal.dataset.contestId) dismissToday(modal.dataset.contestId);
    modal.remove();
  }
  document.removeEventListener('keydown', onEscKey);
}

function onEscKey(event) {
  if (event.key === 'Escape') closeModal();
}

export function maybeShowContestDeadlineRemind(contest) {
  if (!contest || contest.is_deadline_remind !== true) return;
  const endTime = contest.end_time ? new Date(contest.end_time) : null;
  if (!endTime || Number.isNaN(endTime.getTime())) return;

  const now = Date.now();
  const endMs = endTime.getTime();
  if (endMs <= now) return; // 已截止不再提醒

  const remindDays = Number(contest.deadline_remind_day || 0);
  if (remindDays <= 0) return;
  if (endMs - now > remindDays * DAY_MS) return; // 未进入提醒窗口

  const contestId = String(contest._id || contest.id || '');
  if (!contestId || isDismissedToday(contestId)) return;
  if (isShownThisSession(contestId)) return;

  // 路由复用/二次进入时先清掉旧弹窗，避免叠加
  closeModal();

  const remainDays = Math.max(1, Math.ceil((endMs - now) / DAY_MS));
  const remainText = endMs - now < DAY_MS
    ? '今天即将截止'
    : `还有 <strong>${remainDays}</strong> 天截止`;
  const title = String(contest.title || contest.name || '赛事');

  const modal = document.createElement('div');
  modal.className = 'contest-deadline-remind-mask';
  modal.id = MODAL_ID;
  modal.dataset.contestId = contestId;
  modal.innerHTML = `
    <section class="contest-deadline-remind-dialog" role="dialog" aria-modal="true" aria-labelledby="contest-deadline-remind-title">
      <span class="contest-deadline-remind-deco deco-a" aria-hidden="true"></span>
      <span class="contest-deadline-remind-deco deco-b" aria-hidden="true"></span>
      <span class="contest-deadline-remind-deco deco-c" aria-hidden="true"></span>
      <button class="contest-deadline-remind-close" type="button" data-action="contest-deadline-remind-close" aria-label="关闭">${ICON_CLOSE}</button>
      <h3 class="contest-deadline-remind-title" id="contest-deadline-remind-title">赛事截止提醒</h3>
      <div class="contest-deadline-remind-box">
        <p class="contest-deadline-remind-box-label">${ICON_NOTICE}<span>关键时间点提示</span></p>
        <p class="contest-deadline-remind-box-main">${remainText}</p>
        <div class="contest-deadline-remind-box-row">
          <span>赛事：${escapeHtml(title)}</span>
          <span>截止时间：${escapeHtml(fmtDateTime(endTime))}</span>
        </div>
      </div>
      <p class="contest-deadline-remind-body">比赛临近截止，请合理安排时间，尽早完成答题与提交。</p>
      <div class="contest-deadline-remind-actions">
        <span class="contest-deadline-remind-actions-side" aria-hidden="true"></span>
        <button class="contest-deadline-remind-btn primary" type="button" data-action="contest-deadline-remind-close">我知道啦</button>
        <label class="contest-deadline-remind-check">
          <input type="checkbox" id="${TODAY_CHECK_ID}" />
          <span>今天内不再提醒</span>
        </label>
      </div>
    </section>`;

  markShownThisSession(contestId);
  document.body.appendChild(modal);
  document.addEventListener('keydown', onEscKey);

  modal.addEventListener('click', (event) => {
    if (event.target === modal) closeModal(); // 点遮罩关闭
  });
  modal.querySelectorAll('[data-action="contest-deadline-remind-close"]').forEach((button) => {
    button.addEventListener('click', () => closeModal());
  });
}
