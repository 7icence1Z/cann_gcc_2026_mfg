export function createServiceTools(deps) {
  const {
    app,
    toastRoot,
    ASSET,
    state,
    PROBLEM_TEMPLATE_OPTIONS,
    normalizeProblemMetaValue,
    problemMetaLabel,
    resolveProblemTemplateValue,
    resolveProblemBaselineEnabled,
    renderProblemMetaSelectOptions,
    renderProblemMetaTags,
    renderProblemListMetaTags,
    renderProblemListTitle,
    DEFAULT_CODE_FILE_TABS,
    camelToSnake,
    extractOpNameFromCodeFiles,
    buildMsopgenCodeFileTabs,
    normalizeDateInputValue,
    bindFixedDateInputs,
    apiPath,
    normalizePath,
    compact,
    normToken,
    rawToken,
    strictTokenCandidates,
    tokenCandidates,
    tokenMatchesEntity,
    tokenMatchesEntityStrict,
    strictSearchNormalize,
    strictSearchMatch,
    strictSearchMatchAny,
    problemSortLabel,
    sortProblemsLexicographically,
    preferredToken,
    contestObjectIdOf,
    preferredProblemToken,
    pathSeg,
    groupFromId,
    clearGroupCache,
    contestFromId,
    contestGroupId,
    isPublicGroupRef,
    groupPath,
    contestPath,
    contestPathWithTab,
    problemPath,
    problemSubmissionPath,
    groupContestScopedPath,
    groupProblemScopedPath,
    groupProblemSubmissionScopedPath,
    groupAdminPath,
    groupAdminContestPath,
    adminOpenProblemsPath,
    adminOpenContestsPath,
    adminOpenContestPath,
    hashPath,
    isReservedTopSegment,
    escapeHtml,
    fmtDate,
    normalizeScore,
    fmtScore,
    toLocalDateInput,
    saveUser,
    loadUser,
    clearUser,
    topActive,
    pagination,
    toDateTimeLocalInput,
    parseDateTimeLocal,
    fmtPercent,
    fmtOutputErrorRatio,
    groupMembership,
    groupPrivilegeLabel,
    isGroupManagerLocal,
    isWebsiteAdminLocal,
    isGroupAdminLocal,
    boolText,
    normalizeObjectIdToken,
    ensureCurrentUserObjectId,
    contestCreatorId,
    contestCreatorLabel,
    slugify,
    normalizeLinkPrefix,
    normalizeLinkTokenInput,
    isValidUrlToken,
    isValidGroupUrlToken,
    pickFile
  } = deps;

// 列表项缺 scoring_rules_content（列表接口剥离）。若缓存里已有补拉完整的对象，
// 只把列表态最新字段合并进去，不回退覆盖成缺键的部分对象——否则每次列表刷新
// 都会让后续详情访问再补拉一次（列表→详情导航每次多付一次详情请求）。
function upsertListContestCache(key, contest) {
  if (!key) return;
  const existing = state.contestCache.get(key);
  if (existing && 'scoring_rules_content' in existing) {
    Object.assign(existing, contest);
    // [评审 A-P3-14] 原 __partial 清理分支已删除：__partial 只会被设置在缺
    // scoring_rules_content 键的对象上（getContest 内），与本分支的键存在条件互斥，
    // 不可达。残缺对象由下方 set 整体替换自然自愈
    return;
  }
  state.contestCache.set(key, contest);
}

let authCheck = null;

function checkAuthSession() {
  const user = state.user;
  if (!user?.ID) return Promise.resolve(true);
  if (authCheck?.user === user) return authCheck.promise;

  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 5000);
  const promise = (async () => {
    let response;
    try {
      response = await fetch(apiPath(`/api/users/me/${encodeURIComponent(user.ID)}`), {
        cache: 'no-store',
        signal: controller.signal
      });
    } catch {
      return true;
    }
    if ((response.status === 401 || response.status === 403) && state.user === user) {
      clearUser();
      window.dispatchEvent(new Event('cannjudge:session-expired'));
      return false;
    }
    return true;
  })().finally(() => {
    clearTimeout(timeout);
    if (authCheck?.promise === promise) authCheck = null;
  });
  authCheck = { user, promise };
  return promise;
}

async function listGroupContests(groupId) {
  if (!groupId) return [];
  const list = await api(`/api/contests/group/${groupId}`).catch(() => []);
  if (!Array.isArray(list)) return [];
  list.forEach((contest) => {
    const cid = String(contest?._id || contest?.id || '').trim();
    if (!cid) return;
    upsertListContestCache(cid, contest);
    upsertListContestCache(preferredToken(contest), contest);
  });
  return list;
}

