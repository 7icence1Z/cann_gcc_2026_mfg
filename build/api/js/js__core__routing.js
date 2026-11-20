export function createRoutingTools(deps) {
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
    stripAppBasePath,
    withAppBasePath,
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

let runtimeRoutes = [];
let renderApp = () => {};

function configureRoutingRuntime(options = {}) {
  if (Array.isArray(options.routes)) {
    runtimeRoutes = options.routes;
  }
  if (typeof options.render === 'function') {
    renderApp = options.render;
  }
}

function rerenderApp() {
  return renderApp();
}

function matchRoute(path) {
  for (const route of runtimeRoutes) {
    const params = {};
    const patternParts = route.pattern.split('/').filter(Boolean);
    const pathParts = path.split('/').filter(Boolean);

    if (patternParts.length !== pathParts.length) {
      continue;
    }

    let ok = true;
    for (let i = 0; i < patternParts.length; i += 1) {
      const p = patternParts[i];
      const v = pathParts[i];
      if (p.startsWith(':')) {
        params[p.slice(1)] = decodeURIComponent(v);
      } else if (p !== v) {
        ok = false;
        break;
      }
    }

    if (ok) {
      return { ...route, params };
    }
  }
  return null;
}

function navToHref(href, options = {}) {
  const resolved = resolveAppHref(href) || withAppBasePath('/home');
  const currentHref = `${normalizePath(location.pathname || '/')}${location.search || ''}`;
  const method = options.replace ? 'replaceState' : 'pushState';
  if (resolved !== currentHref) {
    history[method](null, '', resolved);
  }
  renderApp();
}

function navTo(path, query = undefined, options = {}) {
  navToHref(hashPath(path, query), options);
}

function bindFrontPagerControls() {
  app.querySelectorAll('.front-pager').forEach((pager) => {
    if (pager.dataset.bound === '1') return;
    pager.dataset.bound = '1';

    const routePath = pager.dataset.route || '/home';
    const normalizedRoutePath = routePath;
    const maxPages = Math.max(1, Number(pager.dataset.pages || 1));
    const currentPage = Math.max(1, Number(pager.dataset.current || 1));
    let baseQuery = {};
    try {
      baseQuery = JSON.parse(decodeURIComponent(pager.dataset.baseQuery || '%7B%7D'));
    } catch {
      baseQuery = {};
    }

    const sizeSelect = pager.querySelector('[data-action="front-pager-size"]');
    const goInput = pager.querySelector('[data-action="front-pager-go"]');

    if (sizeSelect) {
      sizeSelect.addEventListener('change', () => {
        const nextSize = Math.max(1, Number(sizeSelect.value || pager.dataset.size || 20));
        navTo(normalizedRoutePath, compact({ ...baseQuery, page: 1, size: nextSize }));
      });
    }

    if (goInput) {
      const commit = () => {
        const raw = String(goInput.value || '').trim();
        if (!raw) {
          goInput.value = '';
          return;
        }
        const parsed = Number(raw);
        if (!Number.isFinite(parsed)) {
          goInput.value = '';
          return;
        }
        const target = Math.min(maxPages, Math.max(1, Math.floor(parsed)));
        const nextSize = Math.max(1, Number(sizeSelect?.value || pager.dataset.size || 20));
        if (target === currentPage) {
          goInput.value = String(currentPage);
          return;
        }
        navTo(normalizedRoutePath, compact({ ...baseQuery, page: target, size: nextSize }));
      };

      goInput.addEventListener('keydown', (event) => {
        if (event.key === 'Enter') {
          event.preventDefault();
          commit();
        }
      });
      goInput.addEventListener('blur', commit);
    }
  });
}

function convertLegacyHashHref(href) {
  if (!href || !href.startsWith('#/')) return href;
  const raw = href.slice(1);
  const [pathRaw, searchRaw = ''] = raw.split('?');
  const path = normalizePath(pathRaw);
  const query = Object.fromEntries(new URLSearchParams(searchRaw));
  const seg = path.split('/').filter(Boolean);

  if (path === '/home' && ('q' in query || 'page' in query || 'size' in query)) {
    return hashPath('/problems', query);
  }
  if (path === '/auth/register-email') {
    return hashPath('/auth/register', { mode: 'email' });
  }
  if (path === '/auth/register-phone') {
    return hashPath('/auth/register', { mode: 'email' });
  }

  if (seg[0] === 'group-admin' && seg.length >= 3) {
    const gid = decodeURIComponent(seg[1]);
    const section = seg[2];
    if (section === 'contest' && seg.length >= 4) {
      const cid = decodeURIComponent(seg[3]);
      const tab = String(query.tab || '').trim().toLowerCase();
      const action = String(query.action || '').trim().toLowerCase();
      const problemName = String(query.problemName || '').trim();
      const nextQuery = { ...query };
      delete nextQuery.tab;
      delete nextQuery.action;
      delete nextQuery.problemName;

      if (action === 'add') {
        return hashPath(groupAdminContestPath(gid, cid, 'add'), nextQuery);
      }
      if (action === 'edit' && problemName) {
        return hashPath(groupAdminContestPath(gid, cid, `edit/${pathSeg(problemName)}`), nextQuery);
      }
      if (tab === 'problems') {
        return hashPath(groupAdminContestPath(gid, cid, 'problems'), nextQuery);
      }
      if (!tab || tab === 'settings') {
        return hashPath(groupAdminContestPath(gid, cid), nextQuery);
      }
      return hashPath(groupAdminContestPath(gid, cid), { ...nextQuery, tab });
    }
    if (section === 'contests' && String(query.create || '') === '1') {
      const token = preferredToken(groupFromId(gid) || gid, 'group');
      return hashPath(`/${pathSeg(token)}/admin/contests/new`);
    }
    return hashPath(groupAdminPath(gid, section === 'contests' ? 'contests' : section), query);
  }

  if (seg[0] === 'group' && seg.length >= 2) {
    const gid = decodeURIComponent(seg[1]);
    if (seg.length === 2) {
      return hashPath(groupPath(gid), query);
    }
    if (seg[2] === 'contest' && seg.length >= 4) {
      const cid = decodeURIComponent(seg[3]);
      const tab = String(query.tab || '').toLowerCase();
      const nextQuery = { ...query };
      delete nextQuery.tab;
      return hashPath(contestPathWithTab(gid, cid, tab || 'problems'), nextQuery);
    }
    if (seg[2] === 'problems') {
      const nextQuery = { ...query };
      if (nextQuery.contest) {
        const cid = decodeURIComponent(String(nextQuery.contest));
        const contest = contestFromId(cid);
        nextQuery.contest = preferredToken(contest || cid, 'contest');
      }
      return hashPath(`${groupPath(gid)}/problems`, nextQuery);
    }
    if (seg[2] === 'contests') {
      return hashPath(`${groupPath(gid)}/contests`, query);
    }
  }

  if (seg[0] === 'contest' && seg[2] === 'registration') return hashPath(path, query);
  if (seg[0] === 'contest' && seg.length >= 2) {
    const cid = decodeURIComponent(seg[1]);
    const contest = contestFromId(cid);
    const gid = String(query.groupId || '').trim() || contestGroupId(contest);
    if (!gid) return hashPath(path, query);
    const tab = String(query.tab || '').toLowerCase();
    const nextQuery = { ...query };
    delete nextQuery.tab;
    delete nextQuery.groupId;
    return hashPath(contestPathWithTab(gid, cid, tab || 'problems'), nextQuery);
  }

  if (seg[0] === 'problem' && seg.length >= 2) {
    const pid = decodeURIComponent(seg[1]);
    const context = state.problemContextCache.get(String(pid)) || (
      query.groupId && query.contestId
        ? {
            groupId: String(query.groupId),
            contestId: String(query.contestId),
            problemId: String(query.problemId || pid)
          }
        : null
    );
    if (!context) return hashPath(path, query);
    const nextQuery = { ...query };
    delete nextQuery.tab;
    delete nextQuery.groupId;
    delete nextQuery.contestId;
    delete nextQuery.problemId;
    if (seg[2] === 'editor') {
      return hashPath(problemPath(context.groupId, context.contestId, pid, 'submit'), nextQuery);
    }
    const tab = String(query.tab || '').toLowerCase();
    if (tab === 'rank') {
      return hashPath(problemPath(context.groupId, context.contestId, pid, 'ranking'), nextQuery);
    }
    return hashPath(problemPath(context.groupId, context.contestId, pid, 'content'), nextQuery);
  }

  if (seg[0] === 'submission' && seg.length >= 2) {
    const sid = decodeURIComponent(seg[1]);
    const context = state.submissionContextCache.get(String(sid)) || (
      query.groupId && query.contestId && query.problemId
        ? {
            groupId: String(query.groupId),
            contestId: String(query.contestId),
            problemId: String(query.problemId)
          }
        : null
    );
    if (!context) return hashPath(path, query);
    const nextQuery = { ...query };
    delete nextQuery.groupId;
    delete nextQuery.contestId;
    delete nextQuery.problemId;
    return hashPath(problemSubmissionPath(context.groupId, context.contestId, context.problemId, sid), nextQuery);
  }

  return hashPath(path, query);
}

function resolveAppHref(href) {
  const rawHref = String(href || '').trim();
  if (!rawHref) return '';
  if (
    rawHref.startsWith('javascript:')
    || rawHref.startsWith('mailto:')
    || rawHref.startsWith('tel:')
    || rawHref.startsWith('#')
  ) {
    return rawHref.startsWith('#/') ? (convertLegacyHashHref(rawHref) || '') : '';
  }
  const rewritten = convertLegacyHashHref(rawHref) || rawHref;
  try {
    const parsed = new URL(rewritten, window.location.origin);
    if (parsed.origin !== window.location.origin) return '';
    const routePath = stripAppBasePath(parsed.pathname || '/home');
    if (routePath.startsWith('/api/')) return '';
    return hashPath(routePath || '/home', Object.fromEntries(parsed.searchParams));
  } catch {
    return '';
  }
}

function rewriteProjectLinks() {
  app.querySelectorAll('a[href]').forEach((anchor) => {
    const href = anchor.getAttribute('href');
    const rewritten = resolveAppHref(href);
    if (!rewritten) return;
    if (rewritten !== href) {
      anchor.setAttribute('href', rewritten);
    }
    if (anchor.dataset.routeBound === '1') return;
    anchor.dataset.routeBound = '1';
    anchor.addEventListener('click', (event) => {
      if (event.defaultPrevented) return;
      if (event.button !== 0) return;
      if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
      if (anchor.target && anchor.target !== '_self') return;
      if (anchor.hasAttribute('download')) return;
      event.preventDefault();
      navToHref(rewritten);
    });
  });
}

  return {
    configureRoutingRuntime,
    rerenderApp,
    matchRoute,
    navToHref,
    navTo,
    bindFrontPagerControls,
    convertLegacyHashHref,
    resolveAppHref,
    rewriteProjectLinks
  };
}
