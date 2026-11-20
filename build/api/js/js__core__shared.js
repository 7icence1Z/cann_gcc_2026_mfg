/**
 * [组内昵称] 榜单身份展示回退链：组内昵称 → 平台昵称 → 邮箱 → '-'
 * 全站消费统一走此函数（榜单/提交列表/提交详情/封禁标签等），改回退规则只需改这一处
 */
export function rankIdentity(user) {
  return user?.group_nickname || user?.nickname || user?.email || '-';
}

/**
 * [展示共享] 榜单身份单元格：截断 + title 悬浮（200px ellipsis，见 open-problem.css）。
 * 原定义在 problem/detail.js 被四个页面跨页导入——下沉到 core 层与 rankIdentity 同点。
 */
export function renderRankIdentityCell(value, escapeHtml, className = 'open-problem-rank-identity') {
  const esc = escapeHtml || ((v) => String(v ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c])));
  const text = String(value ?? '').trim() || '-';
  return `<span class="${className}" title="${esc(text)}">${esc(text)}</span>`;
}

/**
 * [唯一管理员保护·共享文案] 与后端 soleAdminBlockedMessage 逐字一致的双变体提示。
 * 前端两处入口（小组概览页/我的小组页）统一走此函数——此前三处逐字手工复制，
 * 仅靠注释约束同步，属易漂变的手工契约。修改时须与后端同步。
 */
export function soleAdminBlockedHint(memberCount) {
  return memberCount <= 1
    ? '小组仅剩唯一管理员一名成员，无法移除或移交。请先邀请一名成员并移交管理员权限，或申请关闭小组'
    : '无法操作唯一管理员，请先在成员管理中移交管理员权限';
}