async function listGroupProblems(groupId, query = {}) {
  if (!groupId) return [];
  const list = await api(`/api/problems/group/${groupId}`, { query }).catch(() => []);
  return Array.isArray(list) ? list : [];
}

async function api(path, options = {}) {
  const method = options.method || 'GET';
  const query = options.query ? new URLSearchParams(compact(options.query)).toString() : '';
  const url = `${apiPath(path)}${query ? `?${query}` : ''}`;
  const init = { method, headers: {} };

  if (options.signal) init.signal = options.signal;

  if (options.formData) {
    init.body = options.formData;
  } else if (options.data !== undefined) {
    init.headers['Content-Type'] = 'application/json';
    init.body = JSON.stringify(options.data);
  }

  const response = await fetch(url, init);
  const text = await response.text();
  let body;
  try {
    body = text ? JSON.parse(text) : {};
  } catch {
    body = { message: text };
  }

  if (!response.ok) {
    if (response.status === 401 && state.user) await checkAuthSession();
    const message =
      body?.message ||
      body?.msg ||
      body?.error ||
      body?.detail ||
      body?.data?.message ||
      body?.data?.msg ||
      body?.data?.error ||
      body?.data?.detail ||
      `请求失败(${response.status})`;
    const error = new Error(String(message));
    error.status = response.status;
    error.payload = body;
    const retryAfter = Number(response.headers?.get?.('Retry-After'));
    if (response.status === 429 && Number.isFinite(retryAfter) && retryAfter > 0) {
      error.retryAfter = retryAfter;
    }
    throw error;
  }

  return body;
}

function parseDownloadFilename(disposition) {
  const raw = String(disposition || '').trim();
  if (!raw) return '';
  const utf8Match = raw.match(/filename\*\s*=\s*UTF-8''([^;]+)/i);
  if (utf8Match?.[1]) {
    try {
      return decodeURIComponent(utf8Match[1]);
    } catch {
      return utf8Match[1];
    }
  }
  const quotedMatch = raw.match(/filename\s*=\s*"([^"]+)"/i);
  if (quotedMatch?.[1]) return quotedMatch[1];
  const plainMatch = raw.match(/filename\s*=\s*([^;]+)/i);
  return plainMatch?.[1] ? plainMatch[1].trim() : '';
}

function triggerBlobDownload(blob, fileName) {
  const downloadName = String(fileName || 'download.zip').trim() || 'download.zip';
  const objectUrl = URL.createObjectURL(blob);
  const anchor = document.createElement('a');
  anchor.href = objectUrl;
  anchor.download = downloadName;
  document.body.appendChild(anchor);
  anchor.click();
  document.body.removeChild(anchor);
  setTimeout(() => URL.revokeObjectURL(objectUrl), 1000);
}

async function downloadApiFile(path, options = {}) {
  const method = options.method || 'GET';
  const query = options.query ? new URLSearchParams(compact(options.query)).toString() : '';
  const url = `${apiPath(path)}${query ? `?${query}` : ''}`;
  const init = { method, headers: {} };

  if (options.formData) {
    init.body = options.formData;
  } else if (options.data !== undefined) {
    init.headers['Content-Type'] = 'application/json';
    init.body = JSON.stringify(options.data);
  }

  const response = await fetch(url, init);
  if (!response.ok) {
    if (response.status === 401 && state.user) await checkAuthSession();
    const text = await response.text();
    let body;
    try {
      body = text ? JSON.parse(text) : {};
    } catch {
      body = { message: text };
    }
    const message =
      body?.message ||
      body?.msg ||
      body?.error ||
      body?.detail ||
      body?.data?.message ||
      body?.data?.msg ||
      body?.data?.error ||
      body?.data?.detail ||
      `请求失败(${response.status})`;
    const error = new Error(String(message));
    error.status = response.status;
    error.payload = body;
    throw error;
  }

  const blob = await response.blob();
  const fileName =
    options.fileName ||
    parseDownloadFilename(response.headers.get('Content-Disposition')) ||
    'download.zip';
  triggerBlobDownload(blob, fileName);
  return { fileName };
}

function extractApiErrorMessage(error, fallback = '请求失败') {
  if (!error) return fallback;
  const payload = error && typeof error === 'object' ? error.payload : null;
  const message =
    error?.message ||
    error?.msg ||
    payload?.message ||
    payload?.msg ||
    payload?.error ||
    payload?.detail ||
    payload?.data?.message ||
    payload?.data?.msg ||
    payload?.data?.error ||
    payload?.data?.detail;
  const text = String(message || '').trim();
  return text || fallback;
}

