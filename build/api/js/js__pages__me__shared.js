export function createMeSharedTools(deps) {
  const {
    app,
    state,
    navTo,
    compact,
    hashPath,
    escapeHtml,
    groupMembership,
    apiPath,
    api
  } = deps;

async function listMyGroups() {
  const groups = await api('/api/groups').catch(() => []);
  return groups.filter((group) => !group?.is_public && groupMembership(group, state.user?._id));
}

function messageActionLabel(action) {
  const key = String(action || '').toLowerCase();
  if (key === 'accept' || key === 'approve') return '同意';
  if (key === 'reject') return '拒绝';
  if (key === 'read') return '标记已读';
  return action;
}

function messageStatusMeta(msg) {
  const status = String(msg?.status || '').toLowerCase();
  const hasActions = Array.isArray(msg?.actions) && msg.actions.length > 0;
  if ((status === 'unread' || status === 'read') && hasActions) {
    return { text: '待审核', pill: 'warning' };
  }
  if (status === 'accepted') return { text: '已同意', pill: 'success' };
  if (status === 'rejected') return { text: '已拒绝', pill: 'danger' };
  if (status === 'expired') return { text: '已过期', pill: 'ghost' };
  if (status === 'read') return { text: '已读', pill: 'ghost' };
  if (status === 'unread') return { text: '未读', pill: 'warning' };
  return { text: status || '-', pill: 'ghost' };
}

function pendingMessageActions(msg) {
  const status = String(msg?.status || '').toLowerCase();
  if (['accepted', 'rejected', 'expired'].includes(status)) return [];
  return Array.isArray(msg?.actions) ? msg.actions : [];
}

function canHandleMessage(msg) {
  return pendingMessageActions(msg).length > 0;
}

// 评审 U26：五个子页都会拉 /api/me/overview（名片/统计/热力图），快速切页签会重复请求。
// 这里做「短 TTL（3s）+ in-flight 合并」的共享取数层；资料保存后调用 invalidate 立即刷新。
// 返回结构与 settle 一致：{ ok, data }。
const OVERVIEW_TTL_MS = 3000;
let overviewCache = null; // { uid, at, result }  —— 仅缓存成功结果
let overviewInFlight = null;
let overviewGeneration = 0;

async function getMeOverview() {
  // 按当前登录用户隔离，避免切换/登出账号后命中上一个用户的缓存（隐私）
  const uid = String(state?.user?._id || '');
  const now = Date.now();
  if (overviewCache && overviewCache.uid === uid && now - overviewCache.at < OVERVIEW_TTL_MS) return overviewCache.result;
  if (overviewInFlight && overviewInFlight.uid === uid) return overviewInFlight.promise;
  const gen = overviewGeneration;
  const promise = (async () => {
    let result;
    try {
      const data = await api('/api/me/overview');
      result = { ok: true, data };
      // 评审 V1：只缓存成功结果，失败不缓存——否则「重试」在 3s 内会命中旧的失败态
      // 评审 V2b：带回写代次校验——保存资料触发 invalidate 后，在途旧请求不得回写缓存
      if (gen === overviewGeneration && data?.stats && data?.heatmap && data.stats.contestCount != null) overviewCache = { uid, at: Date.now(), result };
    } catch (error) {
      result = { ok: false, data: null };
    }
    return result;
  })();
  overviewInFlight = { uid, promise };
  try {
    return await promise;
  } finally {
    if (overviewInFlight && overviewInFlight.promise === promise) overviewInFlight = null;
  }
}

function invalidateMeOverview() {
  // 评审 V2b：版本代次自增，令在途请求的旧结果作废、不回写
  overviewGeneration += 1;
  overviewCache = null;
}


function authShell(contentHtml) {
  return `<div class="page auth-page">${contentHtml}</div>`;
}

function bindAuthClose() {
  const closeBtn = app.querySelector('[data-action="auth-close"]');
  if (!closeBtn) return;
  closeBtn.addEventListener('click', () => {
    navTo('/home');
  });
}

function buildOAuthAuthorizeUrl(provider = 'gitcode', scene = 'login', options = {}) {
  const params = new URLSearchParams(
    compact({
      scene,
      userId: scene === 'bind' ? options.userId : undefined,
      returnUrl: scene === 'bind' ? options.returnUrl : undefined
    })
  );
  return `${apiPath(`/api/users/oauth/${provider}/authorize`)}?${params.toString()}`;
}

function buildGitCodeOAuthAuthorizeUrl(scene = 'login', options = {}) {
  return buildOAuthAuthorizeUrl('gitcode', scene, options);
}

function buildHuaweiOAuthAuthorizeUrl(scene = 'login', options = {}) {
  return buildOAuthAuthorizeUrl('huawei', scene, options);
}

function startGitCodeOAuthFlow(scene = 'login', options = {}) {
  const url = buildGitCodeOAuthAuthorizeUrl(scene, options);
  window.location.assign(url);
}

function startHuaweiOAuthFlow(scene = 'login', options = {}) {
  const url = buildHuaweiOAuthAuthorizeUrl(scene, options);
  window.location.assign(url);
}

  return {
    listMyGroups,
    getMeOverview,
    invalidateMeOverview,
    messageActionLabel,
    messageStatusMeta,
    pendingMessageActions,
    canHandleMessage,
    authShell,
    bindAuthClose,
    buildOAuthAuthorizeUrl,
    buildGitCodeOAuthAuthorizeUrl,
    buildHuaweiOAuthAuthorizeUrl,
    startGitCodeOAuthFlow,
    startHuaweiOAuthFlow
  };
}