export function createCoreShared() {
const app = document.getElementById('app');
const toastRoot = document.getElementById('toast-root');

function normalizeRawPath(path) {
  const text = String(path || '/');
  if (!text.startsWith('/')) {
    return `/${text}`.replace(/\/+$/, '') || '/';
  }
  return text.replace(/\/+$/, '') || '/';
}

const APP_BASE_PATH = (() => {
  const configured = String(window.__CANNJUDGE_BASE_PATH || '').trim();
  const base = normalizeRawPath(configured);
  return base === '/' ? '' : base;
})();

function stripAppBasePath(path) {
  const normalized = normalizeRawPath(path);
  if (!APP_BASE_PATH) return normalized;
  if (normalized === APP_BASE_PATH) return '/';
  if (normalized.startsWith(`${APP_BASE_PATH}/`)) {
    return normalizeRawPath(normalized.slice(APP_BASE_PATH.length) || '/');
  }
  return normalized;
}

function withAppBasePath(path) {
  const normalized = normalizeRawPath(path);
  if (!APP_BASE_PATH) return normalized;
  if (normalized === APP_BASE_PATH || normalized.startsWith(`${APP_BASE_PATH}/`)) return normalized;
  if (normalized === '/') return APP_BASE_PATH;
  return `${APP_BASE_PATH}${normalized}`;
}

function assetPath(path) {
  return withAppBasePath(path);
}

function apiPath(path) {
  return withAppBasePath(path);
}

const ASSET = {
  avatarA: assetPath('/data/exports/1740017462433@1x.png'),
  avatarB: assetPath('/data/exports/1740018620798@1x.png'),
  avatarC: assetPath('/data/exports/1740022162739@1x.png'),
  heroA: assetPath('/data/exports/1740042504819@1x.png')
};

const state = {
  user: loadUser(),
  routeToken: 0,
  userCache: new Map(),
  groupCache: new Map(),
  contestCache: new Map(),
  publicGroup: null,
  problemContextCache: new Map(),
  submissionContextCache: new Map()
};

const PROBLEM_TEMPLATE_OPTIONS = [
  { value: 'custom_template', label: '自定义算子工程' },
  { value: 'gitcode_template_noopapi', label: '开源仓算子工程（无opapi）' },
  { value: 'gitcode_template_opapi', label: '开源仓算子工程（可编辑opapi）' },
  { value: 'hccl', label: 'HCCL算子工程' },
  { value: 'npu_kernel_dev', label: '算子核函数工程(beta)' },
  { value: 'npu_kirin_op', label: '麒麟算子工程' },
  { value: 'theory_question', label: '理论题试卷' }
];

const PROBLEM_KERNEL_PATTERN_OPTIONS = [
  { value: 'vector', label: 'vector' },
  { value: 'cube', label: 'cube' },
  { value: 'fused', label: 'fused' },
  { value: 'elementwise', label: 'elementwise' },
  { value: 'minimal', label: 'minimal' },
  { value: 'matrix', label: 'matrix' }
];

const PROBLEM_MIX_RATIO_OPTIONS = [
  { value: '1,0', label: '1,0' },
  { value: '0,1', label: '0,1' },
  { value: '1,1', label: '1,1' },
  { value: '1,2', label: '1,2' }
];

const PROBLEM_CANN_VERSION_OPTIONS = [
  { value: '9.0.0', label: '9.0.0' },
  { value: '9.1.0', label: '9.1.0' }
];

// 麒麟算子工程的 DDK 版本归一为 cann_version 承载（6.x 家族）
const PROBLEM_KIRIN_CANN_VERSION_OPTIONS = [
  { value: '6.1.1.0', label: '6.1.1.0' }
];

const PROBLEM_SOC_VERSION_OPTIONS = [
  { value: 'kirin9030', label: 'Kirin 9030' }
];

const PROBLEM_ITERATIONS_MIN = 1;
const PROBLEM_ITERATIONS_MAX = 20;
const PROBLEM_ITERATIONS_DEFAULT = 5;

function shouldShowIterations(codeTemplate, cannVersion) {
  if (codeTemplate === 'hccl') return false;
  if (codeTemplate === 'npu_kirin_op') return false;
  const major = parseInt(String(cannVersion).split('.')[0], 10);
  return isFinite(major) && major >= 9;
}

function normalizeProblemMetaValue(options, value) {
  const raw = String(value ?? '').trim();
  if (!raw) return options[0]?.value || '';
  const matched = options.find((item) => item.value === raw || item.label === raw);
  return matched ? matched.value : raw;
}

function problemMetaLabel(options, value) {
  const normalized = normalizeProblemMetaValue(options, value);
  return options.find((item) => item.value === normalized)?.label || normalized;
}

function resolveProblemTemplateValue(problem) {
  return normalizeProblemMetaValue(
    PROBLEM_TEMPLATE_OPTIONS,
    problem?.code_template || problem?.codeTemplate || problem?.template_type || problem?.templateType || problem?.template
  );
}

function resolveProblemCannVersionValue(problem) {
  return normalizeProblemMetaValue(
    PROBLEM_CANN_VERSION_OPTIONS,
    problem?.cann_version || problem?.cannVersion
  );
}

// 新建题/新版本只提供 9.x；编辑时若题目当前版本不在列表（如历史 8.5.0），动态并入并选中，避免静默升级
// 麒麟题（npu_kirin_op）的 cann_version 即 DDK 版本（6.x 家族），创建仅 6.1.1.0，编辑时动态并入存量值
function problemCannVersionOptionsFor(problem) {
  const current = resolveProblemCannVersionValue(problem);
  const isKirin = resolveProblemTemplateValue(problem) === 'npu_kirin_op';
  if (isKirin) {
    if (current && current !== '6.1.1.0' && !PROBLEM_KIRIN_CANN_VERSION_OPTIONS.some((item) => item.value === current)) {
      return [{ value: current, label: current }, ...PROBLEM_KIRIN_CANN_VERSION_OPTIONS];
    }
    return PROBLEM_KIRIN_CANN_VERSION_OPTIONS;
  }
  if (current && !PROBLEM_CANN_VERSION_OPTIONS.some((item) => item.value === current)) {
    return [{ value: current, label: current }, ...PROBLEM_CANN_VERSION_OPTIONS];
  }
  return PROBLEM_CANN_VERSION_OPTIONS;
}

function problemTemplateTagLabel(value) {
  const normalized = normalizeProblemMetaValue(PROBLEM_TEMPLATE_OPTIONS, value);
  if (normalized === 'hccl') return 'HCCL算子工程';
  if (normalized === 'npu_kernel_dev') return '算子核函数工程(beta)';
  if (normalized === 'npu_kirin_op') return '麒麟算子工程';
  if (normalized === 'theory_question') return '理论题试卷';
  return normalized.startsWith('gitcode_template') ? '开源仓算子工程' : '自定义算子工程';
}

function resolveProblemBaselineEnabled(problem) {
  const raw =
    problem?.use_baseline
    ?? problem?.useBaseline
    ?? problem?.enable_baseline
    ?? problem?.enableBaseline;
  if (typeof raw === 'string') {
    return ['1', 'true', 'yes', 'on'].includes(raw.trim().toLowerCase());
  }
  return Boolean(raw);
}

function renderProblemMetaSelectOptions(options, selectedValue) {
  const normalized = normalizeProblemMetaValue(options, selectedValue);
  return options
    .map(
      (item) =>
        `<option value="${escapeHtml(item.value)}" ${item.value === normalized ? 'selected' : ''} ${item.disabled ? 'disabled' : ''}>${escapeHtml(item.label)}</option>`
    )
    .join('');
}

function renderProblemMetaTags(problem) {
  const templateLabel = problemTemplateTagLabel(resolveProblemTemplateValue(problem));
  const socTag = resolveProblemTemplateValue(problem) === 'npu_kirin_op'
    ? `<span class="open-problem-tag">SOC版本：${escapeHtml(problemMetaLabel(PROBLEM_SOC_VERSION_OPTIONS, problem?.soc_version || 'kirin9030'))}</span>`
    : '';
  const customTags = Array.isArray(problem?.tags) ? problem.tags : [];
  return `<div class="open-problem-tag-list">
    ${socTag}
    <span class="open-problem-tag">${escapeHtml(templateLabel)}</span>
    ${customTags.map((tag) => `<span class="open-problem-tag">${escapeHtml(tag)}</span>`).join('')}
  </div>`;
}

function renderProblemListMetaTags(problem) {
  const templateLabel = problemTemplateTagLabel(resolveProblemTemplateValue(problem));
  const socTag = resolveProblemTemplateValue(problem) === 'npu_kirin_op'
    ? `<span class="problem-list-meta-tag">SOC版本：${escapeHtml(problemMetaLabel(PROBLEM_SOC_VERSION_OPTIONS, problem?.soc_version || 'kirin9030'))}</span>`
    : '';
  const customTags = Array.isArray(problem?.tags) ? problem.tags : [];
  return `<div class="problem-list-meta-tags">
    ${socTag}
    <span class="problem-list-meta-tag">${escapeHtml(templateLabel)}</span>
    ${customTags.map((tag) => `<span class="problem-list-meta-tag">${escapeHtml(tag)}</span>`).join('')}
  </div>`;
}

function renderProblemListTitle(problem, href = '') {
  const titleText = escapeHtml(problem?.title || problem?.name || '-');
  const titleNode = href
    ? `<a class="problem-list-title-link" href="${escapeHtml(href)}"><span>${titleText}</span></a>`
    : `<span class="problem-list-title-text">${titleText}</span>`;
  return `<div class="problem-list-title-stack">
    ${titleNode}
    ${renderProblemListMetaTags(problem)}
  </div>`;
}

const DEFAULT_CODE_FILE_TABS = [
  { key: 'tiling_h', label: 'tiling.h' },
  { key: 'host_cpp', label: 'host.cpp' },
  { key: 'kernel_cpp', label: 'kernel.cpp' },
  { key: 'tiling_key_h', label: 'tiling_key.h' }
];

function camelToSnake(value) {
  const normalized = String(value ?? '')
    .trim()
    .replace(/[-\s]+/g, '_');
  if (!normalized) return '';
  return normalized
    .replace(/([A-Z]+)([A-Z][a-z])/g, '$1_$2')
    .replace(/([a-z0-9])([A-Z])/g, '$1_$2')
    .replace(/_+/g, '_')
    .replace(/^_+|_+$/g, '')
    .toLowerCase();
}

function extractOpNameFromCodeFiles(files) {
  const directCandidates = [
    files?.op_name,
    files?.opName,
    files?.operator_name,
    files?.operatorName
  ]
    .map((item) => String(item ?? '').trim())
    .filter(Boolean);

  for (const candidate of directCandidates) {
    if (/^[A-Za-z_][A-Za-z0-9_]*$/.test(candidate)) {
      return candidate;
    }
  }

  const contents = [
    files?.tiling_h,
    files?.host_cpp,
    files?.kernel_cpp,
    files?.tiling_key_h,
    files?.tiling,
    files?.host,
    files?.kernel,
    files?.tilingKey
  ]
    .map((item) => String(item ?? ''))
    .filter((item) => item.trim());

  const patterns = [
    /struct\s+([A-Za-z_][A-Za-z0-9_]*)TilingData\b/,
    /static\s+([A-Za-z_][A-Za-z0-9_]*)TilingData\s+tiling\b/,
    /class\s+Kernel([A-Za-z_][A-Za-z0-9_]*)\b/,
    /aclnn([A-Za-z_][A-Za-z0-9_]*)GetWorkspaceSize\b/
  ];

  for (const content of contents) {
    for (const pattern of patterns) {
      const matched = content.match(pattern);
      if (matched?.[1]) {
        return matched[1];
      }
    }
  }

  return '';
}

function buildMsopgenCodeFileTabs(files) {
  const opNameSnake = camelToSnake(extractOpNameFromCodeFiles(files));
  if (!opNameSnake) {
    return DEFAULT_CODE_FILE_TABS;
  }
  return [
    { key: 'tiling_h', label: `op_kernel/${opNameSnake}_tiling.h` },
    { key: 'host_cpp', label: `op_host/${opNameSnake}.cpp` },
    { key: 'kernel_cpp', label: `op_kernel/${opNameSnake}.cpp` },
    { key: 'tiling_key_h', label: `op_kernel/tiling_key_${opNameSnake}.h` }
  ];
}

function normalizeDateInputValue(value) {
  const text = String(value ?? '').trim();
  if (!text) return '';
  const matched =
    text.match(/^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})$/)
    || text.match(/^(\d{4})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日?$/);
  if (!matched) return text;
  const year = Number(matched[1]);
  const month = Number(matched[2]);
  const day = Number(matched[3]);
  const date = new Date(year, month - 1, day);
  if (
    Number.isNaN(date.getTime())
    || date.getFullYear() !== year
    || date.getMonth() + 1 !== month
    || date.getDate() !== day
  ) {
    return text;
  }
  return `${year}-${String(month).padStart(2, '0')}-${String(day).padStart(2, '0')}`;
}