function isTimeoutLikeError(error) {
  const payload = error && typeof error === 'object' ? error.payload : null;
  const status = Number(error?.status ?? payload?.status ?? payload?.code);
  if (status === 408 || status === 504) return true;
  const text = String(
    error?.message
      || error?.msg
      || payload?.message
      || payload?.msg
      || payload?.error
      || payload?.detail
      || ''
  ).toLowerCase();
  return (
    text.includes('timeout')
    || text.includes('time-out')
    || text.includes('timed out')
    || text.includes('gateway time-out')
    || text.includes('超时')
  );
}

async function getGroup(groupId) {
  const normalizedId = String(groupId || '').trim();
  if (!/^[0-9a-fA-F]{24}$/.test(normalizedId)) {
    throw new Error('group not found');
  }
  if (state.groupCache.has(normalizedId)) {
    return state.groupCache.get(normalizedId);
  }
  let rawGroup;
  try {
    rawGroup = await api(`/api/groups/${normalizedId}`, {
      query: {}
    });
  } catch (error) {
    clearGroupCache(normalizedId);
    throw error;
  }
  const resolvedId = String(rawGroup?._id || rawGroup?.id || normalizedId).trim();
  const group = rawGroup && typeof rawGroup === 'object'
    ? { ...rawGroup, _id: resolvedId, id: resolvedId }
    : rawGroup;
  state.groupCache.set(normalizedId, group);
  state.groupCache.set(preferredToken(group), group);
  if (resolvedId && resolvedId !== normalizedId) {
    state.groupCache.set(resolvedId, group);
  }
  return group;
}

async function getContest(contestId) {
  const normalizedId = String(contestId || '').trim();
  if (state.contestCache.has(normalizedId)) {
    const cached = state.contestCache.get(normalizedId);
    // 列表接口剥离了 scoring_rules_content，列表项写入的缓存对象缺该键；
    // 缺键时强制重拉详情（详情接口保留该字段）并覆盖缓存，防止评分规则空显与编辑表单清空
    if (cached && !('scoring_rules_content' in cached)) {
      const refreshed = await fetchContestDetail(normalizedId).catch(() => null);
      if (refreshed) {
        state.contestCache.set(normalizedId, refreshed);
        const rid = String(refreshed?._id || refreshed?.id || '').trim();
        if (rid) state.contestCache.set(rid, refreshed);
        const tok = preferredToken(refreshed);
        if (tok) state.contestCache.set(tok, refreshed);
        return refreshed;
      }
      // 详情重拉失败：标记残缺缓存对象，管理端据此禁用保存（防止空值覆盖存量内容）；
      // 后续任一路径重拉成功会以完整对象覆盖缓存，标记随之自愈消失
      cached.__partial = true;
    }
    return cached;
  }
  const contest = await fetchContestDetail(normalizedId);
  if (!contest) {
    throw new Error('contest not found');
  }
  const resolvedId = String(contest?._id || contest?.id || normalizedId).trim();
  state.contestCache.set(normalizedId, contest);
  state.contestCache.set(resolvedId, contest);
  state.contestCache.set(preferredToken(contest), contest);
  return contest;
}

async function fetchContestDetail(normalizedId) {
  if (/^[0-9a-fA-F]{24}$/.test(normalizedId)) {
    return await api(`/api/contests/${normalizedId}`);
  }
  const publicGroup = state.publicGroup || (await getPublicGroupCached().catch(() => null));
  const publicGroupId = String(publicGroup?._id || publicGroup?.id || '').trim();
  return await api(`/api/contests/name/${pathSeg(normalizedId)}`, {
    query: publicGroupId ? { groupId: publicGroupId } : {}
  }).catch(async () => api(`/api/contests/name/${pathSeg(normalizedId)}`));
}

function uniqueGroupsFromCache() {
  const map = new Map();
  state.groupCache.forEach((group) => {
    const id = String(group?._id || group?.id || '');
    if (id) map.set(id, group);
  });
  return [...map.values()];
}

function uniqueContestsFromCache() {
  const map = new Map();
  state.contestCache.forEach((contest) => {
    const id = String(contest?._id || contest?.id || '');
    if (id) map.set(id, contest);
  });
  return [...map.values()];
}

