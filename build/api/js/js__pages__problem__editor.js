let prevEditorClickHandler = null;
let prevEditorKeydownHandler = null;

export function createProblemEditorPages(deps) {
  const {
    app,
    state,
    renderProblemMetaTags,
    buildMsopgenCodeFileTabs,
    navTo,
    preferredProblemToken,
    isPublicGroupRef,
    groupPath,
    contestPath,
    problemPath,
    problemSubmissionPath,
    groupContestScopedPath,
    groupProblemScopedPath,
    groupProblemSubmissionScopedPath,
    hashPath,
    escapeHtml,
    shellDefault,
    ensureAuthedUserPage,
    cleanOpenDesc,
    plainBlockText,
    copyTextToClipboard,
    renderProblemDescriptionMarkdown,
    api,
    downloadApiFile,
    extractApiErrorMessage,
    isTimeoutLikeError,
    showToast,
    getGroup,
    getContest,
    clearGroupCache,
    clearContestStatsCache
  } = deps;

function splitFilePathSegments(label) {
  return String(label || '')
    .split('/')
    .map((item) => item.trim())
    .filter(Boolean);
}

const ROOT_FOLDER_TOKEN = '__root__';

function normalizeEditorFiles(files) {
  const prepared = files.map((item) => {
    const fileLabel = item.label || item.path || item.key;
    const pathSegments = splitFilePathSegments(item.label);
    const labelSegments = splitFilePathSegments(fileLabel);
    const effectivePathSegments = pathSegments.length ? pathSegments : labelSegments;
    const baseLabel = effectivePathSegments[effectivePathSegments.length - 1] || String(fileLabel || '未命名文件');
    const folderSegments = effectivePathSegments.slice(0, -1);
    const folderFullLabel = folderSegments.join('/') || '根目录';
    const folderLabel = folderSegments[folderSegments.length - 1] || '根目录';
    const folderToken = folderSegments.length ? encodeURIComponent(folderSegments.join('/')) : ROOT_FOLDER_TOKEN;
    return {
      ...item,
      baseLabel,
      folderSegments,
      folderFullLabel,
      folderLabel,
      folderToken,
      pathSegments: effectivePathSegments,
      fullLabel: effectivePathSegments.join('/') || baseLabel,
      editable: item.editable !== false
    };
  });

  const baseNameCount = new Map();
  prepared.forEach((item) => {
    baseNameCount.set(item.baseLabel, (baseNameCount.get(item.baseLabel) || 0) + 1);
  });

  return prepared.map((item) => ({
    ...item,
    tabLabel:
      (baseNameCount.get(item.baseLabel) || 0) > 1 && item.folderSegments.length
        ? `${item.folderSegments[item.folderSegments.length - 1]}/${item.baseLabel}`
        : item.baseLabel
  }));
}

function buildLegacyCodeFiles(data = {}) {
  return [
    { key: 'tiling.h', path: 'tiling.h', label: 'tiling.h', content: data.tiling_h || '', editable: true },
    {
      key: 'tiling_key.h',
      path: 'tiling_key.h',
      label: 'tiling_key.h',
      content: data.tiling_key_h || data.tiling_key_cpp || '',
      editable: true
    },
    { key: 'host.cpp', path: 'host.cpp', label: 'host.cpp', content: data.host_cpp || '', editable: true },
    { key: 'kernel.cpp', path: 'kernel.cpp', label: 'kernel.cpp', content: data.kernel_cpp || '', editable: true }
  ];
}

function normalizeProjectFileItems(items) {
  if (!Array.isArray(items)) return [];
  return items
    .map((item) => {
      const filePath = String(item?.path || item?.key || item?.label || '').trim();
      if (!filePath) return null;
      return {
        key: filePath,
        path: filePath,
        label: item.label || filePath,
        content: String(item.content ?? ''),
        editable: item.editable !== false
      };
    })
    .filter(Boolean);
}

function overlayFileContents(files, incomingFiles) {
  if (!Array.isArray(incomingFiles) || !incomingFiles.length) return files;
  const incomingMap = new Map(
    normalizeProjectFileItems(incomingFiles).map((item) => [item.key, item.content])
  );
  return files.map((file) =>
    incomingMap.has(file.key)
      ? { ...file, content: incomingMap.get(file.key) }
      : file
  );
}

function overlayLegacyFileContents(files, data = {}) {
  const legacyMap = new Map(buildLegacyCodeFiles(data).map((item) => [item.key, item.content]));
  return files.map((file) => {
    if (!legacyMap.has(file.key) || !String(legacyMap.get(file.key) || '').trim()) return file;
    return { ...file, content: legacyMap.get(file.key) };
  });
}

function projectFilesToLegacyPayload(files) {
  const findContent = (predicate) => {
    const matched = files.find((file) => {
      const filePath = String(file.path || file.key || '').replace(/\\/g, '/');
      const base = filePath.split('/').pop() || '';
      return predicate(filePath, base);
    });
    return matched?.content || '';
  };

  const tiling = findContent(
    (filePath, base) => base === 'tiling.h' || (filePath.startsWith('op_kernel/') && /_tiling\.h$/i.test(base))
  );
  const tilingKey = findContent(
    (filePath, base) =>
      base === 'tiling_key.h' ||
      (filePath.startsWith('op_kernel/') && (/^tiling_key_/i.test(base) || /_tiling_key\.h$/i.test(base)))
  );
  const host =
    findContent(
      (filePath, base) =>
        filePath.startsWith('op_host/') &&
        base !== 'CMakeLists.txt' &&
        /\.(cc|cpp|cxx|h|hpp)$/i.test(base)
    ) || findContent((_, base) => base === 'host.cpp');
  const kernel =
    findContent(
      (filePath, base) =>
        filePath.startsWith('op_kernel/') &&
        base !== 'CMakeLists.txt' &&
        /\.(cc|cpp|cxx)$/i.test(base)
    ) || findContent((_, base) => base === 'kernel.cpp');

  return {
    tiling_h: tiling,
    tiling_key_h: tilingKey,
    host_cpp: host,
    kernel_cpp: kernel
  };
}

// NOTE: These constants must stay in sync with backend src/utils/projectFiles.ts
//   EDITABLE_DIRS (line ~20), LEGACY_EDITABLE_FILE_PATHS (line ~21),
//   USER_CREATED_FILENAME_PATTERN (line ~28), MAX_USER_CREATED_FILES (line ~29)
const EDITABLE_DIRS_FOR_CREATE = new Set(['op_host', 'op_kernel', 'op_api']);
const LEGACY_PATHS = new Set(['tiling.h', 'tiling_key.h', 'host.cpp', 'kernel.cpp']);
const USER_CREATED_FILENAME_PATTERN_FE = /^(?=.{1,128}$)[\w][\w.-]*\.(h|cpp)$/;
const NPU_KERNEL_DEV_FILENAME_PATTERN_FE = /^(?=.{1,128}$)[\w][\w.-]*\.(asc|h)$/;
const NPU_KERNEL_DEV_PROTECTED_FILES_FE = new Set(['judge.asc', 'data_utils.h', 'main.asc']);
const MAX_USER_CREATED_FILES_FE = 20;

function isUserCreatedFileAllowedFE(filePath) {
  const raw = String(filePath || '').replace(/\\/g, '/').trim();
  if (!raw || raw.startsWith('/')) return false;
  const segments = raw.split('/').filter(Boolean);
  if (segments.some((s) => s === '.' || s === '..')) return false;
  if (segments.length !== 2 || !EDITABLE_DIRS_FOR_CREATE.has(segments[0])) return false;
  return USER_CREATED_FILENAME_PATTERN_FE.test(segments[1]);
}

function isNpuKernelDevFileAllowedFE(filePath) {
  const raw = String(filePath || '').replace(/\\/g, '/').trim();
  if (!raw || raw.startsWith('/')) return false;
  if (raw.includes('/')) return false;
  if (raw === '.' || raw === '..') return false;
  return NPU_KERNEL_DEV_FILENAME_PATTERN_FE.test(raw);
}

function buildEditorFileTree(files, templateDirs) {
  const nodes = [];
  const ancestorsByKey = {};

  files.forEach((item) => {
    let cursor = nodes;
    const ancestorTokens = [];
    item.pathSegments.forEach((segment, index) => {
      const isLeaf = index === item.pathSegments.length - 1;
      if (isLeaf) {
        cursor.push({
          type: 'file',
          key: item.key,
          label: segment,
          fullLabel: item.fullLabel,
          editable: item.editable !== false,
          userCreated: Boolean(item.userCreated)
        });
        ancestorsByKey[item.key] = ancestorTokens.slice();
        return;
      }

      const folderPath = item.pathSegments.slice(0, index + 1).join('/');
      const folderToken = encodeURIComponent(folderPath);
      let folderNode = cursor.find((node) => node.type === 'folder' && node.token === folderToken);
      if (!folderNode) {
        folderNode = {
          type: 'folder',
          token: folderToken,
          label: segment,
          fullLabel: folderPath,
          children: [],
          canCreate: EDITABLE_DIRS_FOR_CREATE.has(folderPath) && templateDirs.has(folderPath)
        };
        cursor.push(folderNode);
      }
      ancestorTokens.push(folderToken);
      cursor = folderNode.children;
    });
  });

  const sortTreeNodes = (arr) => {
    arr.sort((a, b) => {
      if (a.type !== b.type) return a.type === 'folder' ? -1 : 1;
      return a.label.localeCompare(b.label);
    });
    arr.forEach((node) => { if (node.type === 'folder') sortTreeNodes(node.children); });
  };
  sortTreeNodes(nodes);

  return { nodes, ancestorsByKey };
}

function collectFolderTokens(nodes, result = []) {
  nodes.forEach((node) => {
    if (node.type !== 'folder') return;
    const hasEditable = (function check(n) {
      return n.children.some((c) => c.type === 'file' ? c.editable !== false : check(c));
    })(node);
    if (hasEditable) {
      result.push(node.token);
      collectFolderTokens(node.children, result);
    }
  });
  return result;
}

async function renderProblemEditor(ctx) {
  const auth = ensureAuthedUserPage();
  if (auth) return auth;

  const problemId = String(ctx.params.problemId || '').trim();
  const query = { userId: state.user._id };
  const problem = await api(`/api/problems/${problemId}`, { query });
  const contest = await getContest(problem.contest_id);
  const templateResp = await api(`/api/problems/${problemId}/template`, { query }).catch(() => null);

  const editorGroup =
    contest.group ||
    (contest.group_id ? await getGroup(contest.group_id).catch(() => null) : null);
  const editorGroupRef = editorGroup || contest.group_id || '';
  const contestId = String(contest?._id || contest?.id || '');
  const problemObjectId = String(problem?._id || problem?.id || problemId);
  const problemRouteRef = problem || problemObjectId;
  const problemToken = preferredProblemToken(problem, contestId);
  const contextCache = state.problemContextCache.get(problemObjectId) || {};
  const contextGroupId = String(
    ctx.query.groupId || contextCache.groupId || editorGroup?._id || contest.group?._id || contest.group_id || ''
  ).trim();
  const contextContestId = String(ctx.query.contestId || contextCache.contestId || contestId || '').trim();
  const contextGroupRef = editorGroup || contextGroupId || editorGroupRef;
  const contextContestRef = contest || contextContestId || contestId;
  const inGroupSpace = Boolean(contextGroupId) && !isPublicGroupRef(contextGroupId);
  state.problemContextCache.set(String(problemId), {
    groupId: contextGroupId,
    contestId: contextContestId || contestId,
    problemId: problemObjectId,
    problemToken
  });

  const isNpuKernelDev = String(problem.code_template || '') === 'npu_kernel_dev';

  let initialFiles = [];
  let templateFilePaths = new Set();

  if (templateResp?.data) {
    initialFiles = normalizeProjectFileItems(templateResp.data.files);
    if (!initialFiles.length) {
      initialFiles = buildLegacyCodeFiles(templateResp.data);
    }
    templateFilePaths = new Set(initialFiles.map((f) => f.path || f.key));
  }

  const isUserFileAllowedForTemplate = (filePath) => {
    if (isNpuKernelDev) {
      return isNpuKernelDevFileAllowedFE(filePath) && !NPU_KERNEL_DEV_PROTECTED_FILES_FE.has(filePath);
    }
    return isUserCreatedFileAllowedFE(filePath);
  };
  const isNonTemplateFile = (filePath) => {
    if (isNpuKernelDev) {
      return !templateFilePaths.has(filePath) && !NPU_KERNEL_DEV_PROTECTED_FILES_FE.has(filePath);
    }
    return !templateFilePaths.has(filePath) && !LEGACY_PATHS.has(filePath);
  };

  let restoredUserFileCount = 0;

  if (ctx.query.submissionId) {
    const submission = await api(`/api/submissions/${ctx.query.submissionId}`, {
      query: { userId: state.user._id }
    }).catch(() => null);
    if (submission) {
      initialFiles = overlayFileContents(initialFiles, submission.files);
      initialFiles = overlayLegacyFileContents(initialFiles, submission);
      const subFiles = normalizeProjectFileItems(submission.files || []);
      for (const sf of subFiles) {
        if (isNonTemplateFile(sf.path) && !initialFiles.some((f) => (f.path || f.key) === sf.path)) {
          if (!isUserFileAllowedForTemplate(sf.path)) continue;
          if (restoredUserFileCount >= MAX_USER_CREATED_FILES_FE) break;
          initialFiles.push({ ...sf, userCreated: true });
          restoredUserFileCount++;
        }
      }
    }
  }

  const draftKey = `cannjudge_editor_${problemId}_${state.user._id}`;
  const localDraftRaw = localStorage.getItem(draftKey);
  if (localDraftRaw) {
    try {
      const parsed = JSON.parse(localDraftRaw);
      initialFiles = overlayFileContents(initialFiles, parsed.files);
      initialFiles = overlayLegacyFileContents(initialFiles, parsed);
      const draftFiles = normalizeProjectFileItems(parsed.files || []);
      for (const df of draftFiles) {
        if (isNonTemplateFile(df.path) && !initialFiles.some((f) => (f.path || f.key) === df.path)) {
          if (!isUserFileAllowedForTemplate(df.path)) continue;
          if (restoredUserFileCount >= MAX_USER_CREATED_FILES_FE) break;
          initialFiles.push({ ...df, userCreated: true });
          restoredUserFileCount++;
        }
      }
    } catch {
      // ignore invalid local draft
    }
  }

  let files = normalizeEditorFiles(initialFiles.length ? initialFiles : buildLegacyCodeFiles());
  const templateTopDirs = new Set();
  templateFilePaths.forEach((p) => templateTopDirs.add(p.split('/')[0]));
  let { nodes: fileTreeNodes, ancestorsByKey } = buildEditorFileTree(files, templateTopDirs);
  const expandedFolderTokens = new Set(collectFolderTokens(fileTreeNodes));
  let defaultFile = ctx.query.file && files.some((item) => item.key === ctx.query.file) ? ctx.query.file : (files.find((f) => f.editable !== false)?.key || files[0]?.key);
  const defaultFileItem = files.find((item) => item.key === defaultFile) || files[0] || null;
  const descriptionText = plainBlockText(cleanOpenDesc(problem.desc || '') || '暂无题目描述', '暂无题目描述');
  const descriptionHtml = renderProblemDescriptionMarkdown(descriptionText, '暂无题目描述');
  const contestTitle = String(contest.title || contest.name || '开放题库');
  const problemTitle = String(problem.title || problem.name || '题目');
  const groupTitle = String(
    editorGroup?.title
      || editorGroup?.name
      || (contextGroupRef && typeof contextGroupRef === 'object'
        ? contextGroupRef.title || contextGroupRef.name
        : '')
      || '小组'
  );
  const topNav = inGroupSpace ? 'groups' : contest.ongoing ? 'problems' : 'contests';
  const breadcrumbRoot = contest.ongoing ? '官网题库' : '赛事';
  const breadcrumbRootPath = inGroupSpace ? groupPath(contextGroupRef) : contest.ongoing ? '/problems' : '/contests';
  const breadcrumbContestPath = inGroupSpace
    ? groupContestScopedPath(contextGroupRef, contextContestRef)
    : contestPath(editorGroupRef, contest);
  const problemContentPath = inGroupSpace
    ? groupProblemScopedPath(contextGroupRef, contextContestRef, problemRouteRef, 'content')
    : problemPath(editorGroupRef, contestId || contest, problemRouteRef, 'content');
  const problemContentHref = hashPath(problemContentPath);

  const renderTreeNodes = (nodes) =>
    nodes
      .map((node) => {
        if (node.type === 'folder') {
          const isOpen = expandedFolderTokens.has(node.token);
          const createBtn = node.canCreate
            ? `<button type="button" class="open-editor-tree-create-btn" data-action="create-file" data-folder="${escapeHtml(node.fullLabel)}" title="新建文件" aria-label="在 ${escapeHtml(node.fullLabel)} 下新建文件"><span aria-hidden="true">+</span></button>`
            : '';
          return `<div class="open-editor-tree-group">
            <div class="open-editor-tree-folder-row">
              <div class="open-editor-tree-row is-folder ${isOpen ? 'is-open' : ''}" data-action="toggle-folder" data-folder-token="${
                node.token
              }" role="button" tabindex="0" aria-expanded="${isOpen ? 'true' : 'false'}">
                <span class="open-editor-tree-caret" aria-hidden="true"></span>
                <span class="open-editor-tree-folder-icon" aria-hidden="true"></span>
                <span class="open-editor-tree-label" title="${escapeHtml(node.fullLabel)}">${escapeHtml(node.label)}</span>
              </div>
              ${createBtn}
            </div>
            <div class="open-editor-tree-children" data-folder-children="${node.token}" ${isOpen ? '' : 'hidden'}>
              ${renderTreeNodes(node.children)}
            </div>
          </div>`;
        }
        const deleteBtn = node.userCreated
          ? `<button type="button" class="open-editor-tree-delete-btn" data-action="delete-file" data-file="${escapeHtml(node.key)}" title="删除文件" aria-label="删除 ${escapeHtml(node.key)}"><span aria-hidden="true">×</span></button>`
          : '';
        const userBadge = node.userCreated
          ? '<span class="open-editor-tree-user-badge">自定义</span>'
          : '';
        const userCreatedClass = node.userCreated ? ' is-user-created' : '';
        return `<div class="open-editor-tree-file-row">
          <div class="open-editor-tree-row is-file${userCreatedClass} ${node.key === defaultFile ? 'active' : ''} ${
            node.editable === false ? 'is-readonly' : ''
          }" data-action="switch-file" data-file="${escapeHtml(node.key)}" title="${escapeHtml(node.fullLabel)}" role="button" tabindex="0">
            <span class="open-editor-tree-file-icon" aria-hidden="true"></span>
            <span class="open-editor-tree-label">${escapeHtml(node.label)}</span>
            ${userBadge}
          </div>
          ${deleteBtn}
        </div>`;
      })
      .join('');

  const renderExplorerTree = () => {
    if (!fileTreeNodes.length) {
      return '<div class="open-editor-tree-empty">暂无模板文件</div>';
    }
    const rootCreateBtn = isNpuKernelDev
      ? `<div class="open-editor-tree-root-create-row"><button type="button" class="open-editor-tree-create-btn open-editor-tree-create-btn-root" data-action="create-file" data-folder="" title="新建文件" aria-label="新建 .asc 或 .h 文件"><span aria-hidden="true">+</span><span>新建文件</span></button></div>`
      : '';
    return `<div class="open-editor-tree" data-editor-tree="1">${rootCreateBtn}${renderTreeNodes(fileTreeNodes)}</div>`;
  };

  const html = shellDefault(
    `<main class="page-main open-editor-page">
      <div class="open-editor-topbar">
        <div class="open-editor-breadcrumb-row">
          <div class="open-problem-breadcrumb">${
            inGroupSpace
              ? `<a class="breadcrumb-link" href="${hashPath(breadcrumbRootPath)}">${escapeHtml(
                  groupTitle
                )}</a><span class="open-problem-breadcrumb-sep">/</span><a class="breadcrumb-link" href="${hashPath(
                  breadcrumbContestPath
                )}">${escapeHtml(contestTitle)}</a><span class="open-problem-breadcrumb-sep">/</span><a class="breadcrumb-link open-problem-breadcrumb-text" href="${problemContentHref}">${escapeHtml(
                  problemTitle
                )}</a><span class="open-problem-breadcrumb-sep">/</span><strong>答题</strong>`
              : `<a class="breadcrumb-link" href="${hashPath(breadcrumbRootPath)}">${escapeHtml(
                  breadcrumbRoot
                )}</a><span class="open-problem-breadcrumb-sep">/</span><a class="breadcrumb-link" href="${hashPath(
                  breadcrumbContestPath
                )}">${escapeHtml(contestTitle)}</a><span class="open-problem-breadcrumb-sep">/</span><a class="breadcrumb-link open-problem-breadcrumb-text" href="${problemContentHref}">${escapeHtml(
                  problemTitle
                )}</a><span class="open-problem-breadcrumb-sep">/</span><strong>答题</strong>`
          }</div>
        </div>
        <div class="open-editor-toolbar">
          <button type="button" class="open-editor-toolbar-btn" data-action="download-template-project">下载空工程</button>
          <button class="open-editor-toolbar-btn primary" data-action="submit-code">提交代码</button>
        </div>
      </div>
      <section class="card open-editor-shell">
        <aside class="open-editor-left">
          <h3>题目内容</h3>
          ${renderProblemMetaTags(problem)}
          <article class="open-problem-section">
            <h4>描述</h4>
            <div class="open-problem-markdown">${descriptionHtml}</div>
          </article>
        </aside>
        <aside class="open-editor-explorer">
          <div class="open-editor-explorer-head">
            <div>
              <h3>工程目录</h3>
              <p>按目录展开查看工程文件</p>
            </div>
            <button type="button" class="open-editor-explorer-toggle" data-action="toggle-explorer" title="收起目录">
              <span class="open-editor-explorer-toggle-icon" aria-hidden="true"></span>
            </button>
          </div>
          <div class="open-editor-explorer-body">
            ${renderExplorerTree()}
          </div>
        </aside>
        <section class="open-editor-right">
          <div class="open-editor-file-head">
            <div class="open-editor-file-head-main">
              <details class="open-editor-mobile-tree">
                <summary class="open-editor-mobile-tree-summary">
                  <span class="open-editor-mobile-tree-title">工程目录</span>
                  <span class="open-editor-mobile-tree-value" data-role="mobile-tree-value">${escapeHtml(
                    defaultFileItem?.tabLabel || defaultFileItem?.baseLabel || defaultFileItem?.fullLabel || '选择文件'
                  )}</span>
                  <span class="open-editor-mobile-tree-caret" aria-hidden="true"></span>
                </summary>
                <div class="open-editor-mobile-tree-menu">
                  ${renderExplorerTree()}
                </div>
              </details>
              <div class="open-editor-file-tab-row">
                <button type="button" class="open-editor-inline-toggle" data-action="toggle-explorer" title="展开目录" hidden>
                  <span class="open-editor-explorer-toggle-icon" aria-hidden="true"></span>
                </button>
                <div class="open-editor-file-tabs" data-role="file-tabs">
                </div>
              </div>
            </div>
            <div class="open-editor-code-icons">
              <button type="button" class="open-inline-icon-btn" data-action="scroll-code-top" title="滚动到顶部">↺</button>
              <button type="button" class="open-inline-icon-btn" data-action="copy-current-code" title="复制当前文件">⧉</button>
            </div>
          </div>
          <div class="open-editor-code-wrap">
            <div id="editor-main" class="open-editor-monaco" aria-label="Ascend C 代码编辑器">
              <div class="open-editor-monaco-loading">正在加载代码编辑器…</div>
            </div>
          </div>
        </section>
      </section>
    </main>`,
    { top: topNav }
  );

  return {
    html,
    async bind() {
      if (prevEditorClickHandler) {
        app.removeEventListener('click', prevEditorClickHandler);
        prevEditorClickHandler = null;
      }
      if (prevEditorKeydownHandler) {
        app.removeEventListener('keydown', prevEditorKeydownHandler);
        prevEditorKeydownHandler = null;
      }
      const editorNode = app.querySelector('#editor-main');
      const mobileTreeNode = app.querySelector('.open-editor-mobile-tree');
      const mobileTreeValueNode = app.querySelector('[data-role="mobile-tree-value"]');
      const shellNode = app.querySelector('.open-editor-shell');
      const fileTabsNode = app.querySelector('[data-role="file-tabs"]');
      const inlineExplorerToggleNode = app.querySelector('.open-editor-inline-toggle');
      const codeState = Object.fromEntries(files.map((file) => [file.key, file.content || '']));
      let activeFile = defaultFile;
      let explorerCollapsed = false;
      const openFileKeys = defaultFile ? [defaultFile] : files[0] ? [files[0].key] : [];
      let draftDirty = false;
      let draftAutoSaveTimer = 0;
      let monacoSession = null;

      const findFileMeta = (fileKey) => files.find((item) => item.key === fileKey) || null;
      const isFileEditable = (fileKey) => { const meta = findFileMeta(fileKey); return meta !== null && meta.editable !== false; };
      const isActiveFileEditable = () => isFileEditable(activeFile);
      const applyReadonlyState = () => {
        if (!editorNode) return;
        const readonly = !activeFile || !isActiveFileEditable();
        editorNode.classList.toggle('is-readonly', readonly);
        if (shellNode) {
          shellNode.classList.toggle('is-current-file-readonly', readonly);
        }
      };

      const syncExpandedFolderUi = () => {
        app.querySelectorAll('[data-action="toggle-folder"]').forEach((btn) => {
          const isOpen = expandedFolderTokens.has(btn.dataset.folderToken);
          btn.classList.toggle('is-open', isOpen);
          btn.setAttribute('aria-expanded', isOpen ? 'true' : 'false');
        });
        app.querySelectorAll('[data-folder-children]').forEach((node) => {
          node.hidden = !expandedFolderTokens.has(node.dataset.folderChildren);
        });
      };

      const syncActiveFileUi = () => {
        const activeFileMeta = findFileMeta(activeFile);
        app.querySelectorAll('[data-action="switch-file"]').forEach((btn) => {
          btn.classList.toggle('active', btn.dataset.file === activeFile);
          btn.classList.toggle('is-readonly', !isFileEditable(btn.dataset.file));
        });
        if (mobileTreeValueNode && activeFileMeta) {
          mobileTreeValueNode.textContent = activeFileMeta.tabLabel || activeFileMeta.baseLabel || activeFileMeta.fullLabel;
        }
        applyReadonlyState();
      };

      const renderOpenFileTabs = () => {
        if (!fileTabsNode) return;
        if (!openFileKeys.length) {
          fileTabsNode.innerHTML = '<div class="open-editor-file-tab-empty">暂无打开文件</div>';
          return;
        }
        const allowClose = openFileKeys.length > 1;
        fileTabsNode.innerHTML = openFileKeys
          .map((fileKey) => {
            const fileMeta = findFileMeta(fileKey);
            if (!fileMeta) return '';
            const readonlyClass = fileMeta.editable === false ? ' is-readonly' : '';
            return `<div class="open-editor-file-tab ${fileKey === activeFile ? 'active' : ''}${readonlyClass}">
              <button type="button" class="open-editor-file-tab-trigger" data-action="switch-file" data-file="${escapeHtml(fileKey)}" title="${escapeHtml(
                fileMeta.fullLabel
              )}">${escapeHtml(fileMeta.tabLabel)}</button>
              ${
                allowClose
                  ? `<button type="button" class="open-editor-file-tab-close" data-action="close-file" data-file="${escapeHtml(fileKey)}" title="关闭 ${escapeHtml(
                      fileMeta.tabLabel
                    )}" aria-label="关闭 ${escapeHtml(fileMeta.tabLabel)}">×</button>`
                  : ''
              }
            </div>`;
          })
          .join('');
      };

      const syncExplorerUi = () => {
        if (shellNode) {
          shellNode.classList.toggle('is-explorer-collapsed', explorerCollapsed);
        }
        if (inlineExplorerToggleNode) {
          inlineExplorerToggleNode.hidden = !explorerCollapsed;
          inlineExplorerToggleNode.style.display = explorerCollapsed ? 'inline-flex' : 'none';
        }
        app.querySelectorAll('[data-action="toggle-explorer"]').forEach((btn) => {
          btn.classList.toggle('is-collapsed', explorerCollapsed);
          btn.title = explorerCollapsed ? '展开目录' : '收起目录';
          btn.setAttribute('aria-expanded', explorerCollapsed ? 'false' : 'true');
        });
        renderOpenFileTabs();
      };

      const clearDraftAutoSave = () => {
        if (draftAutoSaveTimer) {
          window.clearTimeout(draftAutoSaveTimer);
          draftAutoSaveTimer = 0;
        }
      };

      function writeBackCurrent() {
        if (!activeFile || !isActiveFileEditable()) return;
        if (monacoSession) codeState[activeFile] = monacoSession.getValue(activeFile);
      }

      function switchFile(nextFile) {
        if (!nextFile || !findFileMeta(nextFile)) return;
        writeBackCurrent();
        if (!openFileKeys.includes(nextFile)) {
          openFileKeys.push(nextFile);
        }
        activeFile = nextFile;
        defaultFile = nextFile;
        (ancestorsByKey[activeFile] || []).forEach((token) => expandedFolderTokens.add(token));
        monacoSession?.setActiveFile(activeFile);
        applyReadonlyState();
        syncExpandedFolderUi();
        renderOpenFileTabs();
        syncActiveFileUi();
        if (mobileTreeNode) mobileTreeNode.open = false;
      }

      function closeFile(fileKey) {
        const targetIndex = openFileKeys.indexOf(fileKey);
        if (targetIndex < 0 || openFileKeys.length === 1) return;
        const wasActive = activeFile === fileKey;
        openFileKeys.splice(targetIndex, 1);

        if (wasActive) {
          const nextFile = openFileKeys[targetIndex] || openFileKeys[targetIndex - 1] || openFileKeys[0];
          switchFile(nextFile);
          return;
        }

        renderOpenFileTabs();
      }

      applyReadonlyState();
      syncExpandedFolderUi();
      syncExplorerUi();
      syncActiveFileUi();

      const collectProjectFiles = () =>
        files.map((file) => ({
          path: file.path || file.key,
          content: codeState[file.key] || '',
          editable: file.editable !== false
        }));
      const collectEditableFiles = () => collectProjectFiles().filter((file) => file.editable);
      const collectPayload = () => {
        const projectFiles = collectProjectFiles();
        return {
          problemId,
          files: collectEditableFiles().map(({ path, content }) => ({ path, content })),
          ...projectFilesToLegacyPayload(projectFiles)
        };
      };

      const saveDraft = ({ silent = true } = {}) => {
        writeBackCurrent();
        const payload = collectPayload();
        try {
          localStorage.setItem(draftKey, JSON.stringify(payload));
          draftDirty = false;
          clearDraftAutoSave();
          return true;
        } catch (error) {
          if (!silent) showToast(error?.message || '草稿保存失败', 'error');
          return false;
        }
      };

      const markDraftDirty = () => {
        draftDirty = true;
      };

      const scheduleDraftSave = () => {
        clearDraftAutoSave();
        draftAutoSaveTimer = window.setTimeout(() => {
          if (draftDirty) saveDraft({ silent: true });
        }, 1200);
      };

      const { createAscendMonacoSession } = await import('../../editor/monaco-adapter.js');
      if (!editorNode?.isConnected) return undefined;
      monacoSession = await createAscendMonacoSession({
        container: editorNode,
        files,
        activeFile,
        onDidChange(fileKey, value) {
          if (!isFileEditable(fileKey)) return;
          codeState[fileKey] = value;
          markDraftDirty();
          scheduleDraftSave();
        },
        onSaveDraft() {
          saveDraft({ silent: true });
        }
      });
      if (!editorNode.isConnected) {
        monacoSession.dispose();
        monacoSession = null;
        return undefined;
      }
      applyReadonlyState();

      const submitBtn = app.querySelector('[data-action="submit-code"]');
      const downloadTemplateBtn = app.querySelector('[data-action="download-template-project"]');
      if (downloadTemplateBtn) {
        downloadTemplateBtn.addEventListener('click', async () => {
          downloadTemplateBtn.disabled = true;
          downloadTemplateBtn.textContent = '打包中…';
          try {
            const result = await downloadApiFile(`/api/problems/${problemId}/package`, {
              query: { userId: state.user._id }
            });
            showToast(`${result.fileName || '工程包'} 已开始下载`);
          } catch (error) {
            showToast(extractApiErrorMessage(error, '下载空工程失败'), 'error');
          } finally {
            downloadTemplateBtn.disabled = false;
            downloadTemplateBtn.textContent = '下载空工程';
          }
        });
      }

      if (submitBtn) {
        const getGroupJoinHint = (error) => {
          const data = error?.payload?.data;
          if (data && data.groupId) {
            return { groupId: data.groupId, allowJoin: data.allowJoin };
          }
          return null;
        };

        const handleGroupJoinFlow = async (joinHint, submitBtn) => {
          submitBtn.disabled = false;
          submitBtn.textContent = '提交代码';
          if (joinHint.allowJoin !== false) {
            if (!state.user?._id) {
              showToast('登录状态已失效，请重新登录', 'error');
              navTo('/auth/login', { returnUrl: location.hash.slice(1) || '/' });
              return;
            }
            if (!window.confirm('您不在该小组中，是否加入？')) return;
            try {
              submitBtn.disabled = true;
              submitBtn.textContent = '加入中…';
              const groupId = String(joinHint.groupId);
              await api(`/api/groups/${groupId}/users`, {
                method: 'POST',
                // [组内昵称] 加入不默认填平台身份，留空由展示层回退
                data: {
                  userId: state.user._id,
                  // [过渡兼容] 旧后端必填 nickname（新后端忽略），同窗发布约束解除后可移除
                  nickname: state.user?.nickname || `用户${state.user?.ID}`
                }
              });
              showToast('加入成功，请重新提交');
              try { clearGroupCache(groupId); } catch (e) { console.warn('[editor] clearGroupCache failed', e); }
            } catch (joinError) {
              if (joinError.status === 409) {
                showToast('您已在该小组中，请重新提交', 'info');
              } else if (joinError.status === 401) {
                showToast('登录状态已失效，请重新登录', 'error');
                navTo('/auth/login', { returnUrl: location.hash.slice(1) || '/' });
              } else if (joinError.status === 403) {
                if (joinError?.payload?.code === 'GROUP_JOIN_NOT_ALLOWED') {
                  showToast('该小组不支持自由加入，请联系管理员将您加入', 'error');
                } else {
                  showToast('加入小组失败，权限不足', 'error');
                }
              } else {
                showToast('加入小组失败，请稍后重试或联系管理员', 'error');
              }
            }
          } else {
            showToast('该小组不支持自由加入，请联系管理员将您加入', 'error');
          }
        };

        submitBtn.addEventListener('click', async () => {
          writeBackCurrent();
          clearDraftAutoSave();
          submitBtn.disabled = true;
          submitBtn.textContent = '提交中…';
          try {
            const payload = {
              ...collectPayload(),
              userId: state.user?._id
            };
            const result = await api('/api/submissions/submit', {
              method: 'POST',
              data: payload
            });
            try { localStorage.setItem(draftKey, JSON.stringify(collectPayload())); } catch {}
            draftDirty = false;
            showToast('提交成功');
            try { clearContestStatsCache(contestId); } catch (e) { console.warn('[editor] clearContestStatsCache failed', e); }
            let nextSubmissionId = String(
              result?.data?.submissionId
                || ''
            ).trim();
            if (nextSubmissionId) {
              state.submissionContextCache.set(String(nextSubmissionId), {
                groupId: contextGroupId || String(contest.group?._id || contest.group_id || ''),
                contestId: contextContestId || contestId,
                problemId: problemObjectId,
                problemToken,
                submissionId: String(nextSubmissionId)
              });
              navTo(
                inGroupSpace
                  ? groupProblemSubmissionScopedPath(contextGroupRef, contextContestRef, problemRouteRef, nextSubmissionId)
                  : problemSubmissionPath(editorGroupRef, contestId || contest, problemRouteRef, nextSubmissionId)
              );
            } else {
              navTo(
                inGroupSpace
                  ? groupProblemScopedPath(contextGroupRef, contextContestRef, problemRouteRef, 'content')
                  : problemPath(editorGroupRef, contestId || contest, problemRouteRef, 'content')
              );
            }
          } catch (error) {
            const joinHint = getGroupJoinHint(error);
            if (joinHint) {
              await handleGroupJoinFlow(joinHint, submitBtn);
            } else if (!isTimeoutLikeError(error)) {
              showToast(error.message || '提交失败', 'error');
            }
          } finally {
            submitBtn.disabled = false;
            submitBtn.textContent = '提交代码';
          }
        });
      }

      const validateNewFileName = (fileName, dir) => {
        const trimmed = String(fileName || '').trim();
        if (!trimmed) return { ok: false, msg: '文件名不能为空' };
        if (isNpuKernelDev && dir === '') {
          if (!NPU_KERNEL_DEV_FILENAME_PATTERN_FE.test(trimmed)) {
            return { ok: false, msg: '只允许 .asc 和 .h 文件，名称只能含字母、数字、下划线、连字符和点' };
          }
          if (NPU_KERNEL_DEV_PROTECTED_FILES_FE.has(trimmed)) {
            return { ok: false, msg: '该文件是模板保护文件，不可覆盖' };
          }
          if (files.some((f) => (f.path || f.key) === trimmed)) {
            return { ok: false, msg: '已存在同名文件' };
          }
          return { ok: true, name: trimmed, fullPath: trimmed };
        }
        if (!USER_CREATED_FILENAME_PATTERN_FE.test(trimmed)) {
          return { ok: false, msg: '只允许 .h 和 .cpp 文件，名称只能含字母、数字、下划线、连字符和点，且须以字母、数字或下划线开头' };
        }
        const fullPath = `${dir}/${trimmed}`;
        if (files.some((f) => (f.path || f.key) === fullPath)) {
          return { ok: false, msg: '该目录下已存在同名文件' };
        }
        return { ok: true, name: trimmed, fullPath };
      };

      const rebuildFileTree = () => {
        const result = buildEditorFileTree(files, templateTopDirs);
        fileTreeNodes = result.nodes;
        ancestorsByKey = result.ancestorsByKey;
        const treeHtml = renderExplorerTree();
        const treeBody = app.querySelector('.open-editor-explorer-body');
        if (treeBody) {
          treeBody.innerHTML = treeHtml;
        }
        const mobileTreeMenu = app.querySelector('.open-editor-mobile-tree-menu');
        if (mobileTreeMenu) {
          mobileTreeMenu.innerHTML = treeHtml;
        }
        syncExpandedFolderUi();
        syncActiveFileUi();
      };

      const createUserFile = (dir) => {
        if (isNpuKernelDev && dir === '') {
          // Root-level creation for npu_kernel_dev
        } else if (!EDITABLE_DIRS_FOR_CREATE.has(dir) || !templateTopDirs.has(dir)) {
          showToast('该目录不可创建文件', 'error');
          return;
        }
        const userCreatedCount = files.filter((f) => f.userCreated).length;
        if (userCreatedCount >= MAX_USER_CREATED_FILES_FE) {
          showToast(`自定义文件数量已达上限（最多 ${MAX_USER_CREATED_FILES_FE} 个）`, 'error');
          return;
        }
        const promptMsg = (isNpuKernelDev && dir === '')
          ? '新建文件（仅 .asc 或 .h）'
          : `在 ${dir}/ 下新建文件（仅 .h 或 .cpp）`;
        const fileName = window.prompt(promptMsg);
        if (!fileName) return;
        const validation = validateNewFileName(fileName, dir);
        if (!validation.ok) {
          showToast(validation.msg, 'error');
          return;
        }
        const newFile = {
          key: validation.fullPath,
          path: validation.fullPath,
          label: validation.fullPath,
          content: '',
          editable: true,
          userCreated: true
        };
        files = normalizeEditorFiles([...files, newFile]);
        codeState[validation.fullPath] = '';
        monacoSession?.addFile(newFile);
        expandedFolderTokens.add(encodeURIComponent(dir));
        rebuildFileTree();
        switchFile(validation.fullPath);
        markDraftDirty();
        scheduleDraftSave();
        showToast(`已创建 ${validation.fullPath}`);
      };

      const deleteUserFile = (fileKey) => {
        const fileMeta = files.find((f) => f.key === fileKey);
        if (!fileMeta || !fileMeta.userCreated) return;
        if (!window.confirm(`确认删除 ${fileKey}？`)) return;
        writeBackCurrent();
        files = files.filter((f) => f.key !== fileKey);
        delete codeState[fileKey];
        monacoSession?.removeFile(fileKey);
        const openIdx = openFileKeys.indexOf(fileKey);
        if (openIdx >= 0) {
          openFileKeys.splice(openIdx, 1);
        }
        const wasActive = activeFile === fileKey;
        if (wasActive) {
          activeFile = '';
          defaultFile = '';
        }
        rebuildFileTree();
        if (wasActive) {
          const nextFile = openFileKeys[0] || files[0]?.key || '';
          if (nextFile) {
            switchFile(nextFile);
            monacoSession?.focus();
          } else {
            renderOpenFileTabs();
            applyReadonlyState();
            monacoSession?.focus();
          }
        } else {
          renderOpenFileTabs();
          monacoSession?.focus();
        }
        if (mobileTreeNode) mobileTreeNode.open = false;
        markDraftDirty();
        scheduleDraftSave();
        showToast(`已删除 ${fileKey}`);
      };

      prevEditorClickHandler = (event) => {
        if (!editorNode || !editorNode.isConnected) return;
        const deleteFileBtn = event.target.closest('[data-action="delete-file"]');
        if (deleteFileBtn) {
          event.preventDefault();
          event.stopPropagation();
          deleteUserFile(deleteFileBtn.dataset.file);
          return;
        }

        const createFileBtn = event.target.closest('[data-action="create-file"]');
        if (createFileBtn) {
          event.preventDefault();
          event.stopPropagation();
          createUserFile(createFileBtn.dataset.folder);
          return;
        }

        const closeFileBtn = event.target.closest('[data-action="close-file"]');
        if (closeFileBtn) {
          event.preventDefault();
          closeFile(closeFileBtn.dataset.file);
          return;
        }

        const toggleExplorerBtn = event.target.closest('[data-action="toggle-explorer"]');
        if (toggleExplorerBtn) {
          event.preventDefault();
          explorerCollapsed = !explorerCollapsed;
          syncExplorerUi();
          return;
        }

        const toggleFolderBtn = event.target.closest('[data-action="toggle-folder"]');
        if (toggleFolderBtn) {
          event.preventDefault();
          const token = toggleFolderBtn.dataset.folderToken;
          if (!token) return;
          if (expandedFolderTokens.has(token)) {
            expandedFolderTokens.delete(token);
          } else {
            expandedFolderTokens.add(token);
          }
          syncExpandedFolderUi();
          return;
        }

        const switchFileBtn = event.target.closest('[data-action="switch-file"]');
        if (switchFileBtn) {
          event.preventDefault();
          switchFile(switchFileBtn.dataset.file);
        }
      };
      app.addEventListener('click', prevEditorClickHandler);

      prevEditorKeydownHandler = (event) => {
        if (!editorNode || !editorNode.isConnected) return;
        if (event.key !== 'Enter' && event.key !== ' ') return;
        if (event.target.tagName === 'BUTTON') return;
        const roleBtn = event.target.closest('[role="button"][data-action]');
        if (!roleBtn) return;
        event.preventDefault();
        roleBtn.click();
      };
      app.addEventListener('keydown', prevEditorKeydownHandler);

      const toTopBtn = app.querySelector('[data-action="scroll-code-top"]');
      if (toTopBtn) {
        toTopBtn.addEventListener('click', () => {
          monacoSession?.scrollToTop();
        });
      }

      const copyCurrentBtn = app.querySelector('[data-action="copy-current-code"]');
      if (copyCurrentBtn) {
        copyCurrentBtn.addEventListener('click', async () => {
          try {
            const copied = await copyTextToClipboard(monacoSession?.getValue(activeFile) || '');
            if (!copied) {
              showToast('复制失败', 'error');
              return;
            }
            showToast('当前文件已复制');
          } catch {
            showToast('复制失败', 'error');
          }
        });
      }

      return () => {
        clearDraftAutoSave();
        if (draftDirty) saveDraft({ silent: true });
        if (prevEditorClickHandler) {
          app.removeEventListener('click', prevEditorClickHandler);
          prevEditorClickHandler = null;
        }
        if (prevEditorKeydownHandler) {
          app.removeEventListener('keydown', prevEditorKeydownHandler);
          prevEditorKeydownHandler = null;
        }
        monacoSession?.dispose();
        monacoSession = null;
      };
    }
  };
}

  return {
    renderProblemEditor
  };
}