function bindFixedDateInputs(root = app) {
  root.querySelectorAll('input[type="date"]').forEach((input) => {
    if (input.dataset.dateFixedBound === '1') return;
    input.dataset.dateFixedBound = '1';
    const wrapper = document.createElement('span');
    const computed = window.getComputedStyle(input);
    const computedWidth = computed.width && computed.width !== 'auto' ? computed.width : '';
    const computedHeight = computed.height && computed.height !== 'auto' ? computed.height : '';
    const measuredWidth = Math.round(input.getBoundingClientRect().width || input.offsetWidth || 0);
    const measuredHeight = Math.round(input.getBoundingClientRect().height || input.offsetHeight || 0);
    wrapper.className = 'date-proxy-shell';
    wrapper.style.position = 'relative';
    wrapper.style.display = 'inline-flex';
    wrapper.style.alignItems = 'center';
    wrapper.style.verticalAlign = 'middle';
    wrapper.style.width = computedWidth || (measuredWidth > 0 ? `${measuredWidth}px` : '100%');
    wrapper.style.height = computedHeight || (measuredHeight > 0 ? `${measuredHeight}px` : '40px');
    input.insertAdjacentElement('beforebegin', wrapper);
    wrapper.appendChild(input);

    const picker = document.createElement('input');
    picker.type = 'date';
    picker.name = '';
    // [评审 U-P2-2] 可聚焦的 picker 继承原输入的可编程名称（此前硬编码"选择日期"，
    // 导致各处为 date 输入精心配置的区分性标签全部落在不可聚焦的代理上无效）。
    // [评审 U-P3-3] 回退链：aria-label → 关联 label[for] 文本 → 通用文案（生日等
    // 用 label 关联而非 aria-label 的字段由此覆盖）
    const associatedLabelText = (input.labels && input.labels[0]) ? String(input.labels[0].textContent || '').trim() : '';
    picker.setAttribute('aria-label', input.getAttribute('aria-label') || associatedLabelText || '选择日期');
    picker.style.position = 'absolute';
    picker.style.inset = '0';
    picker.style.width = '100%';
    picker.style.height = '100%';
    picker.style.opacity = '0.001';
    picker.style.cursor = 'pointer';
    picker.style.border = '0';
    picker.style.margin = '0';
    picker.style.padding = '0';
    picker.style.background = 'transparent';
    wrapper.appendChild(picker);

    input.setAttribute('type', 'text');
    input.setAttribute('inputmode', 'numeric');
    input.setAttribute('autocomplete', 'off');
    input.setAttribute('placeholder', '年/月/日');
    input.setAttribute('title', '年/月/日');
    // [评审 U-P2-2] 代理输入不可聚焦且对辅助技术隐藏（可编程名称在 picker 上）
    input.setAttribute('aria-hidden', 'true');
    input.tabIndex = -1;
    input.style.width = '100%';
    input.style.height = '100%';
    input.style.pointerEvents = 'none';
    input.style.userSelect = 'none';

    const normalize = () => {
      const normalized = normalizeDateInputValue(input.value);
      if (normalized || !String(input.value || '').trim()) {
        input.value = normalized;
      }
      picker.value = normalized || '';
    };

    const openPicker = () => {
      if (typeof picker.showPicker === 'function') {
        try {
          picker.showPicker();
          return;
        } catch {
          // fallback below
        }
      }
      try {
        picker.focus({ preventScroll: true });
      } catch {
        picker.focus();
      }
    };

    normalize();
    input.addEventListener('change', normalize);
    input.addEventListener('blur', normalize);
    wrapper.addEventListener('click', (event) => {
      if (event.target === picker) return;
      openPicker();
    });
    picker.addEventListener('click', () => {
      openPicker();
    });
    picker.addEventListener('change', () => {
      input.value = picker.value || '';
      input.dispatchEvent(new Event('change', { bubbles: true }));
    });
  });
}