async function resolveGroupByToken(groupToken) {
  const token = decodeURIComponent(String(groupToken || '')).trim();
  if (!token) return null;
  if (/^[0-9a-fA-F]{24}$/.test(token)) {
    return getGroup(token).catch(() => null);
  }
  const tokenRaw = rawToken(token);
  const tokenKey = normToken(token);
  const groupTokenMatchesStrict = (group) => rawToken(group?.name) === tokenRaw;
  const groupTokenMatchesLoose = (group) => {
    if (!tokenKey || !group || typeof group !== 'object') return false;
    const base = [group.name, group.slug, group.title]
      .filter((item) => item !== undefined && item !== null && String(item).trim() !== '')
      .map((item) => String(item).trim());
    const keys = new Set();
    base.forEach((item) => {
      keys.add(item.toLowerCase());
      const s = slugify(item);
      if (s) keys.add(s.toLowerCase());
    });
    return keys.has(tokenKey);
  };

  const cachedGroup = uniqueGroupsFromCache().find((group) =>
    groupTokenMatchesStrict(group) || groupTokenMatchesLoose(group)
  );
  if (cachedGroup) return cachedGroup;

  const exactByName = await api(`/api/groups/name/${pathSeg(token)}`, {
    query: {}
  }).catch(() => null);
  if (exactByName && typeof exactByName === 'object') {
    const gid = String(exactByName?._id || exactByName?.id || '').trim();
    if (gid) {
      state.groupCache.set(gid, exactByName);
      state.groupCache.set(preferredToken(exactByName), exactByName);
    }
    return exactByName;
  }

  const groups = await api('/api/groups').catch(() => []);
  const list = Array.isArray(groups) ? groups : [];
  list.forEach((group) => {
    const gid = String(group?._id || group?.id || '').trim();
    if (!gid) return;
    state.groupCache.set(gid, group);
    state.groupCache.set(preferredToken(group), group);
  });
  const exact = list.find((group) => groupTokenMatchesStrict(group));
  if (exact) return exact;
  const loose = list.find((group) => groupTokenMatchesLoose(group));
  if (loose) return loose;
  return null;
}

async function resolveContestByToken(groupId, contestToken) {
  const token = decodeURIComponent(String(contestToken || '')).trim();
  if (!token) return null;
  if (/^[0-9a-fA-F]{24}$/.test(token)) {
    const contest = await getContest(token).catch(() => null);
    if (!contest) return null;
    if (!groupId) return contest;
    return String(contestGroupId(contest)) === String(groupId) ? contest : null;
  }

  const cacheHitStrict = uniqueContestsFromCache().find((contest) => {
    if (String(contestGroupId(contest)) !== String(groupId)) return false;
    return tokenMatchesEntityStrict(token, contest);
  });
  // 列表缓存对象缺 scoring_rules_content（列表接口已剥离），命中后经 getContest 补拉详情
  if (cacheHitStrict) return await getContest(String(cacheHitStrict._id || cacheHitStrict.id || '')).catch(() => { cacheHitStrict.__partial = true; return cacheHitStrict; });

  const cacheHit = uniqueContestsFromCache().find((contest) => {
    if (String(contestGroupId(contest)) !== String(groupId)) return false;
    return tokenMatchesEntity(token, contest);
  });
  if (cacheHit) return await getContest(String(cacheHit._id || cacheHit.id || '')).catch(() => { cacheHit.__partial = true; return cacheHit; });

  const contests = await api(`/api/contests/group/${groupId}`).catch(() => []);
  const list = Array.isArray(contests) ? contests : [];
  list.forEach((contest) => {
    const cid = String(contest?._id || contest?.id || '').trim();
    if (!cid) return;
    upsertListContestCache(cid, contest);
    upsertListContestCache(preferredToken(contest), contest);
  });
  const exact = list.find((contest) => tokenMatchesEntityStrict(token, contest));
  if (exact) return await getContest(String(exact._id || exact.id || '')).catch(() => { exact.__partial = true; return exact; });
  const loose = list.find((contest) => tokenMatchesEntity(token, contest));
  if (loose) return await getContest(String(loose._id || loose.id || '')).catch(() => { loose.__partial = true; return loose; });
  return null;
}