function normalizePath(path) {
  return normalizeRawPath(path);
}

function compact(obj) {
  return Object.fromEntries(
    Object.entries(obj).filter(([, value]) => value !== undefined && value !== null && value !== '')
  );
}

function normToken(value) {
  try { return decodeURIComponent(String(value ?? '')).trim().toLowerCase(); }
  catch { return String(value ?? '').trim().toLowerCase(); }
}

function rawToken(value) {
  try { return decodeURIComponent(String(value ?? '')).trim(); }
  catch { return String(value ?? '').trim(); }
}

function strictTokenCandidates(entity) {
  if (!entity || typeof entity !== 'object') return [];
  return [entity.canonical_name, entity.name, entity.title, entity.slug, entity.ID, entity._id, entity.id]
    .filter((item) => item !== undefined && item !== null && String(item).trim() !== '')
    .map((item) => String(item).trim());
}

function tokenCandidates(entity) {
  if (!entity || typeof entity !== 'object') return [];
  const base = [entity.canonical_name, entity.name, entity.title, entity.slug, entity.ID, entity._id, entity.id]
    .filter((item) => item !== undefined && item !== null && String(item).trim() !== '')
    .map((item) => String(item).trim());
  const withSlug = [];
  base.forEach((item) => {
    withSlug.push(item);
    const s = slugify(item);
    if (s && s !== item) withSlug.push(s);
  });
  return [...new Set(withSlug.map((item) => item.toLowerCase()))];
}

function tokenMatchesEntity(token, entity) {
  const key = normToken(token);
  if (!key) return false;
  return tokenCandidates(entity).includes(key);
}

function tokenMatchesEntityStrict(token, entity) {
  const key = rawToken(token);
  if (!key) return false;
  return strictTokenCandidates(entity).includes(key);
}

function strictSearchNormalize(value) {
  return String(value ?? '').trim().toLowerCase();
}

function strictSearchMatch(value, keyword) {
  const needle = strictSearchNormalize(keyword);
  if (!needle) return true;
  return strictSearchNormalize(value) === needle;
}

function strictSearchMatchAny(values, keyword) {
  const needle = strictSearchNormalize(keyword);
  if (!needle) return true;
  return values.some((value) => strictSearchNormalize(value) === needle);
}

function problemSortLabel(problem) {
  return String(problem?.title || problem?.name || '').trim();
}

function sortProblemsLexicographically(problems) {
  const list = Array.isArray(problems) ? [...problems] : [];
  return list.sort((a, b) => {
    const labelA = problemSortLabel(a);
    const labelB = problemSortLabel(b);
    const byLabel = labelA.localeCompare(labelB, 'zh-Hans-CN', { numeric: true, sensitivity: 'variant' });
    if (byLabel !== 0) return byLabel;
    const keyA = String(a?._id || a?.id || '');
    const keyB = String(b?._id || b?.id || '');
    return keyA.localeCompare(keyB);
  });
}

function preferredToken(entityOrValue, fallback = '') {
  if (entityOrValue && typeof entityOrValue === 'object') {
    const direct = [entityOrValue.name, entityOrValue.title, entityOrValue.slug, entityOrValue.ID, entityOrValue._id, entityOrValue.id]
      .find((item) => item !== undefined && item !== null && String(item).trim() !== '');
    if (direct !== undefined) return String(direct).trim();
  }
  const text = String(entityOrValue ?? '').trim();
  return text || String(fallback || '').trim();
}

function contestObjectIdOf(contestOrId) {
  if (!contestOrId) return '';
  if (typeof contestOrId === 'object') {
    return String(contestOrId._id || contestOrId.id || contestOrId.contest_id || contestOrId.contestId || '').trim();
  }
  return String(contestOrId || '').trim();
}

function preferredProblemToken(problemOrId, contestOrId = '') {
  if (problemOrId && typeof problemOrId === 'object') {
    const token = String(problemOrId.canonical_name || '').trim() || preferredToken(problemOrId, '');
    if (token) return token;
  }
  const problemId = String(problemOrId ?? '').trim();
  if (!problemId) return 'problem';

  const cachedProblemContext = state.problemContextCache.get(problemId);
  const cachedProblemToken = String(cachedProblemContext?.problemToken || '').trim();
  if (cachedProblemToken) return cachedProblemToken;

  const contestIdHint = contestObjectIdOf(contestOrId);
  for (const context of state.submissionContextCache.values()) {
    if (String(context?.problemId || '').trim() !== problemId) continue;
    if (contestIdHint && String(context?.contestId || '').trim() && String(context?.contestId || '').trim() !== contestIdHint) {
      continue;
    }
    const token = String(context?.problemToken || '').trim();
    if (token) return token;
  }

  return problemId;
}

function pathSeg(value) {
  return encodeURIComponent(String(value ?? '').trim());
}

function groupFromId(id) {
  if (!id) return null;
  return state.groupCache.get(String(id)) || null;
}

function clearGroupCache(groupOrId) {
  if (!groupOrId) return;
  const rawRef = String(
    typeof groupOrId === 'object'
      ? groupOrId._id || groupOrId.id || groupOrId.name || preferredToken(groupOrId, '')
      : groupOrId
  ).trim();
  if (!rawRef) return;
  const refId = /^[0-9a-fA-F]{24}$/.test(rawRef) ? rawRef : String(
    typeof groupOrId === 'object' ? groupOrId._id || groupOrId.id || '' : ''
  ).trim();
  const refToken = normToken(
    typeof groupOrId === 'object'
      ? preferredToken(groupOrId, rawRef)
      : rawRef
  );
  const keysToDelete = [];
  state.groupCache.forEach((group, key) => {
    const cacheKey = String(key || '').trim();
    const groupId = String(group?._id || group?.id || '').trim();
    const groupToken = normToken(preferredToken(group, ''));
    const groupNameToken = normToken(group?.name || '');
    const keyToken = normToken(cacheKey);
    const matchesId = Boolean(refId) && (cacheKey === refId || groupId === refId);
    const matchesToken = Boolean(refToken) && (
      keyToken === refToken
      || groupToken === refToken
      || groupNameToken === refToken
    );
    if (matchesId || matchesToken) {
      keysToDelete.push(cacheKey);
    }
  });
  keysToDelete.forEach((key) => {
    state.groupCache.delete(key);
  });
  if (state.publicGroup) {
    const publicGroupId = String(state.publicGroup?._id || state.publicGroup?.id || '').trim();
    if ((refId && publicGroupId === refId) || (refToken && normToken(preferredToken(state.publicGroup, '')) === refToken)) {
      state.publicGroup = null;
    }
  }
}

function contestFromId(id) {
  if (!id) return null;
  return state.contestCache.get(String(id)) || null;
}

function contestGroupId(contest) {
  if (!contest || typeof contest !== 'object') return '';
  return String(contest.group_id || contest.groupId || contest.group?._id || contest.group?.id || '').trim();
}

function isPublicGroupRef(groupOrId) {
  if (!groupOrId) return false;
  const group = typeof groupOrId === 'object' ? groupOrId : groupFromId(groupOrId);
  if (group && group.is_public === true) return true;
  const publicGroup = state.publicGroup;
  if (!publicGroup) return false;
  const key = String(
    typeof groupOrId === 'object'
      ? groupOrId._id || groupOrId.id || groupOrId.name || preferredToken(groupOrId, '')
      : groupOrId
  )
    .trim()
    .toLowerCase();
  if (!key) return false;
  return tokenCandidates(publicGroup).includes(key);
}

function groupPath(groupOrId) {
  const group = typeof groupOrId === 'object' ? groupOrId : groupFromId(groupOrId);
  const token = preferredToken(group || groupOrId, 'group');
  return `/${pathSeg(token)}`;
}

function contestPath(groupOrId, contestOrId) {
  const contest = typeof contestOrId === 'object' ? contestOrId : contestFromId(contestOrId);
  const gidRaw =
    (typeof groupOrId === 'object' ? preferredToken(groupOrId) : String(groupOrId || '').trim()) ||
    contestGroupId(contest);
  if (!gidRaw || isPublicGroupRef(typeof groupOrId === 'object' ? groupOrId : gidRaw)) {
    return `/public/${pathSeg(preferredToken(contest || contestOrId, 'contest'))}`;
  }
  return `${groupPath(gidRaw)}/${pathSeg(preferredToken(contest || contestOrId, 'contest'))}`;
}

function contestPathWithTab(groupOrId, contestOrId, tab = 'problems') {
  const base = contestPath(groupOrId, contestOrId);
  if (base.startsWith('/public/')) {
    if (tab === 'rank' || tab === 'ranking') return `${base}/ranking`;
    if (tab === 'status' || tab === 'submissions') return `${base}/status`;
    if (tab === 'scoring-rules') return `${base}/scoring-rules`;
    return base;
  }
  // /contest/ 基路径（无法解析出小组的 ObjectId 直达路径）不支持 tab 路径段：
  // 返回基路径（problems 为默认页签）。routing 层重定向前已校验 gid 可解析，
  // 实际不会走到此分支；tab 形式的直达链接由调用方以 ?tab= query 自行构造
  // （见 open.js contestScoringRulesHref）
  if (base.startsWith('/contest/')) return base;
  if (tab === 'rank' || tab === 'ranking') return `${base}/ranking`;
  if (tab === 'status' || tab === 'submissions') return `${base}/status`;
  if (tab === 'scoring-rules') return `${base}/scoring-rules`;
  return base;
}