async function resolveProblemByToken(contestId, problemToken) {
  const token = decodeURIComponent(String(problemToken || '')).trim();
  if (!token) return null;
  if (/^[0-9a-fA-F]{24}$/.test(token)) {
    return api(`/api/problems/${token}`, {
      query: {}
    }).catch(() => null);
  }

  // [评审 F-P3-2] userId 死参数已清理（后端只认签名 cookie）
  const list = await api(`/api/problems/contest/${contestId}`, {
    query: {}
  }).catch(() => []);
  const rows = Array.isArray(list) ? list : [];
  const byNameOrCanonical = rows.find((problem) =>
    String(problem?.canonical_name || '').trim() === token ||
    String(problem?.name || '').trim() === token
  );
  if (byNameOrCanonical) return byNameOrCanonical;
  const exact = rows.find((problem) => tokenMatchesEntityStrict(token, problem));
  if (exact) return exact;
  const matched = rows.find((problem) => tokenMatchesEntity(token, problem));
  if (matched) return matched;
  return api(`/api/problems/name/${pathSeg(token)}`, {
    query: compact({
      contestId
    })
  }).catch(() => null);
}

async function getUserByObjectId(objectId) {
  const normalizedId = normalizeObjectIdToken(objectId);
  if (!normalizedId) return null;
  if (state.user && String(state.user._id) === normalizedId) {
    return state.user;
  }
  if (state.userCache.has(normalizedId)) {
    return state.userCache.get(normalizedId);
  }
  const user = await api(`/api/users/object/${normalizedId}`);
  state.userCache.set(normalizedId, user);
  return user;
}

async function getUsersByObjectId(ids) {
  const unique = [...new Set((Array.isArray(ids) ? ids : []).map((id) => normalizeObjectIdToken(id)).filter(Boolean))];
  if (!unique.length) return new Map();
  const jobs = unique.map(async (id) => [id, await getUserByObjectId(id).catch(() => null)]);
  const result = await Promise.all(jobs);
  return new Map(result);
}

async function getPublicGroupCached(force = false) {
  if (!force && state.publicGroup) {
    return state.publicGroup;
  }
  const group = await api('/api/groups/public').catch(() => null);
  if (!group) {
    state.publicGroup = null;
    return null;
  }
  const gid = String(group?._id || group?.id || '').trim();
  if (gid) {
    state.groupCache.set(gid, group);
    state.groupCache.set(preferredToken(group), group);
  }
  state.publicGroup = group;
  return group;
}

async function listPublicGroupContests() {
  const group = await getPublicGroupCached();
  const gid = String(group?._id || group?.id || '').trim();
  if (!gid) return [];
  return listGroupContests(gid);
}

async function listAllContests() {
  const groups = await api('/api/groups').catch(() => []);
  const list = await Promise.all(
    groups.map((group) => api(`/api/contests/group/${group._id}`).catch(() => []))
  );
  const flat = list.flat();
  const dedupe = new Map();
  flat.forEach((contest) => {
    dedupe.set(String(contest._id), contest);
    upsertListContestCache(String(contest._id), contest);
    upsertListContestCache(preferredToken(contest), contest);
    if (contest?.group && (contest.group._id || contest.group.id)) {
      const gid = String(contest.group._id || contest.group.id);
      state.groupCache.set(gid, contest.group);
      state.groupCache.set(preferredToken(contest.group), contest.group);
    }
  });
  return [...dedupe.values()];
}

function detectContestStatus(contest) {
  if (!contest) return 'unknown';
  if (contest.ongoing) return 'ongoing';
  const now = Date.now();
  const start = contest.start_time ? new Date(contest.start_time).getTime() : 0;
  const end = contest.end_time ? new Date(contest.end_time).getTime() : 0;
  if (start && now < start) return 'upcoming';
  if (end && now > end) return 'ended';
  return 'active';
}

const FREEZE_DURATION_MIN = 1;
const FREEZE_DURATION_MAX = 180;

function isFinalRankingPublished(contest) {
  return contest?.competition_rules_version === 2 && contest?.contest_mode_enabled === true && Number.isFinite(new Date(contest.end_time).getTime())
    && Date.now() >= new Date(contest.end_time).getTime() - Number(contest.final_ranking_release_minutes ?? 10) * 60000;
}

function isRankingFrozen(contest) {
  if (!contest) return false;
  if (isFinalRankingPublished(contest)) return false;
  if (contest.ongoing === true) return false;
  if (contest.freeze_ranking !== true) return false;
  if (!contest.end_time) return false;
  const duration = Number(contest.freeze_duration);
  if (!Number.isFinite(duration) || duration <= 0) return false;
  const endTime = new Date(contest.end_time).getTime();
  if (!Number.isFinite(endTime)) return false;
  const freezeTime = endTime - duration * 60000;
  const now = Date.now();
  return now >= freezeTime && now < endTime;
}

// "关闭赛题排行榜"（永久封榜）：不受冻结窗口约束，自保存起持续生效直至管理员改回。
// 与后端 isRankingHidden 一致：需 freeze_ranking && freeze_hide_ranking 同时为真
function isRankingHidden(contest) {
  if (!contest) return false;
  if (isFinalRankingPublished(contest)) return false;
  if (contest.ongoing === true) return false;
  return contest.freeze_ranking === true && contest.freeze_hide_ranking === true;
}

// 题目"开始答题"按钮置灰判定（评审 B1：原内联在 problem/detail.js 闭包中零测试）。
// 与后端 problemAccess.canSubmitProblem 的判定顺序对齐（评审 U-P3-17：原链
// "赛事已结束 → 题目已结束 → 题目尚未开始 → 赛事尚未开始"与后端"比赛尚未开始 →
// 题目尚未发布 → 赛事已结束 → 题目已结束"在多条件重叠时原因文案不同）；
// 网站管理员豁免（后端 admin 分支直接放行）；题单（ongoing）内题目时间窗不生效。
// 注意与"提交开源仓"按钮语义不同（见其注释）
function problemStartDisabledMeta(contest, problem, options = {}) {
  const adminBypass = Boolean(options.isWebsiteAdmin);
  const contestEndTime = contest?.end_time ? new Date(contest.end_time).getTime() : NaN;
  const problemEndTime = problem?.end_time ? new Date(problem.end_time).getTime() : NaN;
  const problemStartTime = problem?.start_time ? new Date(problem.start_time).getTime() : NaN;
  const isContestEnded = !contest?.ongoing && !adminBypass
    && Number.isFinite(contestEndTime) && Date.now() >= contestEndTime;
  const isProblemEnded = !contest?.ongoing && !adminBypass
    && Number.isFinite(problemEndTime) && Date.now() >= problemEndTime;
  const isProblemUpcoming = !contest?.ongoing && !adminBypass
    && Number.isFinite(problemStartTime) && Date.now() < problemStartTime;
  const contestStartTime = contest?.start_time ? new Date(contest.start_time).getTime() : NaN;
  const isContestUpcoming = !contest?.ongoing && !adminBypass
    && Number.isFinite(contestStartTime) && Date.now() < contestStartTime;
  // [评审 U-P3-17] 顺序与后端对齐：赛事未开始最先判（后端 isContestStarted 在
  // problemAccess 中先于发布/结束判定）
  if (isContestUpcoming) return { disabled: true, title: '赛事尚未开始' };
  if (isContestEnded) return { disabled: true, title: '赛事已结束' };
  if (isProblemUpcoming) return { disabled: true, title: '题目尚未开始' };
  if (isProblemEnded) return { disabled: true, title: '题目已结束' };
  return { disabled: false, title: '' };
}

// 封榜/关闭排行榜的"当前查看者是否被遮蔽"判定（评审 B1：原三页各自内联组合豁免，
// 口径曾漂移——group.js 漏 contest_admin 即源于此）。canModerate/isGroupManager/
// isWebsiteAdmin 任一命中即豁免（与后端 getRankingAccessStatus 的 noRole 语义对齐）
function rankingViewMaskStatus(contest, options = {}) {
  const exempt = Boolean(options.canModerate) || Boolean(options.isGroupManager) || Boolean(options.isWebsiteAdmin);
  return {
    frozen: isRankingFrozen(contest) && !exempt,
    hidden: isRankingHidden(contest) && !exempt
  };
}

// 题目状态：进行中 → 即将开始 → 已结束；未设时间的题目视为进行中
// （与后端 isProblemReleased 语义一致：无 start_time=始终开放，无 end_time=永不结束）。
// 传入 contest 时纳入赛事维度（与后端 canSubmitCodeProblem 对齐）：
// 题单（ongoing）内题目时间窗不生效；赛事已结束时统一显示"已结束"
function problemStatusMeta(problem, contest) {
  const now = Date.now();
  if (contest && contest.ongoing !== true) {
    const contestEnd = contest.end_time ? new Date(contest.end_time).getTime() : NaN;
    if (Number.isFinite(contestEnd) && now >= contestEnd) {
      return { key: 'ended', rank: 2, text: '已结束' };
    }
    // [评审 U-P3-15] 赛事未开始：与 problemStartDisabledMeta 的 upcoming 口径对齐——
    // 此前无独立时间的题目显示"进行中"，与同页置灰的"开始答题"按钮（提示"赛事尚未
    // 开始"）矛盾
    const contestStart = contest.start_time ? new Date(contest.start_time).getTime() : NaN;
    if (Number.isFinite(contestStart) && now < contestStart) {
      return { key: 'upcoming', rank: 1, text: '即将开始' };
    }
  }
  const start = problem?.start_time ? new Date(problem.start_time).getTime() : NaN;
  const end = problem?.end_time ? new Date(problem.end_time).getTime() : NaN;
  // 题单（ongoing）内题目时间窗不生效（后端允许继续提交）
  if (contest && contest.ongoing === true) {
    return { key: 'active', rank: 0, text: '进行中' };
  }
  if (Number.isFinite(start) && now < start) {
    return { key: 'upcoming', rank: 1, text: '即将开始' };
  }
  if (Number.isFinite(end) && now >= end) {
    return { key: 'ended', rank: 2, text: '已结束' };
  }
  return { key: 'active', rank: 0, text: '进行中' };
}