function problemPath(groupOrId, contestOrId, problemOrId, mode = 'content') {
  const contestBase = contestPath(groupOrId, contestOrId);
  const problemToken =
    contestBase.startsWith('/contest/')
      ? preferredToken(problemOrId, 'problem')
      : preferredProblemToken(problemOrId, contestOrId);
  if (contestBase.startsWith('/public/')) {
    const pid = pathSeg(problemToken);
    if (mode === 'submit') return `${contestBase}/${pid}/submit`;
    if (mode === 'ranking') return `${contestBase}/${pid}/ranking`;
    return `${contestBase}/${pid}`;
  }
  if (contestBase.startsWith('/contest/')) {
    const pid = pathSeg(problemToken);
    if (mode === 'submit') return `/problem/${pid}/editor`;
    if (mode === 'ranking') return `/problem/${pid}?tab=rank`;
    return `/problem/${pid}`;
  }
  const pid = pathSeg(problemToken);
  if (mode === 'submit') return `${contestBase}/${pid}/submit`;
  if (mode === 'ranking') return `${contestBase}/${pid}/ranking`;
  return `${contestBase}/${pid}`;
}

function problemSubmissionPath(groupOrId, contestOrId, problemOrId, submissionId) {
  const contestBase = contestPath(groupOrId, contestOrId);
  const problemToken = preferredProblemToken(problemOrId, contestOrId);
  if (contestBase.startsWith('/public/')) {
    return `${contestBase}/${pathSeg(problemToken)}/submission/${pathSeg(submissionId)}`;
  }
  if (contestBase.startsWith('/contest/')) return `/submission/${pathSeg(submissionId)}`;
  return `${contestBase}/${pathSeg(problemToken)}/submission/${pathSeg(submissionId)}`;
}

function groupContestScopedPath(groupOrId, contestOrId) {
  const group = groupFromId(groupOrId) || groupOrId;
  const contest = typeof contestOrId === 'object' ? contestOrId : contestFromId(contestOrId);
  const groupToken = preferredToken(group, 'group');
  const contestToken = preferredToken(contest || contestOrId, 'contest');
  return `/${pathSeg(groupToken)}/${pathSeg(contestToken)}`;
}

function groupProblemScopedPath(groupOrId, contestOrId, problemOrId, mode = 'content') {
  const base = groupContestScopedPath(groupOrId, contestOrId);
  const pid = pathSeg(preferredProblemToken(problemOrId, contestOrId));
  if (mode === 'submit') return `${base}/${pid}/submit`;
  if (mode === 'ranking') return `${base}/${pid}/ranking`;
  return `${base}/${pid}`;
}

function groupProblemSubmissionScopedPath(groupOrId, contestOrId, problemOrId, submissionId) {
  return `${groupProblemScopedPath(groupOrId, contestOrId, problemOrId, 'content')}/submission/${pathSeg(submissionId)}`;
}

function groupAdminPath(groupOrId, section = 'contests') {
  const token = preferredToken(groupFromId(groupOrId) || groupOrId, 'group');
  if (!section || section === 'contests') return `/${pathSeg(token)}/admin`;
  return `/${pathSeg(token)}/admin/${pathSeg(section)}`;
}

function groupAdminContestPath(groupOrId, contestOrId, suffix = '') {
  const token = preferredToken(groupFromId(groupOrId) || groupOrId, 'group');
  const contest = typeof contestOrId === 'object' ? contestOrId : contestFromId(contestOrId);
  const contestToken = preferredToken(contest || contestOrId, 'contest');
  const base = `/${pathSeg(token)}/admin/contests/${pathSeg(contestToken)}`;
  return suffix ? `${base}/${suffix}` : base;
}

function adminOpenProblemsPath() {
  return '/admin/open-problems';
}

function adminOpenContestsPath() {
  return '/admin/open-contests';
}

function adminOpenContestPath(contestOrId) {
  const contest = typeof contestOrId === 'object' ? contestOrId : contestFromId(contestOrId);
  const contestToken = contest && typeof contest === 'object'
    ? String(contest._id || contest.id || contest.ID || contest.name || '').trim()
    : String(contestOrId || '').trim();
  return `/admin/open-contest/${pathSeg(contestToken)}`;
}

function hashPath(path, query) {
  const q = query ? new URLSearchParams(compact(query)).toString() : '';
  return `${withAppBasePath(path || '/home')}${q ? `?${q}` : ''}`;
}

function isReservedTopSegment(seg) {
  return new Set([
    'home',
    'problems',
    'contests',
    'contest',
    'problem',
    'submission',
    'groups',
    'group',
    'group-admin',
    'admin',
    'me',
    'auth',
    'status',
    'user-agreement',
    'outside',
    'public',
    'user',
    'api'
  ]).has(seg);
}

function escapeHtml(value) {
  const text = String(value ?? '');
  return text
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#39;');
}

function fmtDate(value, withTime = true) {
  if (!value) return '-';
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return '-';
  const yyyy = d.getFullYear();
  const mm = String(d.getMonth() + 1).padStart(2, '0');
  const dd = String(d.getDate()).padStart(2, '0');
  const hh = String(d.getHours()).padStart(2, '0');
  const mi = String(d.getMinutes()).padStart(2, '0');
  const ss = String(d.getSeconds()).padStart(2, '0');
  return withTime ? `${yyyy}/${mm}/${dd} ${hh}:${mi}:${ss}` : `${yyyy}/${mm}/${dd}`;
}

function normalizeScore(value, digits = 2) {
  const num = Number(value);
  if (!Number.isFinite(num)) return null;
  const factor = 10 ** digits;
  return Math.round(num * factor) / factor;
}

function fmtScore(value, digits = 2) {
  const raw = Number(value);
  if (!Number.isFinite(raw)) return '-';
  const factor = 10 ** digits;
  const rounded = Math.round(raw * factor) / factor;
  const score = raw < 100 - 1e-12 && rounded >= 100
    ? 100 - (1 / factor)
    : rounded;
  return score.toFixed(digits);
}

function toLocalDateInput(value) {
  if (!value) return '';
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return '';
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(
    d.getDate()
  ).padStart(2, '0')}`;
}

function saveUser(user) {
  state.user = user;
  localStorage.setItem('cannjudge_user', JSON.stringify(user));
}

function loadUser() {
  try {
    const raw = localStorage.getItem('cannjudge_user');
    if (!raw) return null;
    const parsed = JSON.parse(raw);
    if (!parsed || !parsed._id || !parsed.ID) {
      return null;
    }
    return parsed;
  } catch {
    return null;
  }
}

function clearUser() {
  state.user = null;
  try { localStorage.removeItem('cannjudge_user'); } catch {}
}

function topActive(path) {
  if (path.startsWith('/contests') || path.startsWith('/contest/') || path.includes('/contest/')) {
    return 'contests';
  }
  if (path.startsWith('/public/')) {
    return 'contests';
  }
  if (path.startsWith('/groups') || path.startsWith('/group/')) {
    return 'groups';
  }
  const seg = path.split('/').filter(Boolean);
  if (seg.length && !isReservedTopSegment(seg[0])) {
    if (seg.length === 1 || ['admin', 'problems', 'contests'].includes(seg[1])) {
      return 'groups';
    }
    return 'contests';
  }
  return 'problems';
}


function pagination(list, page, pageSize) {
  const safePage = Math.max(1, Number(page || 1));
  const size = Math.max(1, Number(pageSize || 20));
  const total = list.length;
  const pages = Math.max(1, Math.ceil(total / size));
  const current = Math.min(safePage, pages);
  const start = (current - 1) * size;
  const end = start + size;
  return {
    total,
    pages,
    current,
    size,
    rows: list.slice(start, end)
  };
}

function toDateTimeLocalInput(value) {
  if (!value) return '';
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return '';
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(
    d.getDate()
  ).padStart(2, '0')}T${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`;
}

function parseDateTimeLocal(value) {
  if (!value) return undefined;
  const text = String(value).trim();
  if (!text) return undefined;
  const m = text.match(/^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})(?::(\d{2}))?$/);
  if (m) {
    const year = Number(m[1]);
    const month = Number(m[2]);
    const day = Number(m[3]);
    const hour = Number(m[4]);
    const minute = Number(m[5]);
    const second = Number(m[6] || 0);
    const d = new Date(year, month - 1, day, hour, minute, second, 0);
    if (
      d.getFullYear() !== year ||
      d.getMonth() + 1 !== month ||
      d.getDate() !== day ||
      d.getHours() !== hour ||
      d.getMinutes() !== minute ||
      d.getSeconds() !== second
    ) {
      return undefined;
    }
    return d.toISOString();
  }
  const d = new Date(text);
  if (Number.isNaN(d.getTime())) return undefined;
  return d.toISOString();
}

function fmtPercent(value) {
  const num = Number(value);
  if (!Number.isFinite(num)) return '-';
  return `${Math.round(num * 100)}%`;
}

function fmtOutputErrorRatio(value) {
  const ratio = Number(value);
  if (!Number.isFinite(ratio)) return '-';
  const errorRatio = Math.min(1, Math.max(0, 1 - ratio));
  return `${(errorRatio * 100).toFixed(2)}%`;
}

function groupMembership(group, userId) {
  if (!group || !userId || !Array.isArray(group.users)) return null;
  return group.users.find((item) => String(item.user_id) === String(userId)) || null;
}

function groupPrivilegeLabel(privilege) {
  if (Number(privilege) === 0) return '管理员';
  if (Number(privilege) === 1) return '助教';
  return '无权限';
}

function isGroupManagerLocal(group) {
  if (!state.user || !group) return false;
  if (group.is_public) return false;
  if (isWebsiteAdminLocal()) return true;
  const member = groupMembership(group, state.user._id);
  return Number(member?.privilege) <= 1;
}

function isWebsiteAdminLocal() {
  return Boolean(state.user?.admin);
}

function isGroupAdminLocal(group) {
  if (!state.user || !group) return false;
  if (group.is_public) return false;
  if (isWebsiteAdminLocal()) return true;
  const member = groupMembership(group, state.user._id);
  return Number(member?.privilege) === 0;
}

function isContestScreenAdminRole(role) {
  return role === 'website_admin' || role === 'contest_admin' || role === 'group_admin';
}

function boolText(value) {
  return value ? '是' : '否';
}

function normalizeObjectIdToken(value) {
  if (value === undefined || value === null) return '';
  if (typeof value === 'object') {
    const nested = value._id ?? value.id ?? value.$oid;
    if (nested !== undefined && nested !== null) return normalizeObjectIdToken(nested);
  }
  const token = String(value).trim();
  return /^[0-9a-fA-F]{24}$/.test(token) ? token : '';
}

// [作用域检查器发现] api 定义在 services 层（晚于 core 创建），core 模块无法访问——
// 改为参数传入，由调用方（页面 deps 均有 api）提供
async function ensureCurrentUserObjectId(apiFn) {
  const direct = normalizeObjectIdToken(state.user?._id ?? state.user?.id);
  if (direct) return direct;
  const userId = Number(state.user?.ID);
  if (!Number.isFinite(userId) || userId <= 0) return '';
  const latest = await apiFn(`/api/users/me/${userId}`).catch(() => null);
  const resolved = normalizeObjectIdToken(latest?._id ?? latest?.id);
  if (!resolved) return '';
  saveUser({
    ...(state.user || {}),
    ...(latest || {}),
    _id: resolved,
    id: resolved
  });
  return resolved;
}