// ICT 大赛赛段标签（与后端 domain/TeamCompetition.ts ICT_COMPETITION_STAGES 对应，
// 修改赛段时前后端需同步）
const ICT_COMPETITION_STAGE_LABELS = {
  CODE_016: '资格赛',
  CODE_017: '决赛',
  CODE_018: '全球总决赛'
};

function ictCompetitionStageLabel(stage) {
  return ICT_COMPETITION_STAGE_LABELS[String(stage || '')] || '';
}

// GitCode 队伍赛赛段标签（与后端 domain/TeamCompetition.ts GITCODE_COMPETITION_STAGE_VALUES 对应，
// 整数序号字符串 "0"/"1"/"2"，修改赛段时前后端需同步）。
// [评审结论·第五轮 P3 裁定保留] 后端内部称"赛段"（本系统配置项），GitCode 官方
// 平台与接口文档称"赛程"——同一概念的内部名与外部官方名。前端标签沿用"赛程 N"
// 与平台侧一致；后端错误文案"清除赛段选择（不限赛程）"同时桥接两者。
// 有意混用，非笔误，勿"统一"。
const GITCODE_COMPETITION_STAGE_LABELS = {
  '0': '赛程 1',
  '1': '赛程 2',
  '2': '赛程 3'
};

function gitcodeCompetitionStageLabel(stage) {
  return GITCODE_COMPETITION_STAGE_LABELS[String(stage || '')] || '';
}

function contestProblemMetricLabel(contest, summary, options = {}) {
  const canPreviewBeforeStart = Boolean(options.canPreviewBeforeStart);
  const status = detectContestStatus(contest);
  if (status === 'upcoming' && !canPreviewBeforeStart) {
    return '比赛未开始';
  }
  const problemCount = Number(summary?.problemCount ?? contest?.problemCount ?? contest?.problems?.length ?? 0) || 0;
  return `${problemCount} 题`;
}

// 队伍名单是否已冻结（前端唯一判定入口，与后端 domain isTeamRosterFrozen 语义对齐：
// 外部队伍赛且报名结束时间已过；冻结后刷新按钮隐藏、同步按钮出现）
function isContestSignupEnded(contest) {
  if (!contest) return false;
  const organizationMode = String(contest.organization_mode || '').trim();
  const isExternalTeam = organizationMode === 'huawei_team' || organizationMode === 'gitcode_team';
  if (!isExternalTeam) return false;
  const signupEndMs = contest.signup_end_time ? new Date(contest.signup_end_time).getTime() : NaN;
  return Number.isFinite(signupEndMs) && Date.now() >= signupEndMs;
}

function contestSignupButtonMeta(contest, context = {}) {
  if (contest?.signup_required === true && contest.signup_mode === 'internal_form') {
    const query = ['groups', 'contests', 'problems'].includes(context.from) ? { from: context.from } : {};
    return { visible: true, mode: 'internal_form', label: '报名／我的报名', url: hashPath(`/contest/${contest._id}/registration`, query) };
  }
  if (!contest || contest.ongoing || contest.signup_required !== true || detectContestStatus(contest) === 'ended') {
    return { visible: false };
  }
  const organizationMode = String(contest.organization_mode || '').trim();
  const isExternalTeam = organizationMode === 'huawei_team' || organizationMode === 'gitcode_team';
  // 报名结束时间已过：队伍名单冻结，不再提供刷新入口
  const signupEnded = isContestSignupEnded(contest);
  if (isExternalTeam && contest.signup_status?.signed_up === true) {
    return { visible: true, mode: 'registered', label: '已报名', refreshable: !signupEnded };
  }
  // 未报名且报名已截止：展示不可点的截止态，避免学生走完外部流程却无法答题、
  // 直到提交时才收到"未报名"类报错（与名单冻结语义一致）
  if (signupEnded) {
    return { visible: true, mode: 'signup_closed', label: '报名已截止' };
  }
  const mode = String(contest.signup_mode || 'internal_info').trim().toLowerCase();
  const url = String(contest.signup_url || '').trim();
  if (mode === 'external_link' && /^https?:\/\/\S+$/i.test(url)) {
    return { visible: true, mode: 'external_link', label: '报名', url, refreshable: isExternalTeam };
  }
  return {
    visible: true,
    mode: 'internal_info',
    label: '请填写报名信息',
    refreshable: isExternalTeam
  };
}