function contestCreatorId(contest) {
  if (!contest || typeof contest !== 'object') return '';
  const direct = [
    contest.creator_id,
    contest.creatorId,
    contest.user_id,
    contest.userId,
    contest.operator_id,
    contest.operatorId
  ];
  for (const item of direct) {
    const id = normalizeObjectIdToken(item);
    if (id) return id;
  }

  const logs = Array.isArray(contest.edit_logs)
    ? contest.edit_logs
    : Array.isArray(contest.editLogs)
      ? contest.editLogs
      : [];
  if (!logs.length) return '';

  const createLog = logs.find((log) => String(log?.action || '').toLowerCase() === 'create_contest');
  const createOperatorId = normalizeObjectIdToken(createLog?.operator_id ?? createLog?.operatorId);
  if (createOperatorId) return createOperatorId;

  for (const log of logs) {
    const id = normalizeObjectIdToken(log?.operator_id ?? log?.operatorId);
    if (id) return id;
  }
  return '';
}

function contestCreatorLabel(contest, creatorMap = new Map()) {
  const directUser = contest?.creator || contest?.operator;
  const directLabel = String(directUser?.nickname || directUser?.email || '').trim();
  if (directLabel) return directLabel;

  const creatorId = contestCreatorId(contest);
  const creator = creatorId ? creatorMap.get(creatorId) : null;
  const resolved = String(creator?.nickname || creator?.email || '').trim();
  return resolved || '-';
}

function slugify(text) {
  return String(text)
    .trim()
    .toLowerCase()
    .replace(/[^a-z0-9\u4e00-\u9fa5]+/g, '-')
    .replace(/^-+|-+$/g, '')
    .slice(0, 28);
}

function normalizeLinkPrefix(prefix) {
  return String(prefix || '')
    .trim()
    .replace(/\/+/g, '/')
    .replace(/^\/+/, '')
    .replace(/\/+$/, '');
}

function normalizeLinkTokenInput(rawValue, prefix = '') {
  let value = String(rawValue || '').trim();
  if (!value) return '';

  if (/^https?:\/\//i.test(value)) {
    try {
      const parsed = new URL(value);
      const hashPath = String(parsed.hash || '').replace(/^#\/?/, '');
      value = hashPath || parsed.pathname;
    } catch (_error) {
      // ignore invalid URL and keep raw input
    }
  }

  value = value.replace(/^#\/?/, '');
  value = value.split('?')[0].split('#')[0];
  value = value.replace(/^\/+/, '');
  if (APP_BASE_PATH) {
    const normalizedBase = APP_BASE_PATH.replace(/^\/+/, '').toLowerCase();
    const lowerValue = value.toLowerCase();
    if (lowerValue === normalizedBase) {
      value = '';
    } else if (lowerValue.startsWith(`${normalizedBase}/`)) {
      value = value.slice(normalizedBase.length + 1);
    }
  }

  const normalizedPrefix = normalizeLinkPrefix(prefix);
  if (normalizedPrefix) {
    const lowerValue = value.toLowerCase();
    const lowerPrefix = normalizedPrefix.toLowerCase();
    if (lowerValue.startsWith(`${lowerPrefix}/`)) {
      value = value.slice(normalizedPrefix.length + 1);
    }
  }

  value = value.replace(/^\/+/, '');
  if (!value) return '';
  return value
    .split('/')
    .map((item) => item.trim())
    .find(Boolean) || '';
}

function isValidUrlToken(value) {
  return /^[a-z0-9][a-z0-9_-]{0,31}$/.test(String(value || '').trim());
}

function isValidGroupUrlToken(value) {
  return isValidUrlToken(value);
}

function pickFile(accept) {
  return new Promise((resolve) => {
    const input = document.createElement('input');
    input.type = 'file';
    if (accept) {
      input.accept = accept;
    }
    input.style.display = 'none';

    const cleanup = () => {
      input.removeEventListener('change', handleChange);
      if (input.parentNode) {
        input.parentNode.removeChild(input);
      }
    };

    const handleChange = () => {
      const file = input.files && input.files[0] ? input.files[0] : null;
      cleanup();
      resolve(file);
    };

    input.addEventListener('change', handleChange);
    document.body.appendChild(input);
    input.click();
  });
}

  return {
    app,
    toastRoot,
    ASSET,
    state,
    PROBLEM_TEMPLATE_OPTIONS,
    PROBLEM_CANN_VERSION_OPTIONS,
    PROBLEM_KIRIN_CANN_VERSION_OPTIONS,
    PROBLEM_SOC_VERSION_OPTIONS,
    PROBLEM_KERNEL_PATTERN_OPTIONS,
    PROBLEM_MIX_RATIO_OPTIONS,
    PROBLEM_ITERATIONS_MIN,
    PROBLEM_ITERATIONS_MAX,
    PROBLEM_ITERATIONS_DEFAULT,
    shouldShowIterations,
    normalizeProblemMetaValue,
    problemMetaLabel,
    resolveProblemTemplateValue,
    resolveProblemCannVersionValue,
    problemCannVersionOptionsFor,
    problemTemplateTagLabel,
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
    APP_BASE_PATH,
    stripAppBasePath,
    withAppBasePath,
    assetPath,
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
    isContestScreenAdminRole,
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
  };
}