function renderContestSignupButton(signupButton, escape) {
  if (signupButton.mode === 'internal_form') return `<a class="btn primary small" href="${escape(signupButton.url)}">${escape(signupButton.label)}</a>`;
  if (signupButton.mode === 'registered') {
    return '<button class="btn primary small" type="button" disabled>已报名</button>';
  }
  if (signupButton.mode === 'signup_closed') {
    // [评审 U-P3-6] disabled 按钮不可聚焦——title 与 aria-label 对键盘/读屏用户同样
    // 不可达（原注释自相矛盾）。原因说明改为按钮旁的可见文本（页面内容对 AT 天然可达）
    return '<button class="btn small" type="button" disabled>报名已截止</button> <span class="form-hint is-form-hint-tertiary">名单已冻结</span>';
  }
  if (signupButton.mode === 'external_link') {
    return `<a class="btn primary small" href="${escape(signupButton.url)}">报名</a>`;
  }
  return `<button class="btn primary small" type="button" data-action="contest-signup-info">${escape(signupButton.label || '请填写报名信息')}</button>`;
}

function applySignupRefresh(contest, refreshResult) {
  return {
    ...contest,
    signup_status: {
      signed_up: refreshResult?.signed_up === true,
      ...(refreshResult?.team_name && { team_name: refreshResult.team_name })
    }
  };
}

  const contestStatsCache = new Map();
  const CONTEST_STATS_TTL = 30000;

  async function getContestStats(contestId, group, defaultValue = []) {
    const key = `${contestId}:${group || 'all'}`;
    // 排名类数据（group 为空）不走缓存（评审清单 6）：封榜开启瞬间，已缓存的
    // 真实排名最长仍会展示 30s（TTL 窗口）——排名页直连后端由服务端门禁即时屏蔽。
    // summary/problem 计数类保持缓存（高频卡片消费；封榜期间计数为快照值，本身恒定，
    // 缓存不放大误差——评审 F-P3-3：原注释"本就真实下发"已随方案b 快照落地失实）
    if (!group) {
      return await api(`/api/submissions/contest/${contestId}/stats`).catch(() => defaultValue);
    }
    const cached = contestStatsCache.get(key);
    if (cached && Date.now() - cached.ts < CONTEST_STATS_TTL) {
      return cached.data;
    }
    let data;
    try {
      data = await api(`/api/submissions/contest/${contestId}/stats`, { query: { group } });
    } catch {
      // 失败不写缓存：否则会把失败态缓存 30s，导致首页误显示「0 人参赛」
      return defaultValue;
    }
    contestStatsCache.set(key, { data, ts: Date.now() });
    return data;
  }

  function clearContestStatsCache(contestId) {
    const prefix = `${contestId}:`;
    contestStatsCache.forEach((_, key) => {
      if (key.startsWith(prefix)) {
        contestStatsCache.delete(key);
      }
    });
  }

  return {
    listGroupContests,
    listGroupProblems,
    api,
    checkAuthSession,
    parseDownloadFilename,
    triggerBlobDownload,
    downloadApiFile,
    extractApiErrorMessage,
    isTimeoutLikeError,
    getGroup,
    getContest,
    getContestStats,
    clearContestStatsCache,
    uniqueGroupsFromCache,
    uniqueContestsFromCache,
    resolveGroupByToken,
    resolveContestByToken,
    resolveProblemByToken,
    getUserByObjectId,
    getUsersByObjectId,
    getPublicGroupCached,
    listPublicGroupContests,
    listAllContests,
    detectContestStatus,
    isRankingFrozen,
    isRankingHidden,
    problemStartDisabledMeta,
    rankingViewMaskStatus,
    problemStatusMeta,
    ICT_COMPETITION_STAGE_LABELS,
    GITCODE_COMPETITION_STAGE_LABELS,
    gitcodeCompetitionStageLabel,
    ictCompetitionStageLabel,
    FREEZE_DURATION_MIN,
    FREEZE_DURATION_MAX,
    contestProblemMetricLabel,
    contestSignupButtonMeta,
    isContestSignupEnded,
    applySignupRefresh,
    renderContestSignupButton
  };
}
