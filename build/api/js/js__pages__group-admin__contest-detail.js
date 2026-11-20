import {
  appendJudgeMachineIds,
  buildProblemMachineSelectionState,
  inheritCompatibleMachines,
  formatJudgeSyncFailureMessage,
  toggleMachineSelection,
} from '../../services/judge-machine-selection.js';
import { createTheoryExamModal } from './theory-exam-modal.js';
import { mountProblemAppendFields } from './problem-append-fields.js';
import { showConfirm } from '../theory-constants.js';
import { buildDefaultScoringRules } from '../scoring-rules-content.js';
import { renderRegistrationConfig, readLocalRegistrationConfig, bindRegistrationConfig } from '../../services/registration-form.js';
import { createModalTabTrap } from '../../services/modal.js';
import { createContestRegistrationPages } from '../contest-registration.js';

let prevContestDetailKeydownHandler = null;
let prevContestDetailSubmitHandler = null;

const escapeSubmissionBanHtml = (value) => String(value ?? '')
  .replaceAll('&', '&amp;')
  .replaceAll('<', '&lt;')
  .replaceAll('>', '&gt;')
  .replaceAll('"', '&quot;')
  .replaceAll("'", '&#39;');

export function submissionBanRecordScopeLabel(scope) {
  return {
    problem: '封禁题目提交',
    contest: '封禁赛事提交',
    contest_remove: '封禁赛事提交并移出赛事'
  }[String(scope || '')] || '-';
}

const submissionBanIdentityLabel = (user) => {
  if (!user || typeof user !== 'object') return '-';
  return user.nickname
    || user.gitcode_username
    || user.huawei_username
    || (user.ID ? `用户 #${user.ID}` : '-');
};

export function renderSubmissionBanRecordRow(record, formatDate = (value) => String(value || '-')) {
  const problemLabel = record?.scope === 'problem'
    ? record?.problem?.title || record?.problem?.name || (record?.problem?.ID ? `题目 #${record.problem.ID}` : '-')
    : '整个赛事';
  const removedTeamLabel = record?.removed_team
    ? record.removed_team.team_name || record.removed_team.team_id || '-'
    : '-';
  const affectedCount = Math.max(0, Number(record?.affected_submission_count) || 0);
  const operationStatus = String(record?.operation_status || 'completed');
  const scopeLabel = `${submissionBanRecordScopeLabel(record?.scope)}${
    operationStatus === 'pending' ? '（处理中）' : operationStatus === 'failed' ? '（失败）' : ''
  }`;

  return `<tr>
    <td>${escapeSubmissionBanHtml(formatDate(record?.create_time))}</td>
    <td>${escapeSubmissionBanHtml(submissionBanIdentityLabel(record?.operator))}</td>
    <td>${escapeSubmissionBanHtml(submissionBanIdentityLabel(record?.target))}</td>
    <td title="${escapeSubmissionBanHtml(record?.error_message || '')}">${escapeSubmissionBanHtml(scopeLabel)}</td>
    <td>${escapeSubmissionBanHtml(problemLabel)}</td>
    <td>${affectedCount}</td>
    <td>${escapeSubmissionBanHtml(removedTeamLabel)}</td>
  </tr>`;
}

export function createGroupAdminContestDetailPages(deps) {
  const {
    app,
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
    resolveProblemTemplateValue,
    resolveProblemCannVersionValue,
    problemCannVersionOptionsFor,
    problemTemplateTagLabel,
    resolveProblemBaselineEnabled,
    renderProblemMetaSelectOptions,
    navTo,
    rerenderApp,
    compact,
    tokenMatchesEntity,
    tokenMatchesEntityStrict,
    preferredToken,
    pathSeg,
    contestPath,
    problemPath,
    groupAdminPath,
    groupAdminContestPath,
    adminOpenProblemsPath,
    adminOpenContestsPath,
    adminOpenContestPath,
    hashPath,
    escapeHtml,
    fmtDate,
    shellDefault,
    shellAdmin,
    shellGroupAdmin,
    pagination,
    toDateTimeLocalInput,
    parseDateTimeLocal,
    renderPager,
    api,
    downloadApiFile,
    triggerBlobDownload,
    extractApiErrorMessage,
    showBlockingErrorModal,
    showToast,
    getContest,
    getUsersByObjectId,
    ensureAuthedUserPage,
    noPermissionHtml,
    ensureGroupAdminPage,
    openOverlayModal,
    closeOverlayModal,
    unlockBodyForModal,
    resolvePublicGroupOrGuard,
    normalizeLinkTokenInput,
    isValidUrlToken,
    isWebsiteAdminLocal,
    isContestScreenAdminRole,
    isContestSignupEnded,
    ictCompetitionStageLabel,
    gitcodeCompetitionStageLabel,
    FREEZE_DURATION_MIN,
    FREEZE_DURATION_MAX
  } = deps;

  const PROBLEM_TEMPLATE_OPTIONS_NO_THEORY = PROBLEM_TEMPLATE_OPTIONS.filter((o) => o.value !== 'theory_question');

  const { renderTheoryExamModalHTML, bindTheoryExamModal } = createTheoryExamModal({
    api, showToast, rerenderApp, escapeHtml,
    openOverlayModal, closeOverlayModal,
  });

async function renderGroupAdminContestDetail(ctx) {
  const inOpenAdminMode = String(ctx.path || '').startsWith('/admin/open-contest/');
  const inContestAdminMode = String(ctx.path || '').startsWith('/contest-admin/');
  let { groupId, contestId } = ctx.params;
  const tabRaw = String(ctx.query.tab || '').trim().toLowerCase();
  let tab = ['problems', 'settings', 'registration', 'logs', 'submission-bans'].includes(tabRaw) ? tabRaw : 'settings';
  const action = String(ctx.query.action || '').trim().toLowerCase();
  const keyword = String(ctx.query.q || '').trim().toLowerCase();
  const page = Math.max(1, Number(ctx.query.page || 1));
  const size = Math.max(1, Number(ctx.query.size || 20));
  let group = null;
  let contest = null;
  let managePermission = null;
  if (inContestAdminMode) {
    const auth = ensureAuthedUserPage();
    if (auth) return auth;
    contest = await getContest(contestId);
    const contestObjectId = String(contest?._id || contest?.id || contestId || '').trim();
    managePermission = await api(`/api/contests/${contestObjectId}/manage-permission`, {
      query: {}
    }).catch(() => null);
    if (!managePermission?.can_manage) {
      return {
        html: shellDefault(
          `<main class="page-main">${noPermissionHtml('你不是该开放赛事的管理员')}</main>`,
          { top: 'contests' }
        )
      };
    }
    groupId = String(contest.group_id || '');
    group = groupId ? await api(`/api/groups/${groupId}`).catch(() => null) : null;
    if (!group?.is_public || contest.ongoing) {
      return {
        html: shellDefault(
          `<main class="page-main">${noPermissionHtml('该入口仅用于开放赛事后台')}</main>`,
          { top: 'contests' }
        )
      };
    }
  } else if (inOpenAdminMode) {
    const guard = await resolvePublicGroupOrGuard('open-contests');
    if (guard.blocked) return guard.response;
    group = guard.publicGroup;
    groupId = guard.groupId;
  } else {
    const guard = await ensureGroupAdminPage(groupId, 'contests', { requireAdmin: true });
    if (guard.blocked) return guard.response;
    group = guard.group;
  }
  if (!contest) {
    contest = await getContest(contestId);
  }
  contestId = String(contest._id || contest.id || contestId || '').trim();
  if (!managePermission && state.user) {
    managePermission = await api(`/api/contests/${contestId}/manage-permission`, {
      query: {}
    }).catch(() => null);
  }
  const organizationMode = ['team', 'huawei_team', 'gitcode_team'].includes(String(contest.organization_mode || '').trim())
    ? String(contest.organization_mode).trim()
    : 'individual';
  const organizationModeLabel = {
    individual: '个人赛',
    team: '平台队伍赛',
    huawei_team: 'Huawei 队伍赛',
    gitcode_team: 'GitCode 队伍赛'
  }[organizationMode];
  const isExternalTeam = organizationMode === 'huawei_team' || organizationMode === 'gitcode_team';
  const hasLocalRegistration = !contest.ongoing && !isExternalTeam && contest.signup_required === true && contest.signup_mode === 'internal_form';
  if (tab === 'registration' && !hasLocalRegistration) tab = 'settings';
  const isGitCodeTeam = organizationMode === 'gitcode_team';
  const isHuaweiTeam = organizationMode === 'huawei_team';
  const huaweiContestTypeLabel = isHuaweiTeam
    ? (String(contest.huawei_contest_type || 'ict') === 'ascend_operator' ? '昇腾算子挑战赛' : 'ICT 大赛')
    : '';
  // [评审结论·第五轮 P3 裁定保留，第七轮修正注释前提] 空赛段显示有意不对称，勿"统一"：
  // GitCode 空 = 生效口径为不限赛程（两种来源：存量赛事的默认值 + 管理员显式不选，
  // 创建页有"不选 = 不限赛程"提示，此处标签回显确认生效口径——对存量默认值同样
  // 语义准确）；ICT 空赛段留空是多年生产行为，若也补"不限赛程"会使存量 ICT 赛事
  // 详情页无差别变化——回归风险且无功能收益。
  const competitionStageLabel = isHuaweiTeam && String(contest.huawei_contest_type || 'ict') === 'ict'
    ? ictCompetitionStageLabel(contest.competition_stage)
    : isGitCodeTeam
    ? (gitcodeCompetitionStageLabel(contest.competition_stage) || '不限赛程')
    : '';
  const showHuaweiCols = !isGitCodeTeam;
  const showGitCodeCols = !isHuaweiTeam;
  // [公开边界] 组内昵称列仅非公开组显示：公开赛事（开放赛事/开放题库）的表格与
  // 导出 CSV 保持与改动前逐字节一致，不受新增列影响
  // [失败方向] group 拉取失败(null)时向隐藏方向失败：保住"公开赛事逐字节不变"的承诺
  const showGroupNicknameCol = Boolean(group) && !group?.is_public;
  const rankingColspan = 6 + (showGroupNicknameCol ? 1 : 0) + (isExternalTeam ? 2 : 0) + (showGitCodeCols ? 2 : 0) + (showHuaweiCols ? 2 : 0) + (isHuaweiTeam ? 1 : 0);
  const isIctContest = isHuaweiTeam && String(contest.huawei_contest_type || 'ict') === 'ict';
  const signupEnded = isContestSignupEnded(contest);
  const teamInfoColspan = 4 + (showGroupNicknameCol ? 1 : 0) + (showGitCodeCols ? 2 : 0) + (showHuaweiCols ? 2 : 0) + (isHuaweiTeam ? 1 : 0) + (isIctContest ? 2 : 0);
  const contestAdminPath = `/contest-admin/${pathSeg(String(contest._id || contest.id || contestId || ''))}`;
  const groupAdminContestBase = inContestAdminMode
    ? contestAdminPath
    : inOpenAdminMode
      ? adminOpenContestPath(contest)
      : groupAdminContestPath(group, contest);
  const groupAdminBackPath = inContestAdminMode
    ? contestPath(group || groupId, contest)
    : inOpenAdminMode
    ? (contest.ongoing ? adminOpenProblemsPath() : adminOpenContestsPath())
    : groupAdminPath(group, contest.ongoing ? 'ongoing' : 'contests');
  const contestPublicPath = contestPath(group, contest);
  const contestLinkPrefix = (inOpenAdminMode || inContestAdminMode) ? '/public/' : `/${preferredToken(group || groupId, 'group')}/`;
  const problemLinkPrefix = `${contestLinkPrefix}${preferredToken(contest, contestId)}/`;
  const problemListPath = (inOpenAdminMode || inContestAdminMode) ? groupAdminContestBase : `${groupAdminContestBase}/problems`;
  const renderProblemTagPills = (problem) => {
    const isKirin = resolveProblemTemplateValue(problem) === 'npu_kirin_op';
    const tags = [
      ...(isKirin ? [`SOC版本：${problem?.soc_version || 'kirin9030'}`] : []),
      problemTemplateTagLabel(resolveProblemTemplateValue(problem)),
      ...(Array.isArray(problem?.tags) ? problem.tags : [])
    ];
    return tags.map((tag) => `<span class="pill ghost">${escapeHtml(tag)}</span>`).join(' ') || '-';
  };
  const isHcclProblemTemplate = (value) =>
    normalizeProblemMetaValue(PROBLEM_TEMPLATE_OPTIONS, value) === 'hccl';
  const validateProblemTemplateCann = (codeTemplate, cannVersion) => {
    if (codeTemplate === 'hccl' && cannVersion !== '9.1.0') {
      return 'HCCL算子工程只支持 CANN 9.1.0';
    }
    return '';
  };
  const bindProblemTemplateCannSelects = (form, cannVersionOptions = PROBLEM_CANN_VERSION_OPTIONS) => {
    const templateSelect = form?.code_template;
    const cannSelect = form?.cann_version;
    if (!templateSelect || !cannSelect) return;
    const setSelectOptions = (select, options, selectedValue) => {
      const normalized = normalizeProblemMetaValue(options, selectedValue);
      const nextValue = options.some((item) => item.value === normalized)
        ? normalized
        : options[0]?.value || '';
      select.innerHTML = renderProblemMetaSelectOptions(options, nextValue);
      select.value = nextValue;
    };
    const syncValues = () => {
      const codeTemplate = normalizeProblemMetaValue(PROBLEM_TEMPLATE_OPTIONS, templateSelect.value);
      const kirinGroups = form?.querySelectorAll('[data-kirin-group]') || [];
      const cannGroup = cannSelect.closest('.form-group');

      if (codeTemplate === 'npu_kirin_op') {
        if (cannGroup) cannGroup.style.display = 'none';
        form?.querySelectorAll('[data-iterations-group]').forEach((g) => { g.style.display = 'none'; });
        form?.querySelectorAll('[data-iterations-group] input').forEach((input) => { input.value = ''; input.required = false; });
        const kernelPatternGroup = form?.querySelector('[data-kernel-pattern-group]');
        const mixRatioGroup = form?.querySelector('[data-mix-ratio-group]');
        if (kernelPatternGroup) kernelPatternGroup.style.display = 'none';
        if (mixRatioGroup) mixRatioGroup.style.display = 'none';
        kirinGroups.forEach((el) => { el.style.display = 'block'; });
        const socSelect = form?.querySelector('select[name="soc_version"]');
        if (socSelect) setSelectOptions(socSelect, PROBLEM_SOC_VERSION_OPTIONS, socSelect.value || 'kirin9030');
        // 麒麟算子模板的 cann_version 即 DDK 版本（6.x 家族），创建仅 6.1.1.0
        const hasKirinOptions = cannVersionOptions.some((item) => String(item.value || '').startsWith('6.'));
        setSelectOptions(cannSelect, hasKirinOptions ? cannVersionOptions : PROBLEM_KIRIN_CANN_VERSION_OPTIONS, cannSelect.value || '6.1.1.0');
        form?.querySelectorAll('[data-file-for]').forEach((group) => {
          const fileFor = group.getAttribute('data-file-for');
          const shouldShow = fileFor !== 'hccl';
          group.style.display = shouldShow ? '' : 'none';
          if (!shouldShow) {
            const input = group.querySelector('input[type="file"]');
            if (input) input.value = '';
          }
        });
        return;
      }

      kirinGroups.forEach((el) => { el.style.display = 'none'; });

      if (cannGroup) cannGroup.style.display = '';
      if (codeTemplate === 'hccl') {
        setSelectOptions(cannSelect, cannVersionOptions.filter((item) => item.value === '9.1.0'), '9.1.0');
      } else if (codeTemplate === 'npu_kernel_dev') {
        setSelectOptions(cannSelect, cannVersionOptions.filter((item) => item.value === '9.0.0' || item.value === '9.1.0'), cannSelect.value);
      } else {
        setSelectOptions(
          cannSelect,
          cannVersionOptions,
          cannSelect.value
        );
      }
      form?.querySelectorAll('[data-file-for]').forEach((group) => {
        const fileFor = group.getAttribute('data-file-for');
        const shouldShow = (fileFor === 'hccl') === (codeTemplate === 'hccl');
        group.style.display = shouldShow ? '' : 'none';
        if (!shouldShow) {
          const input = group.querySelector('input[type="file"]');
          if (input) input.value = '';
        }
      });
      const iterGroups = form?.querySelectorAll('[data-iterations-group]');
      if (iterGroups) {
        const showIter = shouldShowIterations(codeTemplate, cannSelect.value);
        iterGroups.forEach((group) => {
          group.style.display = showIter ? '' : 'none';
          const input = group.querySelector('input');
          if (input) input.required = showIter;
        });
      }
      const kernelPatternGroup = form?.querySelector('[data-kernel-pattern-group]');
      const mixRatioGroup = form?.querySelector('[data-mix-ratio-group]');
      if (kernelPatternGroup) {
        kernelPatternGroup.style.display = codeTemplate === 'npu_kernel_dev' ? '' : 'none';
      }
      if (mixRatioGroup) {
        const showMix = codeTemplate === 'npu_kernel_dev' && form?.kernel_pattern?.value === 'fused';
        mixRatioGroup.style.display = showMix ? 'block' : 'none';
      }
    };
    templateSelect.addEventListener('change', syncValues);
    cannSelect.addEventListener('change', syncValues);
    const kernelPatternSelect = form?.kernel_pattern;
    if (kernelPatternSelect) {
      kernelPatternSelect.addEventListener('change', () => {
        const mixRatioGroup = form?.querySelector('[data-mix-ratio-group]');
        if (mixRatioGroup) {
          mixRatioGroup.style.display = kernelPatternSelect.value === 'fused' ? 'block' : 'none';
        }
      });
    }
    syncValues();
  };
  const bindJudgeMachineSelector = (form, inheritedProblemId = '') => {
    const container = form?.querySelector('[data-judge-machine-selector]');
    if (!container || !canSelectJudgeMachines) {
      return { validateAndAppend: async () => true };
    }
    const listRoot = container.querySelector('[data-judge-machine-list]');
    const hintRoot = container.querySelector('[data-judge-machine-hint]');
    let machines = [];
    let selectedIds = [];
    let inheritedDropped = [];
    let selectionState = null;
    let loaded = false;
    let loadPromise = null;

    const reasonText = {
      disabled: '已停用',
      cann_incompatible: '不支持当前 CANN 版本',
      mixed_chip: '与已选芯片类型不同'
    };
    const currentValues = () => ({
      cannVersion: normalizeProblemMetaValue(PROBLEM_CANN_VERSION_OPTIONS, form.cann_version?.value),
      codeTemplate: normalizeProblemMetaValue(PROBLEM_TEMPLATE_OPTIONS, form.code_template?.value)
    });
    const renderSelection = () => {
      if (!selectionState?.visible) {
        container.style.display = 'none';
        return;
      }
      container.style.display = '';
      const selectedSet = new Set(selectionState.selectedIds);
      const disabledSet = new Set(selectionState.disabledIds);
      if (listRoot) {
        listRoot.innerHTML = machines.length
          ? machines.map((machine) => {
              const id = String(machine._id || '');
              const disabled = disabledSet.has(id);
              return `<label class="problem-machine-option ${disabled ? 'is-disabled' : ''}${selectedSet.has(id) ? ' is-checked' : ''}">
                <input type="checkbox" value="${escapeHtml(id)}" ${selectedSet.has(id) ? 'checked' : ''} ${disabled ? 'disabled' : ''} />
                <span class="problem-machine-option-main"><strong>${escapeHtml(machine.ip || '-')} : ${escapeHtml(machine.port || '-')}</strong><small>${escapeHtml(String(machine.chip_type) === 'kirin9030' ? 'Kirin 9030' : 'Ascend ' + (String(machine.chip_type).includes('910c') ? '910C' : '910B') + (String(machine.chip_type).endsWith('-new') ? '（新评估系统）' : '（旧评估系统）'))} · CANN ${escapeHtml((machine.cann_versions || []).join(' / '))}</small></span>
              </label>`;
            }).join('')
          : '<div class="empty">当前没有已配置的评测机</div>';
        listRoot.querySelectorAll('input[type="checkbox"]').forEach((checkbox) => {
          checkbox.addEventListener('change', () => {
            const label = checkbox.closest('.problem-machine-option');
            if (label) label.classList.toggle('is-checked', checkbox.checked);
            const values = currentValues();
            const toggled = toggleMachineSelection(machines, selectedIds, checkbox.value, values.cannVersion);
            selectedIds = toggled.selectedIds;
            inheritedDropped = [];
            selectionState = buildProblemMachineSelectionState({
              machines,
              selectedIds,
              ...values,
              websiteAdmin: true
            });
            renderSelection();
          });
        });
      }
      if (hintRoot) {
        const dropped = [...inheritedDropped, ...(selectionState.dropped || [])];
        hintRoot.textContent = dropped.length
          ? `已跳过 ${dropped.map((item) => `${item.id}（${reasonText[item.reason] || item.reason}）`).join('、')}`
          : selectionState.validationMessage || '同一道题只能选择同一种芯片类型；第一台选中的机器将作为基线来源。';
        hintRoot.classList.toggle('is-error', Boolean(selectionState.validationMessage));
      }
    };
    const ensureLoaded = async () => {
      if (loaded) return;
      if (!loadPromise) {
        loadPromise = Promise.all([
          api('/api/judge-machines'),
          inheritedProblemId ? api(`/api/problems/${inheritedProblemId}/judge-machines`) : Promise.resolve([])
        ]).then(([allMachines, inheritedMachines]) => {
          machines = Array.isArray(allMachines) ? allMachines : [];
          if (inheritedProblemId) {
            const inherited = inheritCompatibleMachines(
              machines,
              (Array.isArray(inheritedMachines) ? inheritedMachines : []).map((machine) => String(machine._id || '')),
              currentValues().cannVersion
            );
            selectedIds = inherited.selectedIds;
            inheritedDropped = inherited.dropped;
          }
          loaded = true;
        }).catch((error) => {
          loaded = true;
          machines = [];
          showToast(error.message || '评测机列表加载失败', 'error', 10000);
        });
      }
      await loadPromise;
    };
    const refresh = async () => {
      const valuesBeforeLoad = currentValues();
      selectionState = buildProblemMachineSelectionState({
        machines,
        selectedIds,
        ...valuesBeforeLoad,
        websiteAdmin: true
      });
      renderSelection();
      if (!selectionState.visible) return;
      await ensureLoaded();
      const values = currentValues();
      selectionState = buildProblemMachineSelectionState({
        machines,
        selectedIds,
        ...values,
        websiteAdmin: true
      });
      selectedIds = selectionState.selectedIds;
      renderSelection();
    };

    form.code_template?.addEventListener('change', () => { void refresh(); });
    form.cann_version?.addEventListener('change', () => { void refresh(); });
    void refresh();
    return {
      async validateAndAppend(formData) {
        await refresh();
        if (!selectionState?.visible) return true;
        if (selectionState.required) {
          showToast(selectionState.validationMessage, 'error', 10000);
          return false;
        }
        appendJudgeMachineIds(formData, selectionState);
        return true;
      }
    };
  };
  const canManageContestAdmins = inOpenAdminMode && !contest.ongoing && isWebsiteAdminLocal();
  const canSelectJudgeMachines = isWebsiteAdminLocal();
  const renderJudgeMachineSelector = () => canSelectJudgeMachines
    ? `<div class="form-group problem-machine-selector" data-judge-machine-selector>
        <label class="form-label">评测机</label>
        <div class="problem-machine-selector-body" data-judge-machine-list>正在加载可用评测机…</div>
        <div class="is-mix-ratio-hint" data-judge-machine-hint>同一道题只能选择同一种芯片类型；第一台选中的机器将作为基线来源。</div>
      </div>`
    : '';
  const contestAdmins = canManageContestAdmins
    ? await api(`/api/contests/${contest._id}/admins`, {
        query: {}
      }).catch(() => [])
    : [];
  const contestAdminsHtml = canManageContestAdmins
    ? `<section class="card section">
      <div class="toolbar is-align-items-flex-end">
        <div>
          <h3 class="section-title is-mb-4">赛事管理员</h3>
          <div class="section-sub">仅开放赛事支持赛事管理员。赛事管理员只能进入该赛事后台。</div>
        </div>
      </div>
      <form id="contest-admin-add-form" class="toolbar is-align-end-mb-12">
        <div class="form-group is-flex1-mb0">
          <label class="form-label">CANNJudge ID、邮箱或用户 ObjectId</label>
          <input class="field" name="userId" placeholder="例如 123、user@example.com 或 69c9002c3b1d0dd5f6948ec8" required />
        </div>
        <button class="btn primary" type="submit">添加</button>
      </form>
      <div class="table-wrap">
        <table class="table">
          <thead><tr><th>CANNJudge ID</th><th>用户名</th><th>用户 ObjectId</th><th>添加时间</th><th>操作</th></tr></thead>
          <tbody>
            ${
              (Array.isArray(contestAdmins) ? contestAdmins : [])
                .map((entry) => {
                  const user = entry?.user || {};
                  const userId = String(entry?.user_id || user?._id || '').trim();
                  return `<tr>
                    <td>${escapeHtml(user?.ID ?? '-')}</td>
                    <td>${escapeHtml(user?.nickname || user?.email || '-')}</td>
                    <td>${escapeHtml(userId || '-')}</td>
                    <td>${fmtDate(entry?.create_time)}</td>
                    <td><a href="#" data-action="remove-contest-admin" data-user-id="${escapeHtml(userId)}">移除</a></td>
                  </tr>`;
                })
                .join('') || '<tr><td colspan="5" class="empty">暂无赛事管理员</td></tr>'
            }
          </tbody>
        </table>
      </div>
    </section>`
    : '';

  const startAt = toDateTimeLocalInput(contest.start_time || '');
  const endAt = toDateTimeLocalInput(contest.end_time || '');
  const startDateDefault = startAt ? startAt.slice(0, 10) : '';
  const startClockDefault = startAt ? startAt.slice(11, 16) : '';
  const endDateDefault = endAt ? endAt.slice(0, 10) : '';
  const endClockDefault = endAt ? endAt.slice(11, 16) : '';
  const signupEndAt = toDateTimeLocalInput(contest.signup_end_time || '');
  const signupEndDateDefault = signupEndAt ? signupEndAt.slice(0, 10) : '';
  const signupEndClockDefault = signupEndAt ? signupEndAt.slice(11, 16) : '';
  const renderProblemTimeFields = (problem = null) => {
    if (contest.ongoing) return '';
    const timeEnabled = Boolean(problem?.start_time || problem?.end_time);
    const problemStartAt = toDateTimeLocalInput(problem?.start_time || '');
    const problemEndAt = toDateTimeLocalInput(problem?.end_time || '');
    const problemStartDate = problemStartAt ? problemStartAt.slice(0, 10) : '';
    const problemStartClock = problemStartAt ? problemStartAt.slice(11, 16) : '';
    const problemEndDate = problemEndAt ? problemEndAt.slice(0, 10) : '';
    const problemEndClock = problemEndAt ? problemEndAt.slice(11, 16) : '';
    return `<div class="form-group" role="radiogroup" aria-labelledby="cd-rg-1"><label class="form-label" id="cd-rg-1">是否设置题目时间</label>
              <label class="is-inline-flex-center-gap6-mr14"><input type="radio" name="enable_problem_time" value="1" ${
                timeEnabled ? 'checked' : ''
              } />是</label>
              <label class="is-inline-flex-center-gap6"><input type="radio" name="enable_problem_time" value="0" ${
                timeEnabled ? '' : 'checked'
              } />否</label>
            </div>
            <div data-problem-time-fields class="${timeEnabled ? '' : 'is-hidden'}">
            <div class="form-group"><label class="form-label">题目开始时间</label>
              <div class="auth-inline">
                <input class="field" type="date" name="start_date" value="${escapeHtml(problemStartDate)}" aria-label="题目开始日期" />
                <input class="field" type="time" name="start_clock" value="${escapeHtml(problemStartClock)}" aria-label="题目开始时间" />
              </div>
            </div>
            <div class="form-group"><label class="form-label">题目结束时间</label>
              <div class="auth-inline">
                <input class="field" type="date" name="end_date" value="${escapeHtml(problemEndDate)}" aria-label="题目结束日期" />
                <input class="field" type="time" name="end_clock" value="${escapeHtml(problemEndClock)}" aria-label="题目结束时间" />
              </div>
            </div>
            </div>`;
  };
  const readProblemTimeRange = (form) => {
    if (contest.ongoing) {
      return { ok: true, startTime: '', endTime: '' };
    }
    if (form.enable_problem_time?.value !== '1') {
      return { ok: true, startTime: null, endTime: null };
    }
    const hasStartDate = Boolean(form.start_date?.value);
    const hasStartClock = Boolean(form.start_clock?.value);
    const hasEndDate = Boolean(form.end_date?.value);
    const hasEndClock = Boolean(form.end_clock?.value);
    if (hasStartDate !== hasStartClock || hasEndDate !== hasEndClock) {
      showToast('请完整填写题目开始/结束时间（日期和时间）', 'error');
      return { ok: false };
    }
    if (!hasStartDate || !hasEndDate) {
      showToast('已选择设置题目时间，请填写题目开始时间和结束时间', 'error');
      return { ok: false };
    }
    const startTimeRaw = `${form.start_date.value}T${form.start_clock.value}`;
    const endTimeRaw = `${form.end_date.value}T${form.end_clock.value}`;
    const parsedStartTime = parseDateTimeLocal(startTimeRaw);
    const parsedEndTime = parseDateTimeLocal(endTimeRaw);
    if (!parsedStartTime || !parsedEndTime) {
      showToast('题目时间格式无效，请重新选择', 'error');
      return { ok: false };
    }
    if (new Date(parsedEndTime).getTime() <= new Date(parsedStartTime).getTime()) {
      showToast('题目结束时间必须晚于开始时间', 'error');
      return { ok: false };
    }
    return { ok: true, startTime: parsedStartTime, endTime: parsedEndTime };
  };
  const setupProblemTimeToggle = (form) => {
    if (!form || contest.ongoing) return;
    const fields = form.querySelector('[data-problem-time-fields]');
    const sync = () => {
      if (!fields) return;
      fields.style.display = form.enable_problem_time?.value === '1' ? 'block' : 'none';
    };
    form.querySelectorAll('input[name="enable_problem_time"]').forEach((input) => {
      input.addEventListener('change', sync);
    });
    sync();
  };

  const detailTabs = [
    { key: 'problems', label: contest.ongoing ? '题目列表' : '赛事题目' },
    { key: 'settings', label: contest.ongoing ? '题单信息' : '赛事信息' },
    ...(hasLocalRegistration ? [{ key: 'registration', label: '报名管理' }] : []),
    { key: 'logs', label: '动态记录' },
    { key: 'submission-bans', label: '封禁记录' }
  ];

  let body = '';
  let problemsDrawerHtml = '';
  let registrationPanel = null;
  let editingProblem = null;
  let requestedEditProblemToken = '';
  let isProblemEditMode = false;
  let isProblemVersionMode = false;
  if (tab === 'problems') {
    const problems = await api(`/api/problems/contest/${contestId}`, {
      query: state.user ? { all_versions: 1 } : { all_versions: 1 }
    }).catch(() => []);
    const ownerMap = await getUsersByObjectId(problems.map((item) => item.user_id));
    requestedEditProblemToken = String(ctx.query.problemName || '').trim();
    if ((action === 'edit' || action === 'version') && requestedEditProblemToken) {
      editingProblem = problems.find(
        (item) =>
          tokenMatchesEntityStrict(requestedEditProblemToken, item) || String(item._id || '') === requestedEditProblemToken
      ) || null;
      if (!editingProblem) {
        editingProblem = problems.find((item) => tokenMatchesEntity(requestedEditProblemToken, item)) || null;
      }
      isProblemEditMode = action === 'edit' && Boolean(editingProblem);
      isProblemVersionMode = action === 'version' && Boolean(editingProblem);
    }

    const filtered = problems.filter((problem) => {
      if (!keyword) return true;
      return [
        problem.ID,
        problem.title,
        problem.name,
        problemTemplateTagLabel(resolveProblemTemplateValue(problem)),
        ...(problem.tags || [])
      ]
        .join(' ')
        .toLowerCase()
        .includes(keyword);
    });
    const pager = pagination(filtered, page, size);
    const canManageTheoryExam = contest?.group_id && organizationMode === 'individual' && (!inOpenAdminMode || isWebsiteAdminLocal());

    body = `<section class="card section">
        <div class="toolbar">
          <button class="btn primary small" data-action="focus-create-problem">创建题目</button>
          ${canManageTheoryExam ? '<button class="btn small" type="button" data-action="open-theory-exam-modal">创建理论试卷</button>' : ''}
          <form id="group-admin-problem-search" class="is-flex1-search">
            <input class="field" name="q" value="${escapeHtml(ctx.query.q || '')}" placeholder="输入关键字搜索、过滤" />
            <button class="btn small" type="submit">搜索</button>
          </form>
        </div>
        <div class="table-wrap">
          <table class="table">
            <thead><tr><th>题目ID</th><th>题名</th><th>标签</th><th>难度</th><th>更新时间</th><th>创建者</th><th>操作</th></tr></thead>
            <tbody>
              ${pager.rows
                .map((problem) => {
                  const rankingSubmissionText = problem?.ranking_submission_mode === 'best' ? '最优提交' : '最新提交';
                  const isTheoryExam = resolveProblemTemplateValue(problem) === 'theory_question';
                  const actionCell = isTheoryExam
                    ? `<td class="is-flex-gap10">
                  ${canManageTheoryExam ? `<button type="button" class="btn small" data-action="edit-theory-exam" data-problem-id="${problem._id}">编辑试卷</button>` : ''}
                  ${canManageTheoryExam ? `<button type="button" class="btn small" data-action="remove-theory-exam" data-problem-id="${problem._id}">删除</button>` : ''}
                </td>`
                    : `<td class="is-flex-gap10">
                  <a href="#" data-action="download-problem-ranking-submissions" data-problem-id="${problem._id}" data-submission-label="${rankingSubmissionText}">下载${rankingSubmissionText}</a>
                  <a href="${
                    (inOpenAdminMode || inContestAdminMode)
                      ? hashPath(groupAdminContestBase, compact({
                          tab: 'problems',
                          action: 'edit',
                          problemName: preferredToken(problem, problem._id)
                        }))
                      : hashPath(groupAdminContestPath(group, contest, `edit/${pathSeg(preferredToken(problem, problem._id))}`))
                  }">编辑</a>
                  <a href="${
                    (inOpenAdminMode || inContestAdminMode)
                      ? hashPath(groupAdminContestBase, compact({
                          tab: 'problems',
                          action: 'version',
                          problemName: preferredToken(problem, problem._id)
                        }))
                      : hashPath(groupAdminContestBase, compact({
                          tab: 'problems',
                          action: 'version',
                          problemName: preferredToken(problem, problem._id)
                        }))
                  }">新版本</a>
                  <a href="#" data-action="remove-contest-problem" data-problem-id="${problem._id}">删除</a>
                </td>`;
                    return `<tr>
                <td>${escapeHtml(problem.ID || '-')}</td>
                <td>${escapeHtml(problem.title || problem.name)} <span class="pill ghost">${escapeHtml(problem.version_label || `v${problem.version_no || 1}`)}</span></td>
                <td>${renderProblemTagPills(problem)}</td>
                <td>${escapeHtml(problem.difficulty ?? '-')}</td>
                <td>${fmtDate(problem.update_time || problem.updatedAt || problem.create_time)}</td>
                <td>${escapeHtml(ownerMap.get(String(problem.user_id))?.nickname || ownerMap.get(String(problem.user_id))?.email || '-')}</td>
                ${actionCell}
              </tr>`;
                  }
                )
                .join('') || '<tr><td colspan="7" class="empty">暂无题目</td></tr>'}
            </tbody>
          </table>
        </div>
        ${renderPager(
          pager,
          problemListPath,
          compact({ tab: 'problems', q: ctx.query.q || undefined, size })
        )}
      </section>`;
    problemsDrawerHtml = `<aside class="right drawer-panel">
        <div class="drawer-static-body">
          ${
            isProblemEditMode
              ? `<h3 class="section-title is-mb-12">修改题目</h3>
          <form id="group-admin-edit-problem" data-problem-id="${escapeHtml(editingProblem?._id || '')}" data-problem-token="${escapeHtml(
                  preferredToken(editingProblem || '', '')
                )}">
            <div class="form-group"><label class="form-label">题目标题</label><input class="field" name="title" value="${escapeHtml(
              editingProblem?.title || editingProblem?.name || ''
            )}" placeholder="请输入题目标题" required /></div>
            <div class="form-group"><label class="form-label">题目链接</label><div class="link-input"><span class="link-prefix">${escapeHtml(
              problemLinkPrefix
            )}</span><input class="field" name="name" value="${escapeHtml(
                  editingProblem?.name || preferredToken(editingProblem || '', '')
                )}" placeholder="请输入链接标识（小写英文/数字/_/-）" pattern="[a-z0-9][a-z0-9_-]{0,31}" required /></div></div>
            <div class="form-group"><label class="form-label">算子工程类型</label>
              <select class="select" name="code_template">
                ${renderProblemMetaSelectOptions(PROBLEM_TEMPLATE_OPTIONS_NO_THEORY, resolveProblemTemplateValue(editingProblem))}
              </select>
            </div>
            <div class="form-group" data-kirin-group style="display:none;">
              <label class="form-label">SOC 版本</label>
              <select name="soc_version" class="select"></select>
            </div>
            <div class="form-group"><label class="form-label">CANN版本</label>
              <select class="select" name="cann_version">
                ${renderProblemMetaSelectOptions(problemCannVersionOptionsFor(editingProblem), resolveProblemCannVersionValue(editingProblem))}
              </select>
            </div>
            <div class="form-group"><label class="form-label">是否启用baseline时间</label>
              <label class="is-inline-flex-center-gap6-mr14"><input type="radio" name="use_baseline" value="1" ${
                resolveProblemBaselineEnabled(editingProblem) ? 'checked' : ''
              } />是</label>
              <label class="is-inline-flex-center-gap6"><input type="radio" name="use_baseline" value="0" ${
                resolveProblemBaselineEnabled(editingProblem) ? '' : 'checked'
              } />否</label>
            </div>
            <div class="form-group"><label class="form-label">是否开启CANNLab</label>
              <label class="is-inline-flex-center-gap6"><input type="checkbox" name="enable_cannlab" value="1" ${
                editingProblem?.enable_cannlab ? 'checked' : ''
              } />启用CANNLab</label>
            </div>
            <div class="form-group" data-iterations-group><label class="form-label">循环次数（iterations）</label><input class="field" type="number" name="iterations" value="${editingProblem?.iterations ?? PROBLEM_ITERATIONS_DEFAULT}" min="${PROBLEM_ITERATIONS_MIN}" max="${PROBLEM_ITERATIONS_MAX}" step="1" required /></div>
            ${renderProblemTimeFields(editingProblem)}
            <div class="form-group"><label class="form-label">题目标签</label><input class="field" name="tags" value="${escapeHtml(
              Array.isArray(editingProblem?.tags) ? editingProblem.tags.join(',') : ''
            )}" placeholder="tag1,tag2,tag3" /></div>
            <div class="form-group"><label class="form-label" for="desc-input">题目描述</label> <button type="button" class="btn small" data-action="open-desc-fullscreen" title="全屏编辑" aria-label="全屏编辑"><svg width="12" height="12" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M2 6V2h4M10 2h4v4M14 10v4h-4M6 14H2v-4"/></svg></button><textarea class="textarea" id="desc-input" name="desc" placeholder="请输入题目描述" required>${escapeHtml(
              editingProblem?.desc || ''
            )}</textarea></div>
            <div class="form-group" data-file-for="non-hccl"><label class="form-label">附件：题目程序(.py)</label><input class="field" type="file" name="pyFile" accept=".py" /></div>
            <div class="form-group"><label class="form-label">附件：测试数据(.json)</label><input class="field" type="file" name="jsonFile" accept=".json" /></div>
            <div class="form-group" data-file-for="hccl"><label class="form-label">附件：HCCL模板工程(.zip)</label><input class="field" type="file" name="templateZip" accept=".zip" /></div>
            ${!['hccl', 'npu_kirin_op', 'theory_question'].includes(editingProblem?.code_template) ? '<div data-append-testcases></div>' : ''}
            <div class="form-group"><label class="form-label">计分方式</label>
              <select class="select" name="score_mode">
                <option value="0" ${Number(editingProblem?.score_mode || 0) === 0 ? 'selected' : ''}>按部分测试点</option>
                <option value="1" ${Number(editingProblem?.score_mode || 0) === 1 ? 'selected' : ''}>按全部测试点</option>
              </select>
            </div>
            <div class="form-group"><label class="form-label">排行榜代表提交</label>
              <div>${editingProblem?.ranking_submission_mode === 'best' ? '最优提交' : '最新提交'}（创建后不可修改）</div>
            </div>
            <div class="form-group"><label class="form-label">排行榜计入前 N 个测试点</label>
              <input class="field" type="number" name="ranking_testcase_count" min="0" max="9007199254740991" step="1" placeholder="全部" title="按测试点 ID 升序取前 N 个；留空全部计入，0 全部不计入" value="${escapeHtml(String(editingProblem?.ranking_testcase_count ?? ''))}" />
            </div>
            <div class="form-group"><label class="form-label">难度</label>
              <select class="select" name="difficulty">
                ${[1, 2, 3, 4, 5].map((d) => `<option value="${d}" ${Number(editingProblem?.difficulty ?? 1) === d ? 'selected' : ''}>${d}</option>`).join('')}
              </select>
            </div>
            <div class="form-group" data-kernel-pattern-group><label class="form-label">kernel_pattern</label>
              <select class="select" name="kernel_pattern">
                ${renderProblemMetaSelectOptions(PROBLEM_KERNEL_PATTERN_OPTIONS, editingProblem?.kernel_pattern)}
              </select>
            </div>
            <div class="form-group ${editingProblem?.kernel_pattern === 'fused' ? '' : 'is-hidden'}" data-mix-ratio-group><label class="form-label">mix_ratio</label>
              <select class="select" name="mix_ratio">
                ${renderProblemMetaSelectOptions(PROBLEM_MIX_RATIO_OPTIONS, editingProblem?.mix_ratio)}
              </select>
            </div>
          </form>`
              : isProblemVersionMode
                ? `<h3 class="section-title is-mb-12">创建新版本</h3>
          <form id="group-admin-create-problem-version" data-problem-id="${escapeHtml(editingProblem?._id || '')}">
            ${!canSelectJudgeMachines ? '<p class="muted">普通算子的新版本将自动绑定支持所选 CANN 版本的新协议 910B 评测机，可能与源版本不同；HCCL 和麒麟工程沿用各自的选机规则。</p>' : ''}
            <div class="form-group"><label class="form-label">源版本</label><input class="field" value="${escapeHtml(
              `${editingProblem?.title || editingProblem?.name || ''} ${editingProblem?.version_label || `v${editingProblem?.version_no || 1}`}`
            )}" disabled /></div>
            <div class="form-group"><label class="form-label">版本标识</label><input class="field" name="version_label" value="${escapeHtml(
              `v${Number(editingProblem?.version_no || 1) + 1}`
            )}" placeholder="例如 v2" required /></div>
            <div class="form-group"><label class="form-label">题目标题</label><input class="field" name="title" value="${escapeHtml(
              editingProblem?.title || editingProblem?.name || ''
            )}" placeholder="请输入题目标题" required /></div>
            <div class="form-group"><label class="form-label">算子工程类型</label>
              <select class="select" name="code_template">
                ${renderProblemMetaSelectOptions(PROBLEM_TEMPLATE_OPTIONS_NO_THEORY, resolveProblemTemplateValue(editingProblem))}
              </select>
            </div>
            <div class="form-group" data-kirin-group style="display:none;">
              <label class="form-label">SOC 版本</label>
              <select name="soc_version" class="select"></select>
            </div>
            <div class="form-group"><label class="form-label">CANN版本</label>
              <select class="select" name="cann_version">
                ${renderProblemMetaSelectOptions(PROBLEM_CANN_VERSION_OPTIONS, resolveProblemCannVersionValue(editingProblem))}
              </select>
            </div>
            ${renderJudgeMachineSelector()}
            <div class="form-group"><label class="form-label">是否启用baseline时间</label>
              <label class="is-inline-flex-center-gap6-mr14"><input type="radio" name="use_baseline" value="1" ${
                resolveProblemBaselineEnabled(editingProblem) ? 'checked' : ''
              } />是</label>
              <label class="is-inline-flex-center-gap6"><input type="radio" name="use_baseline" value="0" ${
                resolveProblemBaselineEnabled(editingProblem) ? '' : 'checked'
              } />否</label>
            </div>
            <div class="form-group"><label class="form-label">是否开启CANNLab</label>
              <label class="is-inline-flex-center-gap6"><input type="checkbox" name="enable_cannlab" value="1" ${
                editingProblem?.enable_cannlab ? 'checked' : ''
              } />启用CANNLab</label>
            </div>
            <div class="form-group" data-iterations-group><label class="form-label">循环次数（iterations）</label><input class="field" type="number" name="iterations" value="${editingProblem?.iterations ?? PROBLEM_ITERATIONS_DEFAULT}" min="${PROBLEM_ITERATIONS_MIN}" max="${PROBLEM_ITERATIONS_MAX}" step="1" required /></div>
            ${renderProblemTimeFields()}
            <div class="form-group"><label class="form-label">题目标签</label><input class="field" name="tags" value="${escapeHtml(
              Array.isArray(editingProblem?.tags) ? editingProblem.tags.join(',') : ''
            )}" placeholder="tag1,tag2,tag3" /></div>
            <div class="form-group"><label class="form-label" for="desc-input">题目描述</label> <button type="button" class="btn small" data-action="open-desc-fullscreen" title="全屏编辑" aria-label="全屏编辑"><svg width="12" height="12" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M2 6V2h4M10 2h4v4M14 10v4h-4M6 14H2v-4"/></svg></button><textarea class="textarea" id="desc-input" name="desc" placeholder="请输入题目描述" required>${escapeHtml(
              editingProblem?.desc || ''
            )}</textarea></div>
            <div class="form-group" data-file-for="non-hccl"><label class="form-label">附件：题目程序(.py)</label><input class="field" type="file" name="pyFile" accept=".py" /></div>
            <div class="form-group"><label class="form-label">附件：测试数据(.json)</label><input class="field" type="file" name="jsonFile" accept=".json" required /></div>
            <div class="form-group" data-file-for="hccl"><label class="form-label">附件：HCCL模板工程(.zip)</label><input class="field" type="file" name="templateZip" accept=".zip" /></div>
            <div class="form-group"><label class="form-label">计分方式</label>
              <select class="select" name="score_mode">
                <option value="0" ${Number(editingProblem?.score_mode || 0) === 0 ? 'selected' : ''}>按部分测试点</option>
                <option value="1" ${Number(editingProblem?.score_mode || 0) === 1 ? 'selected' : ''}>按全部测试点</option>
              </select>
            </div>
            <div class="form-group"><label class="form-label">排行榜代表提交</label>
              <select class="select" name="ranking_submission_mode">
                <option value="latest" ${editingProblem?.ranking_submission_mode === 'best' ? '' : 'selected'}>最新提交</option>
                <option value="best" ${editingProblem?.ranking_submission_mode === 'best' ? 'selected' : ''}>最优提交</option>
              </select>
              <div class="is-mix-ratio-hint">该配置在题目创建后无法修改。</div>
            </div>
            <div class="form-group"><label class="form-label">排行榜计入前 N 个测试点</label>
              <input class="field" type="number" name="ranking_testcase_count" min="0" max="9007199254740991" step="1" placeholder="全部" title="按测试点 ID 升序取前 N 个；留空全部计入，0 全部不计入" value="${escapeHtml(String(editingProblem?.ranking_testcase_count ?? ''))}" />
            </div>
            <div class="form-group"><label class="form-label">难度</label>
              <select class="select" name="difficulty">
                ${[1, 2, 3, 4, 5].map((d) => `<option value="${d}" ${Number(editingProblem?.difficulty ?? 1) === d ? 'selected' : ''}>${d}</option>`).join('')}
              </select>
            </div>
            <div class="form-group" data-kernel-pattern-group><label class="form-label">kernel_pattern</label>
              <select class="select" name="kernel_pattern">
                ${renderProblemMetaSelectOptions(PROBLEM_KERNEL_PATTERN_OPTIONS, editingProblem?.kernel_pattern)}
              </select>
            </div>
            <div class="form-group ${editingProblem?.kernel_pattern === 'fused' ? '' : 'is-hidden'}" data-mix-ratio-group><label class="form-label">mix_ratio</label>
              <select class="select" name="mix_ratio">
                ${renderProblemMetaSelectOptions(PROBLEM_MIX_RATIO_OPTIONS, editingProblem?.mix_ratio)}
              </select>
            </div>
          </form>`
              : `<h3 class="section-title is-mb-12">创建题目</h3>
          <form id="group-admin-create-problem">
            <div class="form-group"><label class="form-label">题目标题</label><input class="field" name="title" placeholder="请输入题目标题" required /></div>
            <div class="form-group"><label class="form-label">题目链接</label><div class="link-input"><span class="link-prefix">${escapeHtml(
              problemLinkPrefix
            )}</span><input class="field" name="name" placeholder="请输入链接标识（小写英文/数字/_/-）" pattern="[a-z0-9][a-z0-9_-]{0,31}" required /></div></div>
            <div class="form-group"><label class="form-label">算子工程类型</label>
              <select class="select" name="code_template">
                ${renderProblemMetaSelectOptions(PROBLEM_TEMPLATE_OPTIONS_NO_THEORY, null)}
              </select>
            </div>
            <div class="form-group" data-kirin-group style="display:none;">
              <label class="form-label">SOC 版本</label>
              <select name="soc_version" class="select"></select>
            </div>
            <div class="form-group"><label class="form-label">CANN版本</label>
              <select class="select" name="cann_version">
                ${renderProblemMetaSelectOptions(PROBLEM_CANN_VERSION_OPTIONS, null)}
              </select>
            </div>
            ${renderJudgeMachineSelector()}
            <div class="form-group"><label class="form-label">是否启用baseline时间</label>
              <label class="is-inline-flex-center-gap6-mr14"><input type="radio" name="use_baseline" value="1" />是</label>
              <label class="is-inline-flex-center-gap6"><input type="radio" name="use_baseline" value="0" checked />否</label>
            </div>
            <div class="form-group"><label class="form-label">是否开启CANNLab</label>
              <label class="is-inline-flex-center-gap6"><input type="checkbox" name="enable_cannlab" value="1" />启用CANNLab</label>
            </div>
            <div class="form-group" data-iterations-group><label class="form-label">循环次数（iterations）</label><input class="field" type="number" name="iterations" value="${PROBLEM_ITERATIONS_DEFAULT}" min="${PROBLEM_ITERATIONS_MIN}" max="${PROBLEM_ITERATIONS_MAX}" step="1" required /></div>
            ${renderProblemTimeFields()}
            <div class="form-group"><label class="form-label">题目标签</label><input class="field" name="tags" placeholder="tag1,tag2,tag3" /></div>
            <div class="form-group"><label class="form-label" for="desc-input">题目描述</label> <button type="button" class="btn small" data-action="open-desc-fullscreen" title="全屏编辑" aria-label="全屏编辑"><svg width="12" height="12" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M2 6V2h4M10 2h4v4M14 10v4h-4M6 14H2v-4"/></svg></button><textarea class="textarea" id="desc-input" name="desc" placeholder="请输入题目描述" required></textarea></div>
            <div class="form-group" data-file-for="non-hccl"><label class="form-label">附件：题目程序(.py)</label><input class="field" type="file" name="pyFile" accept=".py" /></div>
            <div class="form-group"><label class="form-label">附件：测试数据(.json)</label><input class="field" type="file" name="jsonFile" accept=".json" required /></div>
            <div class="form-group" data-file-for="hccl"><label class="form-label">附件：HCCL模板工程(.zip)</label><input class="field" type="file" name="templateZip" accept=".zip" /></div>
            <div class="form-group"><label class="form-label">计分方式</label>
              <select class="select" name="score_mode">
                <option value="0">按部分测试点</option>
                <option value="1">按全部测试点</option>
              </select>
            </div>
            <div class="form-group"><label class="form-label">排行榜代表提交</label>
              <select class="select" name="ranking_submission_mode">
                <option value="latest" selected>最新提交</option>
                <option value="best">最优提交</option>
              </select>
              <div class="is-mix-ratio-hint">该配置在题目创建后无法修改。</div>
            </div>
            <div class="form-group"><label class="form-label">排行榜计入前 N 个测试点</label>
              <input class="field" type="number" name="ranking_testcase_count" min="0" max="9007199254740991" step="1" placeholder="全部" title="按测试点 ID 升序取前 N 个；留空全部计入，0 全部不计入" />
            </div>
            <div class="form-group"><label class="form-label">难度</label>
              <select class="select" name="difficulty">
                ${[1, 2, 3, 4, 5].map((d) => `<option value="${d}" ${Number(editingProblem?.difficulty ?? 1) === d ? 'selected' : ''}>${d}</option>`).join('')}
              </select>
            </div>
            <div class="form-group" data-kernel-pattern-group><label class="form-label">kernel_pattern</label>
              <select class="select" name="kernel_pattern">
                ${renderProblemMetaSelectOptions(PROBLEM_KERNEL_PATTERN_OPTIONS, null)}
              </select>
            </div>
            <div class="form-group is-hidden" data-mix-ratio-group><label class="form-label">mix_ratio</label>
              <select class="select" name="mix_ratio">
                ${renderProblemMetaSelectOptions(PROBLEM_MIX_RATIO_OPTIONS, null)}
              </select>
            </div>
          </form>`
          }
        </div>
        <div class="drawer-static-foot">
          ${
            isProblemEditMode
              ? '<button class="btn" type="button" data-action="cancel-edit-problem">取消</button><button class="btn primary" type="submit" form="group-admin-edit-problem">保存</button>'
              : isProblemVersionMode
                ? '<button class="btn" type="button" data-action="cancel-create-problem-version">取消</button><button class="btn primary" type="submit" form="group-admin-create-problem-version">创建版本</button>'
              : '<button class="btn" type="button" data-action="reset-create-problem">取消</button><button class="btn primary" type="submit" form="group-admin-create-problem">确定</button>'
          }
        </div>
      </aside>`;
  } else if (tab === 'registration') {
    registrationPanel = await createContestRegistrationPages(deps).renderContestRegistrationAdmin(
      { ...ctx, params: { ...ctx.params, contestId } },
      { contest, embedded: true, navigate: (query) => navTo(groupAdminContestBase, { tab: 'registration', ...query }) }
    );
    body = registrationPanel.html;
  } else if (tab === 'logs') {
    const logs = await api(`/api/contests/${contestId}/edit-logs`, {
      query: {}
    }).catch(() => []);
    const operatorMap = await getUsersByObjectId(logs.map((item) => item.operator_id));

    const filteredLogs = logs.filter((log) => {
      if (!keyword) return true;
      return [log.action, JSON.stringify(log.detail || {}), operatorMap.get(String(log.operator_id))?.nickname]
        .join(' ')
        .toLowerCase()
        .includes(keyword);
    });
    const pager = pagination(filteredLogs, page, size);

    body = `<section class="card section">
      <div class="toolbar">
        <form id="group-admin-log-search" class="is-flex1-search">
          <input class="field" name="q" value="${escapeHtml(ctx.query.q || '')}" placeholder="输入关键字搜索、过滤" />
          <button class="btn small" type="submit">搜索</button>
        </form>
      </div>
      <div class="table-wrap">
        <table class="table">
          <thead><tr><th>创建时间</th><th>操作者</th><th>操作内容</th></tr></thead>
          <tbody>
            ${pager.rows
              .map(
                (log) => `<tr>
                <td>${fmtDate(log.create_time)}</td>
                <td>${escapeHtml(
                  operatorMap.get(String(log.operator_id))?.nickname || operatorMap.get(String(log.operator_id))?.email || log.operator_role || '-'
                )}</td>
                <td>${escapeHtml(
                  [
                    log.action || '',
                    log.detail?.problem_id ? `（题目: ${log.detail.problem_id}）` : '',
                    log.detail?.title ? `（标题: ${log.detail.title}）` : ''
                  ]
                    .join(' ')
                    .trim() || JSON.stringify(log.detail || {})
                )}</td>
              </tr>`
              )
              .join('') || '<tr><td colspan="3" class="empty">暂无动态记录</td></tr>'}
          </tbody>
        </table>
      </div>
      ${renderPager(
        pager,
        groupAdminContestBase,
        compact({ tab: 'logs', q: ctx.query.q || undefined, size })
      )}
    </section>`;
  } else if (tab === 'submission-bans') {
    let loadError = '';
    const result = await api(`/api/contests/${contestId}/submission-bans`, {
      query: {
        page,
        size,
        q: String(ctx.query.q || '').trim() || undefined
      }
    }).catch((error) => {
      loadError = extractApiErrorMessage(error, '封禁记录加载失败，请稍后重试');
      return { rows: [], total: 0, page, size, pages: 1 };
    });
    const records = Array.isArray(result?.rows) ? result.rows : [];
    const pager = {
      total: Math.max(0, Number(result?.total) || 0),
      pages: Math.max(1, Number(result?.pages) || 1),
      current: Math.max(1, Number(result?.page) || page),
      size: Math.max(1, Number(result?.size) || size)
    };

    body = `<section class="card section">
      <div class="toolbar">
        <form id="group-admin-submission-ban-search" class="is-flex1-search">
          <input class="field" name="q" value="${escapeHtml(ctx.query.q || '')}" placeholder="搜索操作者、封禁对象、题目或队伍" />
          <button class="btn small" type="submit">搜索</button>
        </form>
      </div>
      <div class="table-wrap">
        <table class="table">
          <thead><tr><th>封禁时间</th><th>操作者</th><th>封禁对象</th><th>封禁范围</th><th>题目/赛事</th><th>影响提交数</th><th>移出队伍</th></tr></thead>
          <tbody>
            ${records.map((record) => renderSubmissionBanRecordRow(record, fmtDate)).join('') || `<tr><td colspan="7" class="empty">${escapeHtml(loadError || '暂无封禁记录')}</td></tr>`}
          </tbody>
        </table>
      </div>
      ${renderPager(
        pager,
        groupAdminContestBase,
        compact({ tab: 'submission-bans', q: ctx.query.q || undefined, size: pager.size })
      )}
    </section>`;
  } else {
    body = `<section class="card section">
      <form id="group-admin-contest-settings" class="is-max-width-520">
        <div class="form-group"><label class="form-label">*${contest.ongoing ? '题单' : '赛事'}标题</label><input class="field" name="title" value="${escapeHtml(
          contest.title || ''
        )}" placeholder="请输入标题" required /></div>
        <div class="form-group"><label class="form-label">${contest.ongoing ? '题单' : '赛事'} ID</label><input class="field" value="${escapeHtml(
          contest.ID || '-'
        )}" disabled /></div>
        <div class="form-group"><label class="form-label">*${contest.ongoing ? '题单' : '赛事'}链接</label><div class="link-input"><span class="link-prefix">${escapeHtml(
          contestLinkPrefix
        )}</span><input class="field" name="name" value="${escapeHtml(contest.name || '')}" placeholder="请输入链接标识（小写英文/数字/_/-）" pattern="[a-z0-9][a-z0-9_-]{0,31}" required /></div></div>
        <div class="form-group"><label class="form-label">${contest.ongoing ? '题单' : '赛事'}简介</label><textarea class="textarea" name="desc" placeholder="请输入简介">${escapeHtml(
          contest.desc || ''
        )}</textarea></div>
        ${
          contest.ongoing
            ? ''
            : `<div class="form-group"><label class="form-label">组织形式（创建后不可更改）</label><input class="field" value="${escapeHtml(
                organizationModeLabel
              )}" disabled /></div>
              ${
                isExternalTeam
                  ? `<div class="form-group"><label class="form-label">${organizationMode === 'gitcode_team' ? 'GitCode 赛事 Zone ID' : 'Huawei 赛事 Zone ID'}</label><input class="field" name="zone_id" value="${escapeHtml(
                      contest.zone_id || ''
                    )}" placeholder="请输入 ${organizationMode === 'gitcode_team' ? 'GitCode' : 'Huawei'} 赛事 Zone ID" required /></div>`
                  : ''
              }
              ${
                isHuaweiTeam
                   ? `<div class="form-group"><label class="form-label">华为赛事类型（创建后不可更改）</label><input class="field" value="${escapeHtml(
                       huaweiContestTypeLabel
                     )}" disabled /></div>`
                  : ''
              }
              ${
                (isHuaweiTeam && String(contest.huawei_contest_type || 'ict') === 'ict') || isGitCodeTeam
                  ? `<div class="form-group"><label class="form-label">赛段（创建后不可更改）</label><input class="field" value="${escapeHtml(
                      competitionStageLabel
                    )}" disabled /></div>`
                  : ''
              }`
        }
        <div class="form-group" role="radiogroup" aria-labelledby="cd-rg-2"><label class="form-label" id="cd-rg-2">是否展示总排行榜</label>
          <label class="is-inline-flex-center-gap6-mr14"><input type="radio" name="show_total_ranking" value="1" ${
            contest.show_total_ranking === false ? '' : 'checked'
          } />是</label>
          <label class="is-inline-flex-center-gap6"><input type="radio" name="show_total_ranking" value="0" ${
            contest.show_total_ranking === false ? 'checked' : ''
          } />否</label>
        </div>
        ${
          contest.ongoing
            ? ''
            : `<div class="form-group"><label class="form-label">*赛事开始时间</label>
          <div class="auth-inline">
            <input class="field" type="date" name="start_date" value="${escapeHtml(startDateDefault)}" aria-label="赛事开始日期" />
            <input class="field" type="time" name="start_clock" value="${escapeHtml(startClockDefault)}" aria-label="赛事开始时间" />
          </div>
        </div>
        <div class="form-group"><label class="form-label">*赛事结束时间</label>
          <div class="auth-inline">
            <input class="field" type="date" name="end_date" value="${escapeHtml(endDateDefault)}" aria-label="赛事结束日期" />
            <input class="field" type="time" name="end_clock" value="${escapeHtml(endClockDefault)}" aria-label="赛事结束时间" />
          </div>
        </div>
        <div class="form-group ${
          (contest.organization_mode === 'huawei_team' || contest.organization_mode === 'gitcode_team') ? '' : 'is-hidden'
        }" data-signup-end-fields><label class="form-label">报名结束时间（可选，结束后队伍名单冻结并以本地为准）</label>
          <div class="auth-inline">
            <input class="field" type="date" name="signup_end_date" value="${escapeHtml(signupEndDateDefault)}" aria-label="报名结束日期" />
            <input class="field" type="time" name="signup_end_clock" value="${escapeHtml(signupEndClockDefault)}" aria-label="报名结束时间" />
          </div>
          <div class="form-hint is-form-hint-tertiary">须在赛事开始与结束时间之间；清空则不再冻结（提交后生效）。</div>
        </div>
        <div class="form-group" role="radiogroup" aria-labelledby="edit-freeze-mode-label"><label class="form-label" id="edit-freeze-mode-label">封榜</label>
          <label class="is-inline-flex-center-gap6-mr14"><input type="radio" name="freeze_mode" value="window" ${
            contest.freeze_ranking === true && contest.freeze_hide_ranking !== true ? 'checked' : ''
          } />限时封榜</label>
          <label class="is-inline-flex-center-gap6-mr14"><input type="radio" name="freeze_mode" value="hidden" ${
            contest.freeze_ranking === true && contest.freeze_hide_ranking === true ? 'checked' : ''
          } />关闭赛题排行榜</label>
          <label class="is-inline-flex-center-gap6"><input type="radio" name="freeze_mode" value="off" ${
            contest.freeze_ranking === true ? '' : 'checked'
          } />不封榜</label>
          <p class="form-hint is-form-hint-tertiary">限时封榜：赛事结束前指定分钟数内冻结排行榜，结束后恢复；关闭赛题排行榜：持续隐藏排行榜直至改回其他选项，普通用户仅可查看自己的提交记录；管理员不受影响</p>
        </div>
        <div class="form-group ${contest.freeze_ranking === true && contest.freeze_hide_ranking !== true ? '' : 'is-hidden'}" data-freeze-duration-group><label class="form-label">封榜时长（分钟）</label>
          <input class="field" type="number" name="freeze_duration" min="${FREEZE_DURATION_MIN}" max="${FREEZE_DURATION_MAX}" step="1" value="${Number(contest.freeze_duration || 30) || 30}" placeholder="${FREEZE_DURATION_MIN}-${FREEZE_DURATION_MAX}" />
        </div>
        <div class="form-group" role="radiogroup" aria-labelledby="cd-rg-deadline-remind"><label class="form-label" id="cd-rg-deadline-remind">截止提醒</label>
          <label class="is-inline-flex-center-gap6-mr14"><input type="radio" name="deadline_remind" value="1" ${
            contest.is_deadline_remind === true ? 'checked' : ''
          } />开启</label>
          <label class="is-inline-flex-center-gap6"><input type="radio" name="deadline_remind" value="0" ${
            contest.is_deadline_remind === true ? '' : 'checked'
          } />关闭</label>
          <p class="form-hint is-form-hint-tertiary">开启后，截止前指定天数内用户进入赛事详情时弹窗提醒</p>
        </div>
        <div class="form-group ${contest.is_deadline_remind === true ? '' : 'is-hidden'}" data-deadline-remind-days-group><label class="form-label">截止前提醒天数</label>
          <input class="field" type="number" name="deadline_remind_day" min="1" max="90" step="1" value="${Number(contest.deadline_remind_day || 7) || 7}" placeholder="1-90" />
        </div>
        ${isWebsiteAdminLocal() ? `<div class="form-group"><label class="form-label">首页展示顺序</label>
          <input class="field" type="number" name="home_display_order" min="-1" step="1" value="${Number(contest.home_display_order ?? -1)}" placeholder="-1" />
          <div class="form-hint is-form-hint-tertiary">首页「进行中的赛事」按该值从大到小展示前 6 个；-1 为默认，排在已设置顺序的赛事之后</div>
        </div>` : ''}
        <div class="form-group" role="radiogroup" aria-labelledby="cd-rg-3"><label class="form-label" id="cd-rg-3">*排名方式</label>
          <label class="is-inline-flex-center-gap6-mr14"><input type="radio" name="ranking_mode" value="num" ${
            contest.ranking_mode === 'num' ? 'checked' : ''
          } />按照通过题数排名</label>
          <label class="is-inline-flex-center-gap6"><input type="radio" name="ranking_mode" value="score" ${
            contest.ranking_mode === 'num' ? '' : 'checked'
          } />按照总分排名</label>
        </div>
        <div class="form-group ${contest.ranking_mode === 'num' ? 'is-hidden' : ''}" data-scoring-rule-group><label class="form-label">计分规则</label>
          <select class="select" name="scoring_rule">
            <option value="default" ${(contest.scoring_rule || 'default') === 'default' ? 'selected' : ''}>各题得分直接相加</option>
            <option value="difficulty_weighted" ${contest.scoring_rule === 'difficulty_weighted' ? 'selected' : ''}>得分×难度系数，每题第一名额外加难度×10分</option>
          </select>
        </div>
        <div class="form-group" role="radiogroup" aria-labelledby="cd-rg-4"><label class="form-label" id="cd-rg-4">是否需要报名</label>
          <label class="is-inline-flex-center-gap6-mr14"><input type="radio" name="signup_required" value="1" ${
            contest.signup_required === true ? 'checked' : ''
          } />是</label>
          <label class="is-inline-flex-center-gap6"><input type="radio" name="signup_required" value="0" ${
            contest.signup_required === true ? '' : 'checked'
          } />否</label>
        </div>
        <div class="form-group" role="radiogroup" aria-labelledby="cd-rg-5"><label class="form-label" id="cd-rg-5">是否展示评分规则</label>
          <label class="is-inline-flex-center-gap6-mr14"><input type="radio" name="scoring_rules_enabled" value="1" ${
            contest.scoring_rules_enabled === true ? 'checked' : ''
          } />是</label>
          <label class="is-inline-flex-center-gap6"><input type="radio" name="scoring_rules_enabled" value="0" ${
            contest.scoring_rules_enabled === true ? '' : 'checked'
          } />否</label>
        </div>
        <div class="form-group ${contest.scoring_rules_enabled === true ? '' : 'is-hidden'}" data-scoring-rules-fields>
          <div class="is-flex-center-gap8"><label class="form-label" for="scoring-rules-input">评分规则（Markdown）</label> <button type="button" class="btn small" data-action="regenerate-scoring-rules" title="按当前表单选项重新生成默认规则">重新生成默认规则</button> <button type="button" class="btn small" data-action="open-desc-fullscreen" data-fs-title="评分规则 - 全屏编辑" title="全屏编辑" aria-label="全屏编辑"><svg width="12" height="12" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M2 6V2h4M10 2h4v4M14 10v4h-4M6 14H2v-4"/></svg></button></div>
          <textarea class="textarea is-textarea-tall" name="scoring_rules_content" id="scoring-rules-input" rows="12" placeholder="评分规则内容，支持 Markdown">${escapeHtml(
            contest.scoring_rules_content || ''
          )}</textarea>
          <div class="form-hint is-form-hint-tertiary">以上默认规则根据当前表单选项自动生成，可直接修改。若修改了"计分规则/排名方式"等选项后需要重新生成默认规则，可点击"重新生成默认规则"（手动修改的内容会被覆盖）。</div>
        </div>
        <div class="form-group is-hidden" data-signup-mode-fields role="radiogroup" aria-labelledby="cd-rg-8"><label class="form-label" id="cd-rg-8">报名按钮模式</label>
          <label class="is-inline-flex-center-gap6-mr14"><input type="radio" name="signup_mode" value="internal_info" ${
            contest.signup_mode === 'external_link' || contest.signup_mode === 'internal_form' ? '' : 'checked'
          } />站内报名提示</label>
          ${!isExternalTeam && !contest.ongoing ? `<label><input type="radio" name="signup_mode" value="internal_form" ${contest.signup_mode === 'internal_form' ? 'checked' : ''} />完整站内报名</label>` : ''}
          <label class="is-inline-flex-center-gap6"><input type="radio" name="signup_mode" value="external_link" ${
            contest.signup_mode === 'external_link' ? 'checked' : ''
          } />外部报名链接</label>
        </div>
        ${!isExternalTeam && !contest.ongoing ? renderRegistrationConfig(contest, escapeHtml) : ''}
        <div class="form-group is-hidden" data-signup-url-fields><label class="form-label">报名链接</label><input class="field" type="url" name="signup_url" value="${escapeHtml(
          contest.signup_url || ''
        )}" placeholder="https://example.com/signup" />
        </div>
        <div class="form-group" role="group" aria-labelledby="cd-rg-6"><label class="form-label" id="cd-rg-6">GitCode 提交配置</label>
          <label class="is-inline-flex-center-gap6"><input type="checkbox" name="submit_enabled" value="1" ${
            contest.submit_enabled === true ? 'checked' : ''
          } />启用 GitCode 提交</label>
        </div>
        <div class="form-group is-hidden" data-submit-fields><label class="form-label">仓库 URL</label>
          <input class="field" type="url" name="submit_repo_url" value="${escapeHtml(
            contest.submit_repo_url || ''
          )}" placeholder="https://gitcode.com/cann/cann-ops-competitions/tree/master/03_university/.../submissions" />
          <div class="form-hint is-form-hint-tertiary">包含完整路径，如 https://gitcode.com/cann/cann-ops-competitions/tree/master/03_university/.../submissions</div>
        </div>
        <div class="form-group is-hidden" data-submit-fields><label class="form-label">比赛名称</label>
          <input class="field" type="text" name="submit_competition_name" value="${escapeHtml(
            contest.submit_competition_name || ''
          )}" placeholder="算子挑战赛江山赛区预赛" />
        </div>
        <div class="form-group" role="group" aria-labelledby="cd-rg-7"><label class="form-label" id="cd-rg-7">竞赛模式</label>
          <label class="is-inline-flex-center-gap6"><input type="checkbox" name="contest_mode_enabled" value="1" ${
            contest.contest_mode_enabled === true ? 'checked' : ''
          } />启用竞赛模式（隐藏部分测试点）</label>
        </div>
        <div class="form-group"><label class="form-label">公开测试点数量</label>
          <input class="field" type="number" name="visible_testcase_count" value="${Number(contest.visible_testcase_count || 0)}" min="0" step="1" ${managePermission?.visible_testcase_count_locked !== false ? 'disabled' : ''} />
          ${managePermission?.visible_testcase_count_locked === true ? '<div class="form-hint">已有题目，公开测试点数量已锁定。</div>' : ''}
          <div class="form-hint">前 N 个测试点对所有用户公开，之后的仅管理员可见。若 N 大于题目测试点数则全部公开，N=0 则全部隐藏。</div>
        </div>
        <div class="form-group"><label class="form-label" for="settings-performance-display-count">结果显示测试点数</label>
          <input class="field" type="number" id="settings-performance-display-count" name="performance_display_count" value="${contest.performance_display_count != null ? Number(contest.performance_display_count) : ''}" min="${contest.contest_mode_enabled === true ? Number(contest.visible_testcase_count || 0) : 0}" step="1" placeholder="留空跟随公开测试点数量" />
          <div class="form-hint">参赛者可见前 N 个测试点的评测结果与耗时（含排行榜最优耗时），其余测试点的结果与耗时显示为「隐藏」。留空 = 跟随公开测试点数量；不能小于公开测试点数量；填大于题目测试点数的数 = 全部显示；仅竞赛模式开启时生效，随时可改（含比赛进行中）。</div>
        </div>`
        }
        <div class="form-actions is-mt-18">
          <button class="btn" type="button" data-action="back-contest-list">取消</button>
          <button class="btn primary" type="submit">保存</button>
          <button class="btn" type="button" data-action="delete-contest">删除${contest.ongoing ? '题单' : '赛事'}</button>
        </div>
      </form>
    </section>
    ${contestAdminsHtml}`;
  }

  const rankingRowsModalHtml = `<div class="modal-mask is-hidden" id="contest-ranking-rows-modal">
      <section class="card section is-modal-ranking-rows" role="dialog" aria-modal="true" aria-label="排行榜表格" tabindex="-1">
        <div class="toolbar is-mb-12">
          <div>
            <h3 class="section-title is-mb-4">排行榜表格</h3>
            <div class="section-sub">${escapeHtml(contest.title || contest.name)}</div>
          </div>
          <div class="is-flex-center-gap8">
            <button class="btn small" type="button" data-action="download-ranking-rows">下载表格</button>
            <button class="btn small" type="button" data-action="close-ranking-rows">关闭</button>
          </div>
        </div>
        <div class="table-wrap is-overflow-auto">
          <table class="table is-min-width-1280">
            <thead>
              <tr>
                <th>题目</th>
                <th>题内排名</th>
                ${isExternalTeam ? '<th>队伍 ID</th><th>队伍名</th>' : ''}
                <th>CANNJudge ID</th>
                <th>CANNJudge用户名</th>
                ${showGroupNicknameCol ? '<th>组内昵称</th>' : ''}
                ${showGitCodeCols ? '<th>GitCode ID</th><th>GitCode用户名</th>' : ''}
                ${showHuaweiCols ? '<th>华为ID</th><th>华为用户名</th>' : ''}
                ${isHuaweiTeam ? '<th>邮箱</th>' : ''}
                <th>分数</th>
                <th>提交时间</th>
              </tr>
            </thead>
            <tbody id="contest-ranking-rows-body">
              <tr><td colspan="${rankingColspan}" class="empty">加载中…</td></tr>
            </tbody>
          </table>
        </div>
      </section>
    </div>`;

  const teamInfoModalHtml = isExternalTeam
    ? `<div class="modal-mask is-hidden" id="contest-team-info-modal">
      <section class="card section is-modal-ranking-rows" role="dialog" aria-modal="true" aria-label="队伍信息表" tabindex="-1">
        <div class="toolbar is-mb-12">
          <div>
            <h3 class="section-title is-mb-4">队伍信息表</h3>
            <div class="section-sub">${escapeHtml(contest.title || contest.name)}</div>
          </div>
          <div class="is-flex-center-gap8">
            <button class="btn small" type="button" data-action="download-team-info">下载表格</button>
            <button class="btn small" type="button" data-action="close-team-info">关闭</button>
          </div>
        </div>
        <div class="table-wrap is-overflow-auto">
          <table class="table ${teamInfoColspan >= 9 ? 'is-min-width-1280' : ''}">
            <thead>
              <tr>
                <th>队伍 ID</th>
                <th>队伍名</th>
                <th>CANNJudge ID</th>
                <th>CANNJudge用户名</th>
                ${showGroupNicknameCol ? '<th>组内昵称</th>' : ''}
                ${showGitCodeCols ? '<th>GitCode ID</th><th>GitCode用户名</th>' : ''}
                ${showHuaweiCols ? '<th>华为ID</th><th>华为用户名</th>' : ''}
                ${isHuaweiTeam ? '<th>邮箱</th>' : ''}
                ${isIctContest ? '<th>学校</th><th>二级学院</th>' : ''}
              </tr>
            </thead>
            <tbody id="contest-team-info-body">
              <tr><td colspan="${teamInfoColspan}" class="empty">加载中…</td></tr>
            </tbody>
           </table>
         </div>
       </section>
     </div>`
    : '';

  const syncTeamsModalHtml = isExternalTeam && signupEnded
    ? `<div class="modal-mask is-hidden" id="contest-sync-teams-modal">
      <section class="card section is-modal-sync" role="dialog" aria-modal="true" aria-labelledby="contest-sync-teams-title" tabindex="-1">
        <div class="toolbar is-mb-12">
          <div>
            <h3 class="section-title is-mb-4" id="contest-sync-teams-title">同步队伍</h3>
            <div class="section-sub">${escapeHtml(contest.title || contest.name)}</div>
          </div>
        </div>
        <p id="contest-sync-teams-status-text" class="is-modal-sync-status" aria-live="polite">同步中…</p>
        <div class="toolbar" style="justify-content: flex-end;">
          <button class="btn small" type="button" data-action="background-sync-teams" style="display: none;">后台运行</button>
          <button class="btn small" type="button" data-action="cancel-sync-teams" style="display: none;">取消同步</button>
          <button class="btn small" type="button" data-action="close-sync-teams-modal" style="display: none;">关闭</button>
        </div>
      </section>
    </div>`
    : '';

  // 注：外层使用 drawer-shell 以统一“去外层卡片框、单内容框”的布局；group-admin 侧内层 `.card` 的
  // 双层框问题属待统一项（M8，暂缓），非本次遗漏。
  const contentHtml = `<section class="admin-main-drawer drawer-shell${tab === 'problems' ? ' drawer-problem-shell' : ''}">
      <div class="left">
      <div class="toolbar">
        <div class="is-flex-center-gap10">
          <a class="btn small" href="${hashPath(groupAdminBackPath)}">← 返回</a>
          <h3 class="section-title is-mb-0">${escapeHtml(contest.title || contest.name)}</h3>
        </div>
        <div class="is-flex-center-gap8">
          <button class="btn small" type="button" data-action="open-ranking-rows">排行榜表格</button>
          ${isExternalTeam ? '<button class="btn small" type="button" data-action="open-team-info">队伍信息表</button>' : ''}
          ${/* [评审 F-P3-5] 原 role !== 'group_assistant' 比较恒真（manage-permission 不含助教角色）已删；本页 requireAdmin 仅组长可达，同步（写操作）对助教不可见 */ ''}
          ${isExternalTeam && signupEnded && managePermission?.role ? '<button class="btn small" type="button" data-action="sync-teams" >同步队伍</button>' : ''}
          ${isContestScreenAdminRole(managePermission?.role) ? `<a class="btn small" href="${hashPath(`/contest/${pathSeg(String(contest?._id || contest?.id || contestId || ''))}/screen`)}" target="_blank" rel="noopener noreferrer">全屏排行榜</a>` : ''}
          <a class="btn small" href="${hashPath(contestPublicPath)}">前台预览</a>
        </div>
      </div>
      <div class="tabs">
        ${detailTabs
          .map((item) => {
            if (inOpenAdminMode || inContestAdminMode) {
              const targetQuery =
                item.key === 'settings'
                  ? compact({ tab: 'settings', size: item.key === tab ? size : undefined })
                  : compact({ tab: item.key, size: item.key === tab ? size : undefined });
              return `<a href="${hashPath(groupAdminContestBase, targetQuery)}" class="${tab === item.key ? 'active' : ''}" ${tab === item.key ? 'aria-current="page"' : ''}>${item.label}</a>`;
            }
            const target =
              item.key === 'problems'
                ? hashPath(`${groupAdminContestBase}/problems`, compact({ size: item.key === tab ? size : undefined }))
                : item.key === 'settings'
                  ? hashPath(groupAdminContestBase, compact({ size: item.key === tab ? size : undefined }))
                  : hashPath(groupAdminContestBase, compact({ tab: item.key, size: item.key === tab ? size : undefined }));
            return `<a href="${target}" class="${tab === item.key ? 'active' : ''}" ${tab === item.key ? 'aria-current="page"' : ''}>${item.label}</a>`;
          })
          .join('')}
      </div>
      ${body}
      </div>
      ${problemsDrawerHtml}
    </section>
    ${rankingRowsModalHtml}
    ${teamInfoModalHtml}
    ${syncTeamsModalHtml}
    <div class="modal-mask is-hidden" id="desc-fullscreen-modal">
      <section class="card section is-modal-desc-fullscreen" role="dialog" aria-modal="true" aria-labelledby="desc-fullscreen-title" tabindex="-1">
        <div class="toolbar is-mb-8">
          <div>
            <h3 class="section-title is-mb-2" id="desc-fullscreen-title">题目描述 - 全屏编辑</h3>
            <div class="section-sub">支持 Markdown 语法，按 Esc 或点击关闭退出</div>
          </div>
          <button class="btn small" type="button" data-action="close-desc-fullscreen">关闭</button>
        </div>
        <textarea class="textarea is-desc-fullscreen-textarea" id="desc-fullscreen-textarea" aria-label="题目描述内容" placeholder="支持 Markdown 语法，例如：&#10;## 算子描述&#10;计算 y = x1 + x2&#10;&#10;## 输入&#10;- x1: Tensor, float32&#10;- x2: Tensor, float32&#10;&#10;## 输出&#10;- y: Tensor, float32"></textarea>
      </section>
    </div>
    ${contest.group_id ? renderTheoryExamModalHTML(null, (inOpenAdminMode || inContestAdminMode) ? 'global' : 'group') : ''}`;
  const html = inOpenAdminMode
    ? shellAdmin(contentHtml, contest.ongoing ? 'open-problems' : 'open-contests', { publicGroup: group })
    : inContestAdminMode
      ? shellDefault(`<main class="page-main">${contentHtml}</main>`, { top: 'contests' })
      : shellGroupAdmin(contentHtml, 'contests', groupId, group.title || group.name, { group });

  return {
    html,
    bind() {
      registrationPanel?.bind();
      if (prevContestDetailKeydownHandler) {
        app.removeEventListener('keydown', prevContestDetailKeydownHandler);
        prevContestDetailKeydownHandler = null;
      }
      if (prevContestDetailSubmitHandler) {
        app.removeEventListener('submit', prevContestDetailSubmitHandler, true);
        prevContestDetailSubmitHandler = null;
      }
      const rankingRowsModal = app.querySelector('#contest-ranking-rows-modal');
      const rankingRowsTabTrap = createModalTabTrap(rankingRowsModal);
      const rankingRowsBody = app.querySelector('#contest-ranking-rows-body');
      let cachedRankingRows = null;
      // CSV 公式注入防护：以 = + - @ 制表符 回车 开头的值前置单引号（OWASP 六项清单），Excel/WPS 按文本处理。
      // 排行榜表与队伍信息表共用同一转义实现
      const csvCell = (value) => {
        const raw = String(value ?? '');
        const safe = /^[=+\-\t\r@]/.test(raw) ? `'${raw}` : raw;
        return `"${safe.replace(/"/g, '""')}"`;
      };
      const buildRankingRowsCsv = (rows) => {
        const rankMap = new Map();
        const tableRows = [
          [
            '题目',
            '题内排名',
            ...(isExternalTeam ? ['队伍 ID', '队伍名'] : []),
            'CANNJudge ID',
            'CANNJudge用户名',
            ...(showGroupNicknameCol ? ['组内昵称'] : []),
            ...(showGitCodeCols ? ['GitCode ID', 'GitCode用户名'] : []),
            ...(showHuaweiCols ? ['华为ID', '华为用户名'] : []),
            ...(isHuaweiTeam ? ['邮箱'] : []),
            '分数',
            '提交时间'
          ]
        ];
        (Array.isArray(rows) ? rows : []).forEach((row) => {
          const problemName = String(row?.problem_name || '-');
          const rank = (rankMap.get(problemName) || 0) + 1;
          rankMap.set(problemName, rank);
          const score = Number(row?.score);
          tableRows.push([
            problemName,
            rank,
            ...(isExternalTeam ? [row?.team_id || '', row?.team_name || ''] : []),
            row?.cannjudge_user_id ?? '',
            row?.cannjudge_username || '',
            ...(showGroupNicknameCol ? [row?.group_nickname || ''] : []),
            ...(showGitCodeCols ? [row?.gitcode_id || '', row?.gitcode_username || ''] : []),
            ...(showHuaweiCols ? [row?.huawei_id || '', row?.huawei_username || ''] : []),
            ...(isHuaweiTeam ? [row?.email || ''] : []),
            Number.isFinite(score) ? score.toFixed(2) : '',
            fmtDate(row?.submission_time)
          ]);
        });
        return `\ufeff${tableRows.map((row) => row.map(csvCell).join(',')).join('\n')}\n`;
      };

      const renderRankingRowsTable = (rows) => {
        if (!rankingRowsBody) return;
        if (!Array.isArray(rows) || rows.length === 0) {
          rankingRowsBody.innerHTML = `<tr><td colspan="${rankingColspan}" class="empty">暂无排行榜数据</td></tr>`;
          return;
        }
        const rankMap = new Map();
        rankingRowsBody.innerHTML = rows
          .map((row) => {
            const problemName = String(row?.problem_name || '-');
            const rank = (rankMap.get(problemName) || 0) + 1;
            rankMap.set(problemName, rank);
            const score = Number(row?.score);
            const scoreText = Number.isFinite(score) ? score.toFixed(2) : '-';
            return `<tr>
              <td>${escapeHtml(problemName)}</td>
              <td>${rank}</td>
              ${isExternalTeam ? `<td>${escapeHtml(row?.team_id || '-')}</td><td>${escapeHtml(row?.team_name || '-')}</td>` : ''}
              <td>${escapeHtml(row?.cannjudge_user_id ?? '-')}</td>
              <td>${escapeHtml(row?.cannjudge_username || '-')}</td>
              ${showGroupNicknameCol ? `<td>${escapeHtml(row?.group_nickname || '-')}</td>` : ''}
              ${showGitCodeCols ? `<td>${escapeHtml(row?.gitcode_id || '-')}</td><td>${escapeHtml(row?.gitcode_username || '-')}</td>` : ''}
              ${showHuaweiCols ? `<td>${escapeHtml(row?.huawei_id || '-')}</td><td>${escapeHtml(row?.huawei_username || '-')}</td>` : ''}
              ${isHuaweiTeam ? `<td>${escapeHtml(row?.email || '-')}</td>` : ''}
              <td>${escapeHtml(scoreText)}</td>
              <td>${fmtDate(row?.submission_time)}</td>
            </tr>`;
          })
          .join('');
      };

      const openRankingRowsBtn = app.querySelector('[data-action="open-ranking-rows"]');
      // 焦点归还触发按钮记录：声明在两个兄弟块之前的父作用域（P0-3 回归修复——
      // 原声明在下方 if(rankingRowsModal) 块内，open handler 里赋值会 ReferenceError）
      let rankingRowsTriggerBtn = null;
      if (openRankingRowsBtn && rankingRowsModal && rankingRowsBody) {
        openRankingRowsBtn.addEventListener('click', async () => {
          rankingRowsTriggerBtn = openRankingRowsBtn;
          openOverlayModal(rankingRowsModal, 'contest-ranking-rows');
          const rankingCloseBtn = rankingRowsModal.querySelector('[data-action="close-ranking-rows"]');
          if (rankingCloseBtn) try { rankingCloseBtn.focus({ preventScroll: true }); } catch { rankingCloseBtn.focus(); }
          cachedRankingRows = null;
          rankingRowsBody.innerHTML = `<tr><td colspan="${rankingColspan}" class="empty">加载中…</td></tr>`;
          try {
            const rows = await api(`/api/contests/${contestId}/problem-ranking-rows`, {
              query: {}
            });
            cachedRankingRows = rows;
            renderRankingRowsTable(rows);
          } catch (error) {
            rankingRowsBody.innerHTML = `<tr><td colspan="${rankingColspan}" class="empty">${escapeHtml(
              error.message || '加载失败'
            )}</td></tr>`;
          }
        });
      }

      const downloadRankingRowsBtn = app.querySelector('[data-action="download-ranking-rows"]');
      if (downloadRankingRowsBtn) {
        downloadRankingRowsBtn.addEventListener('click', async () => {
          const originalText = downloadRankingRowsBtn.textContent;
          downloadRankingRowsBtn.disabled = true;
          downloadRankingRowsBtn.textContent = '下载中…';
          try {
            if (!Array.isArray(cachedRankingRows)) {
              cachedRankingRows = await api(`/api/contests/${contestId}/problem-ranking-rows`, {
                query: {}
              });
              renderRankingRowsTable(cachedRankingRows);
            }
            const blob = new Blob([buildRankingRowsCsv(cachedRankingRows)], { type: 'text/csv;charset=utf-8' });
            const fileBase = String(contest.name || contest.title || 'contest')
              .replace(/[^A-Za-z0-9._-]+/g, '_')
              .replace(/_+/g, '_')
              .replace(/^_+|_+$/g, '') || 'contest';
            triggerBlobDownload(blob, `${fileBase}_ranking_table.csv`);
            showToast('表格已开始下载');
          } catch (error) {
            showToast(extractApiErrorMessage(error, '下载表格失败'), 'error');
          } finally {
            downloadRankingRowsBtn.disabled = false;
            downloadRankingRowsBtn.textContent = originalText || '下载表格';
          }
        });
      }

      if (rankingRowsModal) {
        // 统一关闭路径 + 焦点归还触发按钮（评审 B8：对齐队伍信息表弹窗模式，
        // 键盘用户关闭后焦点不再丢到 body）
        const closeRankingRowsModal = () => {
          closeOverlayModal(rankingRowsModal, 'contest-ranking-rows');
          if (rankingRowsTriggerBtn && rankingRowsTriggerBtn.isConnected) {
            try { rankingRowsTriggerBtn.focus({ preventScroll: true }); } catch { rankingRowsTriggerBtn.focus(); }
          }
          rankingRowsTriggerBtn = null;
        };
        app.querySelectorAll('[data-action="close-ranking-rows"]').forEach((button) => {
          button.addEventListener('click', () => {
            closeRankingRowsModal();
          });
        });
        rankingRowsModal.addEventListener('click', (event) => {
          if (event.target === rankingRowsModal) {
            closeRankingRowsModal();
          }
        });
        rankingRowsModal.addEventListener('keydown', (e) => {
          if (getComputedStyle(rankingRowsModal).display === 'none') return;
          if (e.key === 'Escape') {
            e.preventDefault();
            closeRankingRowsModal();
          } else { rankingRowsTabTrap(e); }
        });
      }

      const teamInfoModal = app.querySelector('#contest-team-info-modal');
      const teamInfoTabTrap = createModalTabTrap(teamInfoModal);
      const teamInfoBody = app.querySelector('#contest-team-info-body');
      // 焦点归还：记录打开时的触发按钮，关闭时归还（与同步弹窗同款模式）
      let teamInfoTriggerBtn = null;
      let cachedTeamInfoRows = null;
      const buildTeamInfoCsv = (rows) => {
        const tableRows = [
          [
            '队伍 ID',
            '队伍名',
            'CANNJudge ID',
            'CANNJudge用户名',
            ...(showGroupNicknameCol ? ['组内昵称'] : []),
            ...(showGitCodeCols ? ['GitCode ID', 'GitCode用户名'] : []),
            ...(showHuaweiCols ? ['华为ID', '华为用户名'] : []),
            ...(isHuaweiTeam ? ['邮箱'] : []),
            ...(isIctContest ? ['学校', '二级学院'] : [])
          ]
        ];
        (Array.isArray(rows) ? rows : []).forEach((row) => {
          tableRows.push([
            row?.team_id || '',
            row?.team_name || '',
            row?.cannjudge_user_id ?? '',
            row?.cannjudge_username || '',
            ...(showGroupNicknameCol ? [row?.group_nickname || ''] : []),
            ...(showGitCodeCols ? [row?.gitcode_id || '', row?.gitcode_username || ''] : []),
            ...(showHuaweiCols ? [row?.huawei_id || '', row?.huawei_username || ''] : []),
            ...(isHuaweiTeam ? [row?.email || ''] : []),
            ...(isIctContest ? [row?.academy_name || '', row?.secondary_academy_name || ''] : [])
          ]);
        });
        return `\ufeff${tableRows.map((row) => row.map(csvCell).join(',')).join('\n')}\n`;
      };
      const renderTeamInfoTable = (rows) => {
        if (!teamInfoBody) return;
        if (!Array.isArray(rows) || rows.length === 0) {
          teamInfoBody.innerHTML = `<tr><td colspan="${teamInfoColspan}" class="empty">暂无队伍数据</td></tr>`;
          return;
        }
        teamInfoBody.innerHTML = rows
          .map((row) => `<tr>
              <td>${escapeHtml(row?.team_id || '-')}</td>
              <td>${escapeHtml(row?.team_name || '-')}</td>
              <td>${escapeHtml(row?.cannjudge_user_id ?? '-')}</td>
              <td>${escapeHtml(row?.cannjudge_username || '-')}</td>
              ${showGroupNicknameCol ? `<td>${escapeHtml(row?.group_nickname || '-')}</td>` : ''}
              ${showGitCodeCols ? `<td>${escapeHtml(row?.gitcode_id || '-')}</td><td>${escapeHtml(row?.gitcode_username || '-')}</td>` : ''}
              ${showHuaweiCols ? `<td>${escapeHtml(row?.huawei_id || '-')}</td><td>${escapeHtml(row?.huawei_username || '-')}</td>` : ''}
              ${isHuaweiTeam ? `<td>${escapeHtml(row?.email || '-')}</td>` : ''}
              ${isIctContest ? `<td>${escapeHtml(row?.academy_name || '-')}</td><td>${escapeHtml(row?.secondary_academy_name || '-')}</td>` : ''}
            </tr>`)
          .join('');
      };

      const openTeamInfoBtn = app.querySelector('[data-action="open-team-info"]');
      if (openTeamInfoBtn && teamInfoModal && teamInfoBody) {
        openTeamInfoBtn.addEventListener('click', async () => {
          teamInfoTriggerBtn = openTeamInfoBtn;
          openOverlayModal(teamInfoModal, 'contest-team-info');
          const teamInfoCloseBtn = teamInfoModal.querySelector('[data-action="close-team-info"]');
          if (teamInfoCloseBtn) try { teamInfoCloseBtn.focus({ preventScroll: true }); } catch { teamInfoCloseBtn.focus(); }
          cachedTeamInfoRows = null;
          teamInfoBody.innerHTML = `<tr><td colspan="${teamInfoColspan}" class="empty">加载中…</td></tr>`;
          try {
            const rows = await api(`/api/contests/${contestId}/team-info-rows`, {
              query: {}
            });
            cachedTeamInfoRows = rows;
            renderTeamInfoTable(rows);
          } catch (error) {
            teamInfoBody.innerHTML = `<tr><td colspan="${teamInfoColspan}" class="empty">${escapeHtml(
              error.message || '加载失败'
            )}</td></tr>`;
          }
        });
      }

      const downloadTeamInfoBtn = app.querySelector('[data-action="download-team-info"]');
      if (downloadTeamInfoBtn) {
        downloadTeamInfoBtn.addEventListener('click', async () => {
          const originalText = downloadTeamInfoBtn.textContent;
          downloadTeamInfoBtn.disabled = true;
          downloadTeamInfoBtn.textContent = '下载中…';
          try {
            if (!Array.isArray(cachedTeamInfoRows)) {
              cachedTeamInfoRows = await api(`/api/contests/${contestId}/team-info-rows`, {
                query: {}
              });
              renderTeamInfoTable(cachedTeamInfoRows);
            }
            const blob = new Blob([buildTeamInfoCsv(cachedTeamInfoRows)], { type: 'text/csv;charset=utf-8' });
            const fileBase = String(contest.name || contest.title || 'contest')
              .replace(/[^A-Za-z0-9._-]+/g, '_')
              .replace(/_+/g, '_')
              .replace(/^_+|_+$/g, '') || 'contest';
            triggerBlobDownload(blob, `${fileBase}_team_info.csv`);
            showToast('表格已开始下载');
          } catch (error) {
            showToast(extractApiErrorMessage(error, '下载表格失败'), 'error');
          } finally {
            downloadTeamInfoBtn.disabled = false;
            downloadTeamInfoBtn.textContent = originalText || '下载表格';
          }
        });
      }

      if (teamInfoModal) {
        // 统一关闭路径：关闭弹窗并把焦点归还到打开时的触发按钮
        // （键盘用户关闭后不会把焦点丢到 body；与同步弹窗同款模式）
        const closeTeamInfoModal = () => {
          closeOverlayModal(teamInfoModal, 'contest-team-info');
          if (teamInfoTriggerBtn && teamInfoTriggerBtn.isConnected) {
            try { teamInfoTriggerBtn.focus({ preventScroll: true }); } catch { teamInfoTriggerBtn.focus(); }
          }
          teamInfoTriggerBtn = null;
        };
        app.querySelectorAll('[data-action="close-team-info"]').forEach((button) => {
          button.addEventListener('click', () => {
            closeTeamInfoModal();
          });
        });
        teamInfoModal.addEventListener('click', (event) => {
          if (event.target === teamInfoModal) {
            closeTeamInfoModal();
          }
        });
        teamInfoModal.addEventListener('keydown', (e) => {
          if (getComputedStyle(teamInfoModal).display === 'none') return;
          if (e.key === 'Escape') {
            e.preventDefault();
            closeTeamInfoModal();
          } else { teamInfoTabTrap(e); }
        });
      }

      // 终态新鲜度助手：finishedAt 缺失返回 null（视为新鲜，保持向后兼容）。
      // [评审 A-P3-13] 原 st0FinishedAt 命名无语义，改名
      const parseSyncFinishedAtMs = (status) => {
        if (!status?.finishedAt) return null;
        const ts = new Date(status.finishedAt).getTime();
        return Number.isFinite(ts) ? ts : null;
      };
      // 同步队伍：阻断式弹窗模式——进度/取消/结果全在弹窗内，遮罩与 Esc 不关闭，
      // 只能通过"取消同步"（带确认）或终态"关闭"退出；页面加载时若任务在跑自动恢复弹窗
      const syncTeamsBtn = app.querySelector('[data-action="sync-teams"]');
      const syncModal = app.querySelector('#contest-sync-teams-modal');
      const syncTabTrap = createModalTabTrap(syncModal);
      const syncModalStatusText = app.querySelector('#contest-sync-teams-status-text');
      const syncModalCancelBtn = app.querySelector('[data-action="cancel-sync-teams"]');
      const syncModalCloseBtn = app.querySelector('[data-action="close-sync-teams-modal"]');
      const syncModalBackgroundBtn = app.querySelector('[data-action="background-sync-teams"]');
      if (syncTeamsBtn && syncModal && syncModalStatusText) {
        unlockBodyForModal('contest-sync-teams');
        const SYNC_TEAMS_BTN_TEXT = '同步队伍';
        // 后台运行标记持久化到 sessionStorage：页面重渲染/导航回来后不自动恢复弹窗抢焦点，
        // 而是保持后台态（进度显示在按钮上，终态 toast 通知）
        const syncBackgroundFlagKey = `contest-sync-teams-background:${contestId}`;
        // [评审 U-P3-18] 自动恢复标记：每个会话只自动恢复弹窗一次，此后切页签默认
        // 后台态（按钮显示进度）——原实现同步中每次页签切换都弹窗抢焦点
        const syncRestoredFlagKey = `contest-sync-teams-restored:${contestId}`;
        let syncPollTimer = null;
        let syncCancelling = false;
        // 终态标志：终态后 Esc 可关闭弹窗（同步中仍阻断防误关）
        let syncTerminal = false;
        // 连续查询失败计数：达到阈值后放出"关闭"逃生口（网络中断/服务异常时
        // 用户不至于被永远困在弹窗里；任务仍在服务端运行，关闭不中断任务）
        let syncStatusFailStreak = 0;
        let syncPersistentFailure = false;
        let syncInBackground = false;
        try { syncInBackground = sessionStorage.getItem(syncBackgroundFlagKey) === '1'; } catch { /* 存储不可用时忽略 */ }
        const stopSyncPolling = () => {
          if (syncPollTimer) { clearTimeout(syncPollTimer); syncPollTimer = null; }
        };
        const clearSyncBackgroundFlag = () => {
          syncInBackground = false;
          try { sessionStorage.removeItem(syncBackgroundFlagKey); } catch { /* 存储不可用时忽略 */ }
        };
        const focusSyncModalContainer = () => {
          // syncModal 是 .modal-mask div（无 tabindex，focus() 是 no-op）；
          // tabindex="-1" 在子元素 section.is-modal-sync 上——聚焦它才有效
          const focusTarget = syncModal.querySelector('.is-modal-sync') || syncModal;
          try { focusTarget.focus({ preventScroll: true }); } catch { focusTarget.focus(); }
        };
        // 终态时取消按钮被隐藏，浏览器会把焦点丢到 body——挂在弹窗元素上的
        // Esc/Tab 处理器随之失效。终态统一把焦点移到刚显示的"关闭"按钮。
        const focusSyncModalCloseBtn = () => {
          if (!syncModalCloseBtn) { focusSyncModalContainer(); return; }
          try { syncModalCloseBtn.focus({ preventScroll: true }); } catch { syncModalCloseBtn.focus(); }
        };
        const setSyncModalUi = ({ text, cancelVisible, cancelDisabled, cancelText, closeVisible, backgroundVisible }) => {
          // 仅在文案真实变化时写入，避免 aria-live 每 2s 轮询重复播报相同内容
          if (syncModalStatusText.textContent !== text) syncModalStatusText.textContent = text;
          if (syncModalCancelBtn) {
            syncModalCancelBtn.style.display = cancelVisible ? '' : 'none';
            syncModalCancelBtn.disabled = cancelDisabled === true;
            if (cancelText) syncModalCancelBtn.textContent = cancelText;
          }
          if (syncModalCloseBtn) {
            syncModalCloseBtn.style.display = closeVisible ? '' : 'none';
          }
          if (syncModalBackgroundBtn) {
            syncModalBackgroundBtn.style.display = backgroundVisible ? '' : 'none';
          }
        };
        const closeSyncModal = () => {
          stopSyncPolling();
          syncCancelling = false;
          syncTerminal = false;
          syncStatusFailStreak = 0;
          syncPersistentFailure = false;
          clearSyncBackgroundFlag();
          closeOverlayModal(syncModal, 'contest-sync-teams');
          // 还原按钮文案：后台态（按钮显示"同步中… x/y"）重开弹窗后终态关闭时，
          // 后台标记已被 openSyncModalAndPoll 清除，notifySyncTerminalInBackground
          // 不会触发，若不在此还原按钮将永远停留在进度文案
          if (syncTeamsBtn && syncTeamsBtn.isConnected && syncTeamsBtn.textContent !== SYNC_TEAMS_BTN_TEXT) {
            syncTeamsBtn.textContent = SYNC_TEAMS_BTN_TEXT;
          }
          if (syncTeamsBtn && syncTeamsBtn.isConnected) syncTeamsBtn.focus();
        };
        // 后台运行的终态通知：toast 告知结果并还原按钮（不再把终态写进隐藏弹窗成黑洞）
        const notifySyncTerminalInBackground = (summary, isError) => {
          clearSyncBackgroundFlag();
          stopSyncPolling();
          if (syncTeamsBtn && syncTeamsBtn.isConnected && syncTeamsBtn.textContent !== SYNC_TEAMS_BTN_TEXT) {
            syncTeamsBtn.textContent = SYNC_TEAMS_BTN_TEXT;
          }
          // 完成摘要含核查/变动/移除/失败与运营注记等多行内容，默认 3.2s 不够读（评审 B8）
          // [评审 U-P3-14/A-P3-5] 类型语义与页载补播路径对齐：error/warning/success
          if (isError === true) showToast(summary, 'error', 8000);
          else if (isError === 'warning') showToast(summary, 'warning', 8000);
          else showToast(summary, 'success', 8000);
        };
        // 后台运行：关弹窗但任务与轮询继续，按钮显示进度态
        const backgroundSyncModal = () => {
          closeOverlayModal(syncModal, 'contest-sync-teams');
          syncInBackground = true;
          try { sessionStorage.setItem(syncBackgroundFlagKey, '1'); } catch { /* 存储不可用时忽略 */ }
          if (syncTeamsBtn && syncTeamsBtn.isConnected) {
            syncTeamsBtn.textContent = '同步中…';
            syncTeamsBtn.focus();
          }
        };
        // [评审 F-P3-11/A-P3-12] 终态摘要统一构造：此前弹窗与页载 toast 两处近似重复
        // 实现易漂移；"移除 X，其中改名/迁移 Y"在 Y>X 时数字矛盾，改顿号并列
        const formatSyncTerminalSummary = (status) => {
          const failedCount = Array.isArray(status.failed) ? status.failed.length : 0;
          // 变动构成拆分（评审 B4）：movedOrRenamed=仅改名/迁移未变成员数，
          // 管理员对账时需区分"真实成员变动"与"队伍改名"
          const movedOrRenamed = Number(status.movedOrRenamed || 0);
          const changedDetail = movedOrRenamed > 0
              ? `变动 ${status.changed}（移除 ${status.removed}、改名/迁移 ${movedOrRenamed}）`
              : `变动 ${status.changed}（移除 ${status.removed}）`;
          return `同步完成：核查 ${status.checked} 人，${changedDetail}，失败 ${failedCount}`;
        };
        const renderSyncResult = (status) => {
          if (status.status === 'completed') {
            const summary = `${formatSyncTerminalSummary(status)}\n注：仅核对本地已有成员与外部的一致性；外部新增报名需临时清空报名结束时间后由用户刷新补录`;
            if (syncInBackground) {
              // [评审 U-P3-5] 重建失败需人工重试——warning 而非 success（与页载补播一致）
              notifySyncTerminalInBackground(
                status.rankingRebuildFailed === true
                  ? `${summary}；排行榜重建失败，10 分钟冷却后再次同步可自动重试`
                  : summary,
                status.rankingRebuildFailed === true ? 'warning' : false
              );
              return;
            }
            syncTerminal = true;
            if (status.rankingRebuildFailed === true) {
              setSyncModalUi({
                text: `${summary}\n排行榜重建失败：10 分钟冷却后再次点击"同步队伍"可自动重试重建`,
                cancelVisible: false, closeVisible: true
              });
            } else {
              setSyncModalUi({ text: summary, cancelVisible: false, closeVisible: true });
            }
            focusSyncModalCloseBtn();
          } else if (status.status === 'cancelled') {
            const summary = `同步已取消：已核查 ${status.checked}/${status.total} 人，已完成的变更保留`;
            if (syncInBackground) {
              // [评审 A-P3-5] cancelled 用 warning（与页载补播路径一致，原 success 语义错位）
              notifySyncTerminalInBackground(summary, 'warning');
              return;
            }
            syncTerminal = true;
            setSyncModalUi({
              text: summary,
              cancelVisible: false, closeVisible: true
            });
            focusSyncModalCloseBtn();
          } else {
            const summary = `同步失败：${status.error || '未知错误'}`;
            if (syncInBackground) {
              notifySyncTerminalInBackground(summary, true);
              return;
            }
            syncTerminal = true;
            setSyncModalUi({
              text: summary,
              cancelVisible: false, closeVisible: true
            });
            focusSyncModalCloseBtn();
          }
        };
        const pollSyncStatus = () => {
          stopSyncPolling();
          syncPollTimer = setTimeout(async () => {
            if (!syncModal.isConnected) { stopSyncPolling(); return; }
            try {
              const result = await api(`/api/contests/${contestId}/sync-teams/status`, {
                query: {}
              });
              const status = result?.status;
              if (status) {
                // 查询成功即恢复：清除连续失败计数与逃生口状态
                syncStatusFailStreak = 0;
                syncPersistentFailure = false;
              }
              if (!status) {
                if (syncInBackground) {
                  notifySyncTerminalInBackground('同步任务已结束', false);
                  return;
                }
                syncTerminal = true;
                setSyncModalUi({ text: '同步任务已结束', cancelVisible: false, closeVisible: true });
                focusSyncModalCloseBtn();
                return;
              }
              if (status.status === 'running') {
                if (syncInBackground) {
                  // 后台态：进度显示在按钮上，不写弹窗
                  const progressText = `同步中… ${status.checked}/${status.total}`;
                  if (syncTeamsBtn && syncTeamsBtn.isConnected && syncTeamsBtn.textContent !== progressText) {
                    syncTeamsBtn.textContent = progressText;
                  }
                  pollSyncStatus();
                  return;
                }
                setSyncModalUi({
                  text: syncCancelling
                    ? `取消中…（当前成员完成后停止）\n已核查 ${status.checked}/${status.total} 人`
                    : `同步中：已核查 ${status.checked}/${status.total} 人`,
                  cancelVisible: true,
                  cancelDisabled: syncCancelling,
                  cancelText: syncCancelling ? '取消中…' : '取消同步',
                  closeVisible: false,
                  backgroundVisible: !syncCancelling
                });
                pollSyncStatus();
                return;
              }
              renderSyncResult(status);
            } catch (error) {
              // 瞬时查询失败：任务可能仍在跑，保留取消按钮并继续轮询（下次成功即恢复）。
              // 连续多次失败（网络中断/服务异常）后放出"关闭"逃生口：
              // 用户可关闭弹窗稍后重查，任务仍在服务端运行不受影响
              syncStatusFailStreak += 1;
              if (syncStatusFailStreak >= 5) syncPersistentFailure = true;
              const persistentHint = syncPersistentFailure
                ? '\n已连续多次查询失败，可关闭弹窗稍后点击"同步队伍"重试查看'
                : '';
              setSyncModalUi({
                text: `查询同步进度失败：${extractApiErrorMessage(error, '请稍后重试')}${persistentHint}`,
                // [评审 U-P3-9] 与 running 成功分支对齐：取消中仍显示禁用的"取消中…"
                // 按钮（原 !syncCancelling 会在网络抖动时隐藏按钮，两分支口径相反）
                cancelVisible: true,
                cancelDisabled: syncCancelling,
                cancelText: syncCancelling ? '取消中…' : '取消同步',
                closeVisible: syncPersistentFailure,
                backgroundVisible: !syncCancelling
              });
              pollSyncStatus();
            }
          }, 2000);
        };
        const openSyncModalAndPoll = () => {
          openOverlayModal(syncModal, 'contest-sync-teams');
          syncCancelling = false;
          syncTerminal = false;
          syncStatusFailStreak = 0;
          syncPersistentFailure = false;
          clearSyncBackgroundFlag();
          try { sessionStorage.removeItem(syncRestoredFlagKey); } catch { /* 存储不可用时忽略 */ }
          setSyncModalUi({
            text: '同步中…',
            cancelVisible: true, cancelDisabled: false, cancelText: '取消同步',
            closeVisible: false,
            backgroundVisible: true
          });
          // 焦点管理：打开后聚焦取消按钮（键盘用户可感知弹窗）
          if (syncModalCancelBtn) try { syncModalCancelBtn.focus({ preventScroll: true }); } catch { syncModalCancelBtn.focus(); }
          pollSyncStatus();
        };
        syncTeamsBtn.addEventListener('click', async () => {
          // 后台运行态：按钮文案为"同步中…"，点击直接打开进度弹窗（不重新发起、不弹确认框）
          if (syncInBackground) {
            openSyncModalAndPoll();
            return;
          }
          // [第七轮] 配置了赛段的赛事追加窗口期警示：上游赛程「已发布未结算」或「撤回
          // 结算」期间，平台对相关成员返回无资格，此时同步会按平台当前数据移除成员
          // （TeamSync 头注释/契约 §3.3/§7.3）——把代码注释里的风险触达给操作者。
          // [第八轮] 仅限 gitcode_team：「赛程结算/撤回结算」是 GitCode 平台概念，
          // Huawei ICT 赛事（CODE_017/018）的 stage 非空但无此语义，误显会误导
          const stageSyncWarn = String(contest.organization_mode || '').trim() === 'gitcode_team' && String(contest.competition_stage || '').trim()
            ? '。注意：本赛事已配置赛段——若上游赛程尚未正式结算（或结算被撤回），本次同步将移除尚未获得本赛程资格的成员，请确认赛程已结算'
            : '';
          if (!await showConfirm(`将逐人核对本地队伍与外部平台的一致性（退赛的会被移除）${stageSyncWarn}，确认开始同步？`)) return;
          syncTeamsBtn.disabled = true;
          try {
            // [评审 U-P3-18] 启动响应无消费需求，不声明变量
            await api(`/api/contests/${contestId}/sync-teams`, {
              method: 'POST',
              data: {}
            });
            openSyncModalAndPoll();
          } catch (error) {
            showToast(extractApiErrorMessage(error, '启动同步失败'), 'error');
          } finally {
            syncTeamsBtn.disabled = false;
          }
        });
        if (syncModalCancelBtn) {
          syncModalCancelBtn.addEventListener('click', async () => {
            if (syncCancelling) return;
            if (!await showConfirm('确认取消本次同步？已核查的变更会保留')) return;
            syncCancelling = true;
            if (syncModalCancelBtn) {
              syncModalCancelBtn.disabled = true;
              syncModalCancelBtn.textContent = '取消中…';
            }
            // 禁用后浏览器会把焦点丢到 body，且弹窗内不再有可聚焦元素：
            // 把焦点收到弹窗容器（tabindex="-1"），保证键盘焦点仍在弹窗内
            focusSyncModalContainer();
            try {
              await api(`/api/contests/${contestId}/sync-teams/cancel`, {
                method: 'POST',
                data: {}
              });
            } catch (error) {
              showToast(extractApiErrorMessage(error, '取消失败'), 'error');
              syncCancelling = false;
              if (syncModalCancelBtn) {
                syncModalCancelBtn.disabled = false;
                syncModalCancelBtn.textContent = '取消同步';
              }
            }
          });
        }
        if (syncModalCloseBtn) {
          syncModalCloseBtn.addEventListener('click', closeSyncModal);
        }
        if (syncModalBackgroundBtn) {
          syncModalBackgroundBtn.addEventListener('click', backgroundSyncModal);
        }
        // 阻断：遮罩与 Esc 不关闭（同步中只能取消或等终态）
        syncModal.addEventListener('click', (event) => {
          if (event.target === syncModal) { /* 阻断：不关闭 */ }
        });
        syncModal.addEventListener('keydown', (e) => {
          if (getComputedStyle(syncModal).display === 'none') return;
          if (e.key === 'Escape') {
            e.preventDefault();
            e.stopPropagation();
            // 终态或持续查询失败后允许 Esc 关闭；同步中阻断防误关
            if (syncTerminal || syncPersistentFailure) closeSyncModal();
          } else { syncTabTrap(e); }
        });
        // 页面加载时若任务在跑：普通情况自动恢复弹窗；用户已选"后台运行"则保持后台态
        // （进度显示在按钮上、终态 toast），避免导航回来反复弹窗抢焦点
        (async () => {
          try {
            const result = await api(`/api/contests/${contestId}/sync-teams/status`, {
              query: {}
            });
            // 请求往返期间可能已路由离开：游离节点上开弹窗会把 body 滚动锁
            // 泄漏到下一页（clearAllBodyModalLocks 已在本次渲染开头执行过）
            if (!syncModal.isConnected) return;
            if (result?.status?.status === 'running') {
              if (syncInBackground) {
                if (syncTeamsBtn && syncTeamsBtn.isConnected) syncTeamsBtn.textContent = '同步中…';
                pollSyncStatus();
              } else {
                // [评审 U-P3-18] 本会话已自动恢复过 → 默认后台态（防每次切页签弹窗
                // 抢焦点）；首次仍自动恢复弹窗（"导航回来看进度"的既有设计）
                let alreadyRestored = false;
                try { alreadyRestored = sessionStorage.getItem(syncRestoredFlagKey) === '1'; } catch { /* 存储不可用时忽略 */ }
                if (alreadyRestored) {
                  try { sessionStorage.setItem(syncBackgroundFlagKey, '1'); } catch { /* 存储不可用时忽略 */ }
                  syncInBackground = true;
                  if (syncTeamsBtn && syncTeamsBtn.isConnected) syncTeamsBtn.textContent = '同步中…';
                  pollSyncStatus();
                } else {
                  try { sessionStorage.setItem(syncRestoredFlagKey, '1'); } catch { /* 存储不可用时忽略 */ }
                  openSyncModalAndPoll();
                }
              }
            } else if (result?.status?.status && syncInBackground) {
              // 离开期间任务已结束：清除后台标记并补发终态通知
              renderSyncResult(result.status);
            } else if (!result?.status && syncInBackground) {
              // 任务记录已被清理（服务重启/无任务）但后台标记残留：清除标记，
              // 避免下次发起同步时被误判为后台态而不自动弹进度窗
              clearSyncBackgroundFlag();
            } else if (result?.status?.status && !syncInBackground) {
              // 前台路径离开后返回：任务已在离开期间结束，补发终态 toast。
              // 新鲜度门限（评审 P2）：终态记录在内存 Map 存活数天，>10 分钟的
              // 陈旧终态不再播报（避免每次进详情页都弹"同步完成"噪音）
              const stFreshMs = parseSyncFinishedAtMs(result.status);
              if (stFreshMs !== null && Date.now() - stFreshMs > 10 * 60 * 1000) {
                // 陈旧终态：不播报
              } else {
                // [评审 U-P3-10] 会话级去重：同一终态（finishedAt 相同）本会话只播报
                // 一次——此前 10 分钟新鲜窗口内每次切换页签都重播
                const toastDedupKey = `sync-terminal-toasted:${contestId}:${stFreshMs ?? 'unknown'}`;
                let alreadyToasted = false;
                try { alreadyToasted = Boolean(sessionStorage.getItem(toastDedupKey)); } catch { /* 存储不可用 */ }
                if (!alreadyToasted) {
                  const st = result.status;
                  if (st.status === 'completed') {
                    const msg = formatSyncTerminalSummary(st);
                    showToast(st.rankingRebuildFailed === true
                      ? `${msg}；排行榜重建失败，10 分钟冷却后再次同步可自动重试`
                      : msg, st.rankingRebuildFailed === true ? 'warning' : 'success');
                  } else if (st.status === 'cancelled') {
                    showToast(`同步已取消：已核查 ${st.checked}/${st.total} 人`, 'warning');
                  } else {
                    showToast(`同步失败：${st.error || '未知错误'}`, 'error');
                  }
                  try { sessionStorage.setItem(toastDedupKey, '1'); } catch { /* 存储不可用 */ }
                }
              }
            }
          } catch { /* 静默：加载时查询失败不弹窗 */ }
        })();
      }

      const descFsModal = app.querySelector('#desc-fullscreen-modal');
      const descFsTabTrap = createModalTabTrap(descFsModal);
      const descFsTextarea = app.querySelector('#desc-fullscreen-textarea');
      if (descFsModal && descFsTextarea) {
        unlockBodyForModal('desc-fullscreen');
        let descFsSource = null;
        let descFsSourceBtn = null;
        const closeDescFs = () => {
          if (!descFsSource) return;
          const source = descFsSource;
          const sourceBtn = descFsSourceBtn;
          descFsSource = null;
          descFsSourceBtn = null;
          if (source.isConnected) {
            source.value = descFsTextarea.value;
            source.dispatchEvent(new Event('input', { bubbles: true }));
            source.dispatchEvent(new Event('change', { bubbles: true }));
          }
          closeOverlayModal(descFsModal, 'desc-fullscreen');
          if (sourceBtn && sourceBtn.isConnected) sourceBtn.focus();
          else if (source.isConnected) source.focus();
        };
        app.querySelectorAll('[data-action="open-desc-fullscreen"]').forEach((button) => {
          button.addEventListener('click', () => {
            // 取按钮所在表单组内的第一个 textarea（题目描述/评分规则共用全屏编辑）
            const textarea = button.closest('.form-group')?.querySelector('textarea');
            if (!textarea) return;
            if (descFsSource) closeDescFs();
            descFsSource = textarea;
            descFsSourceBtn = button;
            descFsTextarea.value = textarea.value;
            // 弹窗标题随来源切换（评分规则入口带 data-fs-title，题目描述用默认）
            const fsTitle = app.querySelector('#desc-fullscreen-title');
            if (fsTitle) fsTitle.textContent = button.dataset.fsTitle || '题目描述 - 全屏编辑';
            // [评审 U-P3-4] textarea 的可编程名称随来源联动（弹窗标题已联动，此处
            // 此前固定"题目描述内容"——评分规则入口下读屏播报错误对象）
            descFsTextarea.setAttribute('aria-label', button.dataset.fsTitle ? '评分规则内容' : '题目描述内容');
            openOverlayModal(descFsModal, 'desc-fullscreen');
            descFsTextarea.focus();
          });
        });
        app.querySelectorAll('[data-action="close-desc-fullscreen"]').forEach((button) => {
          button.addEventListener('click', closeDescFs);
        });
        descFsModal.addEventListener('click', (event) => {
          if (event.target === descFsModal) closeDescFs();
        });
        prevContestDetailKeydownHandler = (e) => {
          if (descFsSource && descFsModal.isConnected && getComputedStyle(descFsModal).display !== 'none') {
            if (e.key === 'Escape') {
              const visibleModals = app.querySelectorAll('.modal-mask');
              let topModal = null;
              for (let i = visibleModals.length - 1; i >= 0; i--) {
                if (getComputedStyle(visibleModals[i]).display !== 'none') { topModal = visibleModals[i]; break; }
              }
              if (topModal === descFsModal) {
                e.preventDefault();
                e.stopImmediatePropagation();
                closeDescFs();
              }
            } else { descFsTabTrap(e); }
          }
        };
        app.addEventListener('keydown', prevContestDetailKeydownHandler);
        prevContestDetailSubmitHandler = (e) => {
          if (descFsSource && descFsModal.isConnected && e.target && e.target.contains(descFsSource)) closeDescFs();
        };
        app.addEventListener('submit', prevContestDetailSubmitHandler, true);
      }

      const settingsForm = app.querySelector('#group-admin-contest-settings');
      if (settingsForm) {
        bindRegistrationConfig(settingsForm, {escapeHtml, showToast});
        // 结果显示数的 min 三处口径必须一致：渲染/visible 输入/模式切换都按
        // "勾选 ? 公开数 : 0" 计算——模式关闭时显示数是惰性配置，原生校验不得
        // 用旧 min 拦截合法保存（over-block），勾选时也不得滞留 min=0 失去第一道防线
        const displayCountInput = settingsForm.querySelector('[name="performance_display_count"]');
        const visibleCountInput = settingsForm.querySelector('[name="visible_testcase_count"]');
        const contestModeCheckbox = settingsForm.querySelector('[name="contest_mode_enabled"]');
        if (displayCountInput && visibleCountInput) {
          const syncDisplayMin = () => {
            const checked = contestModeCheckbox?.checked === true;
            if (!checked) {
              displayCountInput.min = '0';
              return;
            }
            const v = Number(visibleCountInput.value || 0);
            displayCountInput.min = Number.isFinite(v) && v >= 0 ? String(v) : '0';
          };
          visibleCountInput.addEventListener('input', syncDisplayMin);
          visibleCountInput.addEventListener('change', syncDisplayMin);
          contestModeCheckbox?.addEventListener('change', syncDisplayMin);
        }
        // 详情数据不完整（缓存回退）时禁用保存，防止空值覆盖存量内容
        if (contest?.__partial === true) {
          const partialWarn = settingsForm.querySelector('[data-partial-warning]');
          if (!partialWarn) {
            const settingsSubmitBtn = settingsForm.querySelector('[type="submit"]');
            if (settingsSubmitBtn) {
              settingsSubmitBtn.disabled = true;
              const warn = document.createElement('div');
              warn.className = 'form-hint is-form-hint-tertiary';
              warn.setAttribute('data-partial-warning', '');
              warn.setAttribute('role', 'alert');
              warn.classList.add('is-form-hint-danger');
              warn.textContent = '赛事数据加载不完整（网络异常），保存已禁用；请刷新页面后重试';
              settingsForm.prepend(warn);
            }
          }
        }
        const scoringRuleGroup = settingsForm.querySelector('[data-scoring-rule-group]');
        settingsForm.querySelectorAll('input[name="ranking_mode"]').forEach((radio) => {
          radio.addEventListener('change', () => {
            if (scoringRuleGroup) {
              scoringRuleGroup.style.display = radio.value === 'score' ? 'block' : 'none';
            }
          });
        });
        const freezeDurationGroup = settingsForm.querySelector('[data-freeze-duration-group]');
        settingsForm.querySelectorAll('input[name="freeze_mode"]').forEach((radio) => {
          radio.addEventListener('change', () => {
            if (freezeDurationGroup) {
              freezeDurationGroup.style.display = radio.value === 'window' ? 'block' : 'none';
            }
          });
        });
        const deadlineRemindDayGroup = settingsForm.querySelector('[data-deadline-remind-days-group]');
        settingsForm.querySelectorAll('input[name="deadline_remind"]').forEach((radio) => {
          radio.addEventListener('change', () => {
            if (deadlineRemindDayGroup) {
              deadlineRemindDayGroup.style.display = radio.value === '1' ? 'block' : 'none';
            }
          });
        });
        const signupModeFields = settingsForm.querySelector('[data-signup-mode-fields]');
        const signupUrlFields = settingsForm.querySelector('[data-signup-url-fields]');
        const syncSignupFields = () => {
          const signupRequired = settingsForm.signup_required?.value === '1';
          if (signupModeFields) signupModeFields.style.display = signupRequired ? 'block' : 'none';
          const signupMode = settingsForm.signup_mode?.value || 'internal_info';
          if (signupUrlFields) signupUrlFields.style.display = (signupRequired && signupMode === 'external_link') ? 'block' : 'none';
        };
        settingsForm.querySelectorAll('input[name="signup_required"]').forEach((radio) => {
          radio.addEventListener('change', syncSignupFields);
        });
        settingsForm.querySelectorAll('input[name="signup_mode"]').forEach((radio) => {
          radio.addEventListener('change', syncSignupFields);
        });
        syncSignupFields();
        const scoringRulesFields = settingsForm.querySelector('[data-scoring-rules-fields]');
        const regenerateScoringRules = async () => {
          // 内容非空时确认后再覆盖（防误触丢失手动内容）
          const current = settingsForm.scoring_rules_content?.value ?? '';
          if (current.trim()) {
            if (!await showConfirm('将按当前表单选项重新生成默认规则并覆盖现有内容，确定？')) return;
          }
          settingsForm.scoring_rules_content.value = buildDefaultScoringRules({
            scoringRule: settingsForm.scoring_rule?.value || contest.scoring_rule || 'default',
            rankingMode: settingsForm.ranking_mode?.value || contest.ranking_mode || 'score'
          });
        };
        settingsForm.querySelectorAll('[data-action="regenerate-scoring-rules"]').forEach((button) => {
          button.addEventListener('click', regenerateScoringRules);
        });
        settingsForm.querySelectorAll('input[name="scoring_rules_enabled"]').forEach((radio) => {
          radio.addEventListener('change', async () => {
            if (!scoringRulesFields) return;
            const enabled = settingsForm.scoring_rules_enabled?.value === '1';
            scoringRulesFields.style.display = enabled ? 'block' : 'none';
            if (enabled) {
              // 关→开：内容为空直接生成；非空时确认后再覆盖
              await regenerateScoringRules();
            }
          });
        });
        const submitEnabledCheckbox = settingsForm.querySelector('input[name="submit_enabled"]');
        const submitFields = settingsForm.querySelectorAll('[data-submit-fields]');
        const syncSubmitFields = () => {
          const checked = submitEnabledCheckbox?.checked;
          submitFields.forEach((el) => { el.style.display = checked ? 'block' : 'none'; });
        };
        if (submitEnabledCheckbox) {
          submitEnabledCheckbox.addEventListener('change', syncSubmitFields);
          syncSubmitFields();
        }
        const settingsSubmitBtn = settingsForm.querySelector('button[type="submit"]');
        settingsForm.addEventListener('submit', async (event) => {
          event.preventDefault();
          const contestTitle = settingsForm.title.value.trim();
          const contestName = normalizeLinkTokenInput(settingsForm.name.value, contestLinkPrefix).toLowerCase();
          if (!contestTitle || !contestName) {
            showToast(`请填写${contest.ongoing ? '题单' : '赛事'}标题与链接标识`, 'error');
            if (!contestTitle) {
              settingsForm.title.focus();
            } else {
              settingsForm.name.focus();
            }
            return;
          }
          if (!isValidUrlToken(contestName)) {
            showToast(`${contest.ongoing ? '题单' : '赛事'}URL仅支持小写英文字母、数字、_、-，且不能以符号开头`, 'error', 10000);
            settingsForm.name.focus();
            return;
          }
          settingsForm.name.value = contestName;
          const startTimeRaw =
            settingsForm.start_date?.value && settingsForm.start_clock?.value
              ? `${settingsForm.start_date.value}T${settingsForm.start_clock.value}`
              : '';
          const endTimeRaw =
            settingsForm.end_date?.value && settingsForm.end_clock?.value
              ? `${settingsForm.end_date.value}T${settingsForm.end_clock.value}`
              : '';
          const hasStartDate = Boolean(settingsForm.start_date?.value);
          const hasStartClock = Boolean(settingsForm.start_clock?.value);
          const hasEndDate = Boolean(settingsForm.end_date?.value);
          const hasEndClock = Boolean(settingsForm.end_clock?.value);
          if (hasStartDate !== hasStartClock || hasEndDate !== hasEndClock) {
            showToast('请完整填写开始/结束时间（日期和时间）', 'error');
            return;
          }
          if (!contest.ongoing && (!hasStartDate || !hasEndDate)) {
            showToast('请填写赛事开始时间和结束时间', 'error');
            return;
          }
          const parsedStartTime = parseDateTimeLocal(startTimeRaw);
          const parsedEndTime = parseDateTimeLocal(endTimeRaw);
          if (!contest.ongoing && (!parsedStartTime || !parsedEndTime)) {
            showToast('时间格式无效，请重新选择', 'error');
            return;
          }
          if (parsedStartTime && parsedEndTime && new Date(parsedEndTime).getTime() <= new Date(parsedStartTime).getTime()) {
            showToast('结束时间必须晚于开始时间', 'error');
            return;
          }
          const signupEndHasDate = Boolean(settingsForm.signup_end_date?.value);
          const signupEndHasClock = Boolean(settingsForm.signup_end_clock?.value);
          if (signupEndHasDate !== signupEndHasClock) {
            showToast('请完整填写报名结束时间（日期和时间）', 'error');
            return;
          }
          const signupEndRaw = signupEndHasDate && signupEndHasClock
            ? `${settingsForm.signup_end_date.value}T${settingsForm.signup_end_clock.value}`
            : '';
          const parsedSignupEndTime = signupEndRaw ? parseDateTimeLocal(signupEndRaw) : null;
          if (signupEndRaw && !parsedSignupEndTime) {
            showToast('报名结束时间格式无效，请重新选择', 'error');
            return;
          }
          if (parsedSignupEndTime && parsedStartTime && parsedEndTime) {
            const signupEndTs = new Date(parsedSignupEndTime).getTime();
            if ((settingsForm.signup_mode?.value !== 'internal_form' && signupEndTs < new Date(parsedStartTime).getTime()) || signupEndTs > new Date(parsedEndTime).getTime()) {
              showToast('报名结束时间须在赛事开始与结束时间之间', 'error');
              return;
            }
          }
          const signupRequired = settingsForm.signup_required ? settingsForm.signup_required.value !== '0' : contest.signup_required === true;
          const signupMode = settingsForm.signup_mode?.value || contest.signup_mode || 'internal_info';
          const signupUrl = settingsForm.signup_url?.value.trim() || '';
          const zoneId = !contest.ongoing && isExternalTeam ? settingsForm.zone_id?.value.trim() || '' : '';
          if (!contest.ongoing && isExternalTeam && !zoneId) {
            showToast(organizationMode === 'gitcode_team' ? '请填写 GitCode 赛事 Zone ID' : '请填写 Huawei 赛事 Zone ID', 'error');
            settingsForm.zone_id.focus();
            return;
          }
          if (!contest.ongoing && signupRequired && signupMode === 'external_link' && !/^https?:\/\/\S+$/i.test(signupUrl)) {
            showToast('请填写有效的报名链接（http/https）', 'error');
            settingsForm.signup_url.focus();
            return;
          }
          if (!contest.ongoing && settingsForm.freeze_mode?.value === 'window') {
            const fd = Number(settingsForm.freeze_duration?.value);
            if (!Number.isFinite(fd) || !Number.isInteger(fd) || fd < FREEZE_DURATION_MIN || fd > FREEZE_DURATION_MAX) {
              showToast(`封榜时长须为${FREEZE_DURATION_MIN}-${FREEZE_DURATION_MAX}分钟的整数`, 'error');
              settingsForm.freeze_duration?.focus();
              return;
            }
          }
          if ((settingsForm.deadline_remind?.value || '0') === '1') {
            const rd = Number(settingsForm.deadline_remind_day?.value);
            if (!Number.isFinite(rd) || !Number.isInteger(rd) || rd < 1 || rd > 90) {
              showToast('提醒天数须为1-90的整数', 'error');
              settingsForm.deadline_remind_day?.focus();
              return;
            }
          }
          // 竞赛模式结果显示范围前置校验（与 freeze_duration 同款范式）。
          // 结构与后端一致拆两段：类型/安全整数无条件（后端对类型校验不分模式），
          // "≥公开数"仅勾选时校验（模式关闭时显示数是惰性配置，后端不强制）
          if (settingsForm.performance_display_count && settingsForm.performance_display_count.value !== '') {
            const display = Number(settingsForm.performance_display_count.value);
            if (!Number.isSafeInteger(display) || display < 0) {
              showToast('结果显示测试点数须为非负整数', 'error');
              settingsForm.performance_display_count.focus();
              return;
            }
            if (settingsForm.contest_mode_enabled?.checked) {
              const visible = Number(settingsForm.visible_testcase_count?.value || 0);
              if (display < visible) {
                showToast('结果显示测试点数不能小于公开测试点数量，请同步调整', 'error');
                settingsForm.performance_display_count.focus();
                return;
              }
            }
          }
          if (settingsSubmitBtn) settingsSubmitBtn.disabled = true;
          try {
            await api(`/api/contests/${contestId}`, {
              method: 'PUT',
              data: {
                name: contestName,
                title: contestTitle,
                desc: settingsForm.desc.value.trim(),
                ranking_mode: settingsForm.ranking_mode ? settingsForm.ranking_mode.value : contest.ranking_mode || 'score',
                show_total_ranking: settingsForm.show_total_ranking?.value !== '0',
                ...(!contest.ongoing && {
                  // [评审 A-P3-3] 显式兜底：单选组缺失（DOM 异常/模板回归）时
                  // `undefined !== 'off'` 恒真会意外开启封榜——回落 'off'
                  freeze_ranking: (settingsForm.freeze_mode?.value || 'off') !== 'off',
                  freeze_hide_ranking: (settingsForm.freeze_mode?.value || 'off') === 'hidden',
                  ...(settingsForm.freeze_mode?.value === 'window' && settingsForm.freeze_duration && {
                    freeze_duration: Number(settingsForm.freeze_duration.value) || 0
                  })
                }),
                // [评审 F-P2-1] 报名三键同样按控件存在性门禁：题单回退存量
                // external_link + 空 URL 会被后端 400 拒绝且 UI 无法自救
                ...(settingsForm.signup_mode && {
                  signup_required: signupRequired,
                  signup_mode: signupMode,
                  signup_url: signupRequired && signupMode === 'external_link' ? signupUrl : ''
                }),
                ...readLocalRegistrationConfig(settingsForm),
                // [评审 F-P3-2] 题单表单不渲染报名结束时间字段，ongoing 时恒发 null
                // 会静默清除 API 直设的名单冻结——与 freeze/zone_id 同款 !ongoing 门禁
                ...(!contest.ongoing && isExternalTeam && { signup_end_time: parsedSignupEndTime || null }),
                // [评审 U-P3-21] 字段缺失（题单表单无评分规则区块）时不发该键——
                // 恒发 false 会在未来题单支持评分规则时被一次保存静默关闭
                ...(settingsForm.scoring_rules_enabled && {
                  scoring_rules_enabled: settingsForm.scoring_rules_enabled.value === '1',
                  ...(settingsForm.scoring_rules_enabled.value === '1' && {
                    scoring_rules_content: settingsForm.scoring_rules_content?.value ?? ''
                  }),
                }),
                ...(!contest.ongoing && {
                  ...(isExternalTeam && { zone_id: zoneId })
                }),
                ...(!contest.ongoing && settingsForm.scoring_rule && { scoring_rule: settingsForm.scoring_rule.value }),
                // [评审 F-P1-1] 字段存在性门禁：题单表单不渲染这些控件，无条件提交
                // false/''/0 会静默清空 API 直设的开源仓提交/竞赛模式配置——与
                // scoring_rules_enabled 同款（控件不存在即不发键，保留旧值）
                ...(settingsForm.submit_enabled && {
                  submit_enabled: settingsForm.submit_enabled.checked === true,
                  submit_repo_url: settingsForm.submit_repo_url?.value.trim() || '',
                  submit_competition_name: settingsForm.submit_competition_name?.value.trim() || ''
                }),
                // 截止提醒与 freeze 同款门禁：控件不存在（题单表单）不发键，保留旧值
                ...(settingsForm.deadline_remind && {
                  is_deadline_remind: settingsForm.deadline_remind.value === '1',
                  deadline_remind_day: settingsForm.deadline_remind.value === '1' ? Number(settingsForm.deadline_remind_day?.value) || 0 : 0
                }),
                ...(settingsForm.contest_mode_enabled && {
                  contest_mode_enabled: settingsForm.contest_mode_enabled.checked === true,
                  ...(!settingsForm.visible_testcase_count?.disabled && {
                    visible_testcase_count: Number(settingsForm.visible_testcase_count?.value || 0)
                  }),
                  ...(settingsForm.performance_display_count && {
                    performance_display_count: settingsForm.performance_display_count.value === ''
                      ? null
                      : Number(settingsForm.performance_display_count.value)
                  })
                }),
                // 首页展示顺序：控件仅超管可见（不存在即不发键），空值回落 -1
                ...(settingsForm.home_display_order && {
                  home_display_order: Number(settingsForm.home_display_order.value || -1)
                }),
                // [评审 C-P1-1] 按控件存在性门禁：题单（ongoing）不渲染日期控件，
                // parsedStartTime/EndTime 恒为 null——无条件发送会被新后端（null=显式
                // 清空）静默清掉时间。控件不存在即不发键，保留旧值
                ...(settingsForm.start_date && {
                  start_time: parsedStartTime,
                  end_time: parsedEndTime
                })
              }
            });
            showToast('赛事设置已更新');
            // 同时删 _id 键与 token 键：管理端 URL 用 name token，只删 _id 键
            // 会让 token 键命中旧对象 → 表单回显保存前数据（新编辑可能被旧值覆盖）
            state.contestCache.delete(contestId);
            state.contestCache.delete(preferredToken(contest));
            rerenderApp();
          } catch (error) {
            showToast(error.message || '更新失败', 'error');
          } finally {
            if (settingsSubmitBtn) settingsSubmitBtn.disabled = false;
          }
        });

        const backBtn = settingsForm.querySelector('[data-action="back-contest-list"]');
        if (backBtn) {
          backBtn.addEventListener('click', () => {
            navTo(groupAdminBackPath);
          });
        }

        const deleteBtn = settingsForm.querySelector('[data-action="delete-contest"]');
        if (deleteBtn) {
          deleteBtn.addEventListener('click', async () => {
            if (!await showConfirm(`确认删除该${contest.ongoing ? '题单' : '赛事'}？`)) return;
            try {
              await api(`/api/contests/${contestId}`, {
                method: 'DELETE',
                query: {}
              });
              showToast('已删除');
              state.contestCache.delete(contestId);
              state.contestCache.delete(preferredToken(contest));
              navTo(groupAdminBackPath);
            } catch (error) {
              showToast(error.message || '删除失败', 'error');
            }
          });
        }
      }

      const contestAdminAddForm = app.querySelector('#contest-admin-add-form');
      if (contestAdminAddForm) {
        const adminAddSubmitBtn = contestAdminAddForm.querySelector('button[type="submit"]');
        contestAdminAddForm.addEventListener('submit', async (event) => {
          event.preventDefault();
          const targetUserId = contestAdminAddForm.userId.value.trim();
          if (!targetUserId) {
            showToast('请输入用户 ID', 'error');
            contestAdminAddForm.userId.focus();
            return;
          }
          if (adminAddSubmitBtn) adminAddSubmitBtn.disabled = true;
          try {
            await api(`/api/contests/${contestId}/admins`, {
              method: 'POST',
              data: {
                userId: targetUserId
              }
            });
            showToast('赛事管理员已添加');
            rerenderApp();
          } catch (error) {
            showToast(extractApiErrorMessage(error, '添加赛事管理员失败'), 'error');
          } finally {
            if (adminAddSubmitBtn) adminAddSubmitBtn.disabled = false;
          }
        });
      }

      app.querySelectorAll('[data-action="remove-contest-admin"]').forEach((button) => {
        button.addEventListener('click', async (event) => {
          event.preventDefault();
          const targetUserId = String(button.dataset.userId || '').trim();
          if (!targetUserId) return;
          if (!await showConfirm('确认移除该赛事管理员？')) return;
          try {
            await api(`/api/contests/${contestId}/admins/${targetUserId}`, {
              method: 'DELETE',
              query: {}
            });
            showToast('赛事管理员已移除');
            rerenderApp();
          } catch (error) {
            showToast(extractApiErrorMessage(error, '移除赛事管理员失败'), 'error');
          }
        });
      });

      const problemSearch = app.querySelector('#group-admin-problem-search');
      if (problemSearch) {
        problemSearch.addEventListener('submit', (event) => {
          event.preventDefault();
          navTo(
            (inOpenAdminMode || inContestAdminMode) ? groupAdminContestBase : `${groupAdminContestBase}/problems`,
            compact({
              tab: 'problems',
              q: problemSearch.q.value.trim()
            })
          );
        });
      }

      const logSearch = app.querySelector('#group-admin-log-search');
      if (logSearch) {
        logSearch.addEventListener('submit', (event) => {
          event.preventDefault();
          navTo(groupAdminContestBase, {
            tab: 'logs',
            q: logSearch.q.value.trim()
          });
        });
      }

      const submissionBanSearch = app.querySelector('#group-admin-submission-ban-search');
      if (submissionBanSearch) {
        submissionBanSearch.addEventListener('submit', (event) => {
          event.preventDefault();
          navTo(groupAdminContestBase, {
            tab: 'submission-bans',
            q: submissionBanSearch.q.value.trim()
          });
        });
      }

      app.querySelectorAll('[data-action="remove-contest-problem"]').forEach((button) => {
        button.addEventListener('click', async (event) => {
          event.preventDefault();
          if (!await showConfirm('确认删除该题目？删除后将无法恢复。')) return;
          try {
            await api(`/api/problems/${button.dataset.problemId}`, {
              method: 'DELETE',
              query: {}
            });
            showToast('题目已删除');
            rerenderApp();
          } catch (error) {
            showToast(error.message || '删除失败', 'error');
          }
        });
      });

      app.querySelectorAll('[data-action="remove-theory-exam"]').forEach((button) => {
        button.addEventListener('click', async (event) => {
          event.preventDefault();
          if (!await showConfirm('确认删除该理论试卷？删除后无法恢复。')) return;
          try {
            await api(`/api/contests/${contestId}/theory-exams/${button.dataset.problemId}`, { method: 'DELETE' });
            showToast('试卷已删除');
            rerenderApp();
          } catch (error) {
            showToast(error.message || '删除失败', 'error');
          }
        });
      });

      const theoryExamModal = app.querySelector('#theory-exam-modal');
      let theoryExamModalCtl = null;
      if (theoryExamModal) {
        theoryExamModalCtl = bindTheoryExamModal({
          app, groupId: String(contest.group_id || groupId || ''), contestId,
          scope: (inOpenAdminMode || inContestAdminMode) ? 'global' : 'group',
          existingExam: null, onSuccess: () => rerenderApp(),
        });
      }

      const createTheoryExamBtn = app.querySelector('[data-action="open-theory-exam-modal"]');
      if (createTheoryExamBtn && theoryExamModalCtl) {
        createTheoryExamBtn.addEventListener('click', () => {
          const modalHtml = renderTheoryExamModalHTML(null, (inOpenAdminMode || inContestAdminMode) ? 'global' : 'group');
          const wrapper = document.createElement('div');
          wrapper.innerHTML = modalHtml;
          const newModal = wrapper.firstElementChild;
          const oldModal = app.querySelector('#theory-exam-modal');
          if (oldModal) oldModal.replaceWith(newModal);
          theoryExamModalCtl = bindTheoryExamModal({
            app, groupId: String(contest.group_id || groupId || ''), contestId,
            scope: (inOpenAdminMode || inContestAdminMode) ? 'global' : 'group',
            existingExam: null, onSuccess: () => rerenderApp(),
          });
          theoryExamModalCtl.open();
        });
      }

      app.querySelectorAll('[data-action="edit-theory-exam"]').forEach((button) => {
        button.addEventListener('click', async (event) => {
          event.preventDefault();
          const problemId = button.dataset.problemId;
          if (!problemId) return;
          try {
            const problem = await api(`/api/problems/${problemId}`);
            if (!button.isConnected) return;
            let hasSubmissions = true;
            try {
                const submissionCountResult = await api(`/api/problems/${problemId}/submission-count`);
                if (!button.isConnected) return;
              hasSubmissions = (submissionCountResult.data?.count || 0) > 0;
            } catch (e) {
              // submission-count failed, assuming has submissions to be safe
            }
            problem._hasSubmissions = hasSubmissions;
            const modalHtml = renderTheoryExamModalHTML(problem, (inOpenAdminMode || inContestAdminMode) ? 'global' : 'group');
            const wrapper = document.createElement('div');
            wrapper.innerHTML = modalHtml;
            const newModal = wrapper.firstElementChild;
            const oldModal = app.querySelector('#theory-exam-modal');
            if (oldModal) oldModal.replaceWith(newModal);
            theoryExamModalCtl = bindTheoryExamModal({
              app, groupId: String(contest.group_id || groupId || ''), contestId,
              scope: (inOpenAdminMode || inContestAdminMode) ? 'global' : 'group',
              existingExam: problem, onSuccess: () => rerenderApp(),
            });
            theoryExamModalCtl.open();
          } catch (error) {
            showToast(error.message || '加载试卷失败', 'error');
          }
        });
      });

      app.querySelectorAll('[data-action="download-problem-ranking-submissions"]').forEach((button) => {
        button.addEventListener('click', async (event) => {
          event.preventDefault();
          const problemId = String(button.dataset.problemId || '').trim();
          if (!problemId) return;
          const submissionLabel = String(button.dataset.submissionLabel || '最新提交');
          const originalText = button.textContent;
          button.textContent = '打包中…';
          button.style.pointerEvents = 'none';
          try {
            const result = await downloadApiFile(`/api/submissions/problem/${problemId}/ranking-submission-packages`, {
              query: {}
            });
            showToast(`${result.fileName || `${submissionLabel}工程包`} 已开始下载`);
          } catch (error) {
            showToast(extractApiErrorMessage(error, `下载${submissionLabel}失败`), 'error');
          } finally {
            button.textContent = originalText || `下载${submissionLabel}`;
            button.style.pointerEvents = '';
          }
        });
      });

      const drawerRoot = app.querySelector('.admin-main-drawer.drawer-shell');
      const openDrawer = () => {
        if (drawerRoot) drawerRoot.classList.add('drawer-open');
      };
      const clearProblemDrawerQuery = () =>
        compact({
          ...ctx.query,
          action: undefined,
          problemName: undefined,
          ...((inOpenAdminMode || inContestAdminMode) ? { tab: 'problems' } : { tab: undefined })
        });
      const closeDrawer = () => {
        if (action === 'add' || action === 'edit') {
          navTo(problemListPath, clearProblemDrawerQuery());
          return;
        }
        if (drawerRoot) drawerRoot.classList.remove('drawer-open');
      };

      if (tab === 'problems' && (action === 'edit' || action === 'version') && requestedEditProblemToken && !editingProblem) {
        showToast('未找到题目', 'error');
        navTo(problemListPath, clearProblemDrawerQuery());
        return;
      }

      const createProblemForm = app.querySelector('#group-admin-create-problem');
      const editProblemForm = app.querySelector('#group-admin-edit-problem');
      const createProblemVersionForm = app.querySelector('#group-admin-create-problem-version');
      setupProblemTimeToggle(createProblemForm);
      setupProblemTimeToggle(editProblemForm);
      setupProblemTimeToggle(createProblemVersionForm);

      if (
        tab === 'problems'
        && (
          (action === 'add' && createProblemForm)
          || (action === 'edit' && editProblemForm)
          || (action === 'version' && createProblemVersionForm)
        )
      ) {
        openDrawer();
        setTimeout(() => {
          if (createProblemForm && document.body.contains(createProblemForm)) {
            createProblemForm.title.focus();
            return;
          }
          if (editProblemForm && document.body.contains(editProblemForm)) {
            editProblemForm.title.focus();
            return;
          }
          if (createProblemVersionForm && document.body.contains(createProblemVersionForm)) {
            createProblemVersionForm.version_label.focus();
          }
        }, 0);
      }

      if (createProblemForm) {
        const submitBtn = app.querySelector('button[form="group-admin-create-problem"]');
        const resetBtn = app.querySelector('[data-action="reset-create-problem"]');
        const submitText = submitBtn?.textContent?.trim() || '确定';
        let isCreatingProblem = false;
        bindProblemTemplateCannSelects(createProblemForm);
        const createJudgeMachineSelector = bindJudgeMachineSelector(createProblemForm);

        const setCreatingProblem = (loading) => {
          isCreatingProblem = loading;
          if (submitBtn) {
            submitBtn.disabled = loading;
            submitBtn.classList.toggle('loading', loading);
            if (loading) {
              submitBtn.innerHTML = '<span class="btn-spinner" aria-hidden="true"></span><span>评测中…</span>';
            } else {
              submitBtn.textContent = submitText;
            }
          }
          if (resetBtn) {
            resetBtn.disabled = loading;
          }
        };

        createProblemForm.addEventListener('submit', async (event) => {
          event.preventDefault();
          if (isCreatingProblem) return;
          const title = createProblemForm.title.value.trim();
          const problemName = normalizeLinkTokenInput(createProblemForm.name.value, problemLinkPrefix).toLowerCase();
          if (!title || !problemName) {
            showToast('请填写题目标题与链接标识', 'error');
            if (!title) {
              createProblemForm.title.focus();
            } else {
              createProblemForm.name.focus();
            }
            return;
          }
          if (!isValidUrlToken(problemName)) {
            showToast('题目URL仅支持小写英文字母、数字、_、-，且不能以符号开头', 'error', 10000);
            createProblemForm.name.focus();
            return;
          }
          createProblemForm.name.value = problemName;
          const codeTemplate = normalizeProblemMetaValue(PROBLEM_TEMPLATE_OPTIONS, createProblemForm.code_template.value);
          const cannVersion = normalizeProblemMetaValue(PROBLEM_CANN_VERSION_OPTIONS, createProblemForm.cann_version.value);
          const comboError = validateProblemTemplateCann(codeTemplate, cannVersion);
          if (comboError) {
            showToast(comboError, 'error', 10000);
            return;
          }
          const isHccl = isHcclProblemTemplate(codeTemplate);
          if (isHccl) {
            if (!createProblemForm.jsonFile.files?.[0] || !createProblemForm.templateZip.files?.[0]) {
              showToast('HCCL题目请上传测试数据 JSON 与模板工程 ZIP', 'error');
              return;
            }
          } else if (!createProblemForm.pyFile.files?.[0] || !createProblemForm.jsonFile.files?.[0]) {
            showToast('请上传题目程序与测试数据文件', 'error');
            return;
          }
          const problemTimeRange = readProblemTimeRange(createProblemForm);
          if (!problemTimeRange.ok) return;
          const tags = createProblemForm.tags.value
            .split(',')
            .map((item) => item.trim())
            .filter((item) => item);

          const fd = new FormData();
          fd.append('contest_id', contestId);
          fd.append('user_id', state.user._id);
          fd.append('operatorId', state.user._id);
          fd.append('name', problemName);
          fd.append('title', title);
          fd.append('desc', createProblemForm.desc.value.trim());
          fd.append('code_template', codeTemplate);
          fd.append('cann_version', cannVersion);
          fd.append('use_baseline', createProblemForm.use_baseline?.value === '1' ? '1' : '0');
          fd.append('enable_cannlab', createProblemForm.enable_cannlab?.checked ? '1' : '0');
          if (shouldShowIterations(codeTemplate, cannVersion) && createProblemForm.iterations) {
            fd.append('iterations', String(createProblemForm.iterations.value || PROBLEM_ITERATIONS_DEFAULT));
          }
          if (problemTimeRange.startTime && problemTimeRange.endTime) {
            fd.append('start_time', problemTimeRange.startTime);
            fd.append('end_time', problemTimeRange.endTime);
          } else if (problemTimeRange.startTime === null && problemTimeRange.endTime === null) {
            fd.append('start_time', '');
            fd.append('end_time', '');
          }
          fd.append('score_mode', createProblemForm.score_mode.value.trim() || '0');
          fd.append('ranking_testcase_count', createProblemForm.ranking_testcase_count.value.trim());
          fd.append('ranking_submission_mode', createProblemForm.ranking_submission_mode.value || 'latest');
          fd.append('difficulty', createProblemForm.difficulty?.value || '1');
          fd.append('kernel_pattern', createProblemForm.kernel_pattern?.value || 'vector');
          if (createProblemForm.kernel_pattern?.value === 'fused') fd.append('mix_ratio', createProblemForm.mix_ratio?.value || '1,1');
          fd.append('tags', JSON.stringify(tags));
          if (codeTemplate === 'npu_kirin_op') {
            const socSelect = createProblemForm.querySelector('select[name="soc_version"]');
            fd.set('soc_version', socSelect?.value || 'kirin9030');
          }
          if (!(await createJudgeMachineSelector.validateAndAppend(fd))) return;

          if (!isHccl && createProblemForm.pyFile.files?.[0]) {
            fd.append('pyFile', createProblemForm.pyFile.files[0]);
          }
          if (createProblemForm.jsonFile.files?.[0]) {
            fd.append('jsonFile', createProblemForm.jsonFile.files[0]);
          }
          if (isHccl && createProblemForm.templateZip.files?.[0]) {
            fd.append('templateZip', createProblemForm.templateZip.files[0]);
          }

          setCreatingProblem(true);
          try {
            const result = await api('/api/problems', {
              method: 'POST',
              formData: fd
            });
            const syncFailureMessage = formatJudgeSyncFailureMessage(
              result,
              '题目创建成功，但部分评测机同步失败，已标记为待同步。'
            );
            if (!syncFailureMessage) showToast('题目创建成功');
            navTo(problemPath(group || groupId, contest, problemName));
            if (syncFailureMessage) {
              setTimeout(() => showBlockingErrorModal(syncFailureMessage, '评测机返回结果'), 0);
            }
          } catch (error) {
            const syncFailureMessage = formatJudgeSyncFailureMessage(
              error,
              '题目创建失败，评测机返回信息如下。'
            );
            if (syncFailureMessage) {
              showBlockingErrorModal(syncFailureMessage, '评测机返回结果');
            } else {
              showToast(extractApiErrorMessage(error, '创建失败'), 'error', { manualCloseOnly: true });
            }
          } finally {
            setCreatingProblem(false);
          }
        });

        if (resetBtn) {
          resetBtn.addEventListener('click', () => {
            if (isCreatingProblem) return;
            createProblemForm.reset();
            closeDrawer();
          });
        }
      }

      if (createProblemVersionForm) {
        const submitBtn = app.querySelector('button[form="group-admin-create-problem-version"]');
        const cancelBtn = app.querySelector('[data-action="cancel-create-problem-version"]');
        const submitText = submitBtn?.textContent?.trim() || '创建版本';
        let isCreatingVersion = false;
        bindProblemTemplateCannSelects(createProblemVersionForm);
        const versionJudgeMachineSelector = bindJudgeMachineSelector(
          createProblemVersionForm,
          String(createProblemVersionForm.dataset.problemId || '')
        );

        if (editingProblem?.code_template === 'npu_kirin_op') {
          const socSelect = createProblemVersionForm.querySelector('select[name="soc_version"]');
          if (socSelect) {
            const socValue = normalizeProblemMetaValue(PROBLEM_SOC_VERSION_OPTIONS, editingProblem.soc_version || 'kirin9030');
            socSelect.innerHTML = renderProblemMetaSelectOptions(PROBLEM_SOC_VERSION_OPTIONS, socValue);
            socSelect.value = socValue;
          }
        }

        const setCreatingVersion = (loading) => {
          isCreatingVersion = loading;
          if (submitBtn) {
            submitBtn.disabled = loading;
            submitBtn.classList.toggle('loading', loading);
            submitBtn.innerHTML = loading
              ? '<span class="btn-spinner" aria-hidden="true"></span><span>评测中…</span>'
              : submitText;
          }
          if (cancelBtn) cancelBtn.disabled = loading;
        };

        createProblemVersionForm.addEventListener('submit', async (event) => {
          event.preventDefault();
          if (isCreatingVersion) return;
          const sourceProblemId = String(createProblemVersionForm.dataset.problemId || '').trim();
          if (!sourceProblemId) {
            showToast('缺少源题目标识，无法创建版本', 'error');
            return;
          }
          const codeTemplate = normalizeProblemMetaValue(PROBLEM_TEMPLATE_OPTIONS, createProblemVersionForm.code_template.value);
          const cannVersion = normalizeProblemMetaValue(PROBLEM_CANN_VERSION_OPTIONS, createProblemVersionForm.cann_version.value);
          const comboError = validateProblemTemplateCann(codeTemplate, cannVersion);
          if (comboError) {
            showToast(comboError, 'error', 10000);
            return;
          }
          const isHccl = isHcclProblemTemplate(codeTemplate);
          if (isHccl) {
            if (!createProblemVersionForm.jsonFile.files?.[0] || !createProblemVersionForm.templateZip.files?.[0]) {
              showToast('创建HCCL新版本必须上传测试数据 JSON 与模板工程 ZIP', 'error');
              return;
            }
          } else if (!createProblemVersionForm.pyFile.files?.[0] || !createProblemVersionForm.jsonFile.files?.[0]) {
            showToast('创建新版本必须上传题目程序与测试数据文件', 'error');
            return;
          }
          const problemTimeRange = readProblemTimeRange(createProblemVersionForm);
          if (!problemTimeRange.ok) return;
          if (!contest.ongoing && (!problemTimeRange.startTime || !problemTimeRange.endTime)) {
            showToast('创建新版本必须设置开始时间和结束时间', 'error');
            return;
          }
          const tags = createProblemVersionForm.tags.value
            .split(',')
            .map((item) => item.trim())
            .filter((item) => item);

          const fd = new FormData();
          fd.append('operatorId', state.user._id);
          fd.append('version_label', createProblemVersionForm.version_label.value.trim());
          fd.append('title', createProblemVersionForm.title.value.trim());
          fd.append('desc', createProblemVersionForm.desc.value.trim());
          fd.append('code_template', codeTemplate);
          fd.append('cann_version', cannVersion);
          fd.append('use_baseline', createProblemVersionForm.use_baseline?.value === '1' ? '1' : '0');
          fd.append('enable_cannlab', createProblemVersionForm.enable_cannlab?.checked ? '1' : '0');
          if (shouldShowIterations(codeTemplate, cannVersion) && createProblemVersionForm.iterations) {
            fd.append('iterations', String(createProblemVersionForm.iterations.value || PROBLEM_ITERATIONS_DEFAULT));
          }
          if (problemTimeRange.startTime && problemTimeRange.endTime) {
            fd.append('start_time', problemTimeRange.startTime);
            fd.append('end_time', problemTimeRange.endTime);
          }
          fd.append('score_mode', createProblemVersionForm.score_mode.value.trim() || '0');
          fd.append('ranking_testcase_count', createProblemVersionForm.ranking_testcase_count.value.trim());
          fd.append('ranking_submission_mode', createProblemVersionForm.ranking_submission_mode.value || 'latest');
          fd.append('difficulty', createProblemVersionForm.difficulty?.value || '1');
          fd.append('kernel_pattern', createProblemVersionForm.kernel_pattern?.value || 'vector');
          if (createProblemVersionForm.kernel_pattern?.value === 'fused') fd.append('mix_ratio', createProblemVersionForm.mix_ratio?.value || '1,1');
          fd.append('tags', JSON.stringify(tags));
          if (codeTemplate === 'npu_kirin_op') {
            const socSelect = createProblemVersionForm.querySelector('select[name="soc_version"]');
            fd.set('soc_version', socSelect?.value || 'kirin9030');
          }
          if (!(await versionJudgeMachineSelector.validateAndAppend(fd))) return;
          if (!canSelectJudgeMachines && !isHccl && codeTemplate !== 'npu_kirin_op'
              && !window.confirm('新版本将自动绑定新协议 910B 评测机，不沿用源版本的机器绑定。确认创建？')) return;
          if (!isHccl) {
            fd.append('pyFile', createProblemVersionForm.pyFile.files[0]);
          }
          fd.append('jsonFile', createProblemVersionForm.jsonFile.files[0]);
          if (isHccl) {
            fd.append('templateZip', createProblemVersionForm.templateZip.files[0]);
          }

          setCreatingVersion(true);
          try {
            const result = await api(`/api/problems/${sourceProblemId}/versions`, {
              method: 'POST',
              formData: fd
            });
            const syncFailureMessage = formatJudgeSyncFailureMessage(
              result,
              '题目新版本创建成功，但部分评测机同步失败，已标记为待同步。'
            );
            if (!syncFailureMessage) showToast('题目新版本创建成功');
            navTo(problemListPath, clearProblemDrawerQuery());
            if (syncFailureMessage) {
              setTimeout(() => showBlockingErrorModal(syncFailureMessage, '评测机返回结果'), 0);
            }
          } catch (error) {
            const syncFailureMessage = formatJudgeSyncFailureMessage(
              error,
              '题目新版本创建失败，评测机返回信息如下。'
            );
            if (syncFailureMessage) {
              showBlockingErrorModal(syncFailureMessage, '评测机返回结果');
            } else {
              showToast(extractApiErrorMessage(error, '创建新版本失败'), 'error', 12000);
            }
          } finally {
            setCreatingVersion(false);
          }
        });

        if (cancelBtn) {
          cancelBtn.addEventListener('click', () => {
            if (isCreatingVersion) return;
            closeDrawer();
          });
        }
      }

      if (editProblemForm) {
        const submitBtn = app.querySelector('button[form="group-admin-edit-problem"]');
        const cancelBtn = app.querySelector('[data-action="cancel-edit-problem"]');
        const submitText = submitBtn?.textContent?.trim() || '保存';
        let isUpdatingProblem = false;
        const appendContainer = editProblemForm.querySelector('[data-append-testcases]');
        const appendFields = appendContainer ? mountProblemAppendFields(appendContainer, editProblemForm.dataset.problemId, { api, escapeHtml }) : null;
        bindProblemTemplateCannSelects(editProblemForm, problemCannVersionOptionsFor(editingProblem));
        const webOnlyEdit = !['hccl', 'npu_kirin_op'].includes(editingProblem?.code_template);
        const judgeFields = ['code_template', 'cann_version', 'use_baseline', 'iterations', 'kernel_pattern', 'mix_ratio', 'soc_version', 'pyFile', 'jsonFile', 'templateZip'];
        if (webOnlyEdit) {
          judgeFields.forEach(name => editProblemForm.querySelectorAll(`[name="${name}"]`).forEach(input => {
            input.disabled = true;
            input.required = false;
            if (input.type === 'file') input.closest('.form-group').style.display = 'none';
          }));
        }

        if (editingProblem?.code_template === 'npu_kirin_op') {
          const socSelect = editProblemForm.querySelector('select[name="soc_version"]');
          if (socSelect) {
            const socValue = normalizeProblemMetaValue(PROBLEM_SOC_VERSION_OPTIONS, editingProblem.soc_version || 'kirin9030');
            socSelect.innerHTML = renderProblemMetaSelectOptions(PROBLEM_SOC_VERSION_OPTIONS, socValue);
            socSelect.value = socValue;
          }
        }

        const setUpdatingProblem = (loading, withJudge = false) => {
          isUpdatingProblem = loading;
          appendFields?.setSaving(loading);
          if (submitBtn) {
            submitBtn.disabled = loading;
            submitBtn.classList.toggle('loading', loading);
            if (loading) {
              submitBtn.innerHTML = withJudge
                ? '<span class="btn-spinner" aria-hidden="true"></span><span>评测中…</span>'
                : '<span class="btn-spinner" aria-hidden="true"></span><span>保存中…</span>';
            } else {
              submitBtn.textContent = submitText;
            }
          }
          if (cancelBtn) {
            cancelBtn.disabled = loading;
          }
        };

        editProblemForm.addEventListener('submit', async (event) => {
          event.preventDefault();
          if (isUpdatingProblem) return;
          const problemId = String(editProblemForm.dataset.problemId || editingProblem?._id || '').trim();
          if (!problemId) {
            showToast('缺少题目标识，无法修改', 'error');
            return;
          }
          const title = editProblemForm.title.value.trim();
          const problemName = normalizeLinkTokenInput(editProblemForm.name.value, problemLinkPrefix).toLowerCase();
          if (!title || !problemName) {
            showToast('请填写题目标题与链接标识', 'error');
            if (!title) {
              editProblemForm.title.focus();
            } else {
              editProblemForm.name.focus();
            }
            return;
          }
          if (!isValidUrlToken(problemName)) {
            showToast('题目URL仅支持小写英文字母、数字、_、-，且不能以符号开头', 'error', 10000);
            editProblemForm.name.focus();
            return;
          }
          editProblemForm.name.value = problemName;

          const codeTemplate = webOnlyEdit ? editingProblem.code_template : normalizeProblemMetaValue(PROBLEM_TEMPLATE_OPTIONS, editProblemForm.code_template.value);
          const cannVersion = webOnlyEdit ? editingProblem.cann_version : normalizeProblemMetaValue(PROBLEM_CANN_VERSION_OPTIONS, editProblemForm.cann_version.value);
          const comboError = webOnlyEdit ? '' : validateProblemTemplateCann(codeTemplate, cannVersion);
          if (comboError) {
            showToast(comboError, 'error', 10000);
            return;
          }
          const isHccl = isHcclProblemTemplate(codeTemplate);
          const hasPyFile = Boolean(editProblemForm.pyFile.files?.[0]);
          const hasJsonFile = Boolean(editProblemForm.jsonFile.files?.[0]);
          const hasTemplateZip = Boolean(editProblemForm.templateZip.files?.[0]);
          const useBaseline = editProblemForm.use_baseline?.value === '1';
          const templateChanged = codeTemplate !== resolveProblemTemplateValue(editingProblem);
          const cannVersionChanged = cannVersion !== resolveProblemCannVersionValue(editingProblem);
          const isKirin = codeTemplate === 'npu_kirin_op';
          const socSelect = editProblemForm.querySelector('select[name="soc_version"]');
          const socVersionChanged = isKirin
            && (socSelect?.value || 'kirin9030') !== (editingProblem?.soc_version || 'kirin9030');
          if (isHccl) {
            if (hasPyFile) {
              showToast('HCCL题目不需要上传 .py 文件', 'error', 12000);
              return;
            }
            if (hasJsonFile !== hasTemplateZip) {
              showToast('修改HCCL题目时请同时上传 .json 与模板 .zip，或都不上传', 'error', 12000);
              return;
            }
            if ((templateChanged || cannVersionChanged) && !hasJsonFile) {
              showToast('切换到HCCL或修改CANN版本时，请上传测试数据 JSON 与模板工程 ZIP', 'error', 12000);
              return;
            }
          } else {
            if (hasTemplateZip) {
              showToast('模板 ZIP 仅用于 HCCL 题目', 'error', 12000);
              return;
            }
            if (hasPyFile !== hasJsonFile) {
              showToast('修改题目时请同时上传 .py 与 .json 文件，或都不上传', 'error', 12000);
              return;
            }
            if (!webOnlyEdit && (templateChanged || cannVersionChanged || socVersionChanged) && !hasPyFile) {
              showToast('修改算子工程类型、CANN版本或SOC版本时，请同时上传 .py 与 .json 文件', 'error', 12000);
              return;
            }
          }
          if (!webOnlyEdit && !isHccl && useBaseline && !resolveProblemBaselineEnabled(editingProblem) && !hasPyFile) {
            showToast('首次启用baseline时间时，请同时上传 .py 与 .json 文件', 'error', 12000);
            return;
          }
          const problemTimeRange = readProblemTimeRange(editProblemForm);
          if (!problemTimeRange.ok) return;

          const tags = editProblemForm.tags.value
            .split(',')
            .map((item) => item.trim())
            .filter((item) => item);

          const fd = new FormData();
          fd.append('operatorId', state.user._id);
          fd.append('name', problemName);
          fd.append('title', title);
          fd.append('desc', editProblemForm.desc.value.trim());
          fd.append('code_template', codeTemplate);
          fd.append('cann_version', cannVersion);
          fd.append('use_baseline', useBaseline ? '1' : '0');
          if (editProblemForm.enable_cannlab) {
            fd.append('enable_cannlab', editProblemForm.enable_cannlab.checked ? '1' : '0');
          }
          if (shouldShowIterations(codeTemplate, cannVersion) && editProblemForm.iterations) {
            fd.append('iterations', String(editProblemForm.iterations.value || PROBLEM_ITERATIONS_DEFAULT));
          }
          if (problemTimeRange.startTime && problemTimeRange.endTime) {
            fd.append('start_time', problemTimeRange.startTime);
            fd.append('end_time', problemTimeRange.endTime);
          } else if (problemTimeRange.startTime === null && problemTimeRange.endTime === null) {
            fd.append('start_time', '');
            fd.append('end_time', '');
          }
          fd.append('score_mode', editProblemForm.score_mode.value.trim() || '0');
          fd.append('ranking_testcase_count', editProblemForm.ranking_testcase_count.value.trim());
          fd.append('difficulty', editProblemForm.difficulty?.value || '1');
          fd.append('kernel_pattern', editProblemForm.kernel_pattern?.value || 'vector');
          if (editProblemForm.kernel_pattern?.value === 'fused') fd.append('mix_ratio', editProblemForm.mix_ratio?.value || '1,1');
          fd.append('tags', JSON.stringify(tags));
          if (codeTemplate === 'npu_kirin_op') {
            const socSelect = editProblemForm.querySelector('select[name="soc_version"]');
            fd.set('soc_version', socSelect?.value || 'kirin9030');
          }
          if (!isHccl && hasPyFile && hasJsonFile) {
            fd.append('pyFile', editProblemForm.pyFile.files[0]);
            fd.append('jsonFile', editProblemForm.jsonFile.files[0]);
          } else if (isHccl && hasJsonFile && hasTemplateZip) {
            fd.append('jsonFile', editProblemForm.jsonFile.files[0]);
            fd.append('templateZip', editProblemForm.templateZip.files[0]);
          }

          setUpdatingProblem(true, (hasPyFile && hasJsonFile) || (hasJsonFile && hasTemplateZip));
          if (webOnlyEdit) judgeFields.forEach(name => fd.delete(name));
          try {
            const result = await api(`/api/problems/${problemId}`, {
              method: 'PUT',
              formData: fd
            });
            if (appendFields?.hasFile()) {
              try {
                await appendFields.submit();
                showToast('题目信息已保存，新增测试点任务已受理');
              } catch (error) {
                showToast(`题目信息已保存，新增测试点未确认：${extractApiErrorMessage(error, '请查询任务状态')}`, 'error', 12000);
              }
              return;
            }
            const syncFailureMessage = formatJudgeSyncFailureMessage(
              result,
              '题目修改成功，但部分评测机同步失败，已标记为待同步。'
            );
            if (!syncFailureMessage) showToast('题目修改成功');
            navTo(problemListPath, clearProblemDrawerQuery());
            if (syncFailureMessage) {
              setTimeout(() => showBlockingErrorModal(syncFailureMessage, '评测机返回结果'), 0);
            }
          } catch (error) {
            const syncFailureMessage = formatJudgeSyncFailureMessage(
              error,
              '题目修改失败，评测机返回信息如下。'
            );
            if (syncFailureMessage) {
              showBlockingErrorModal(syncFailureMessage, '评测机返回结果');
            } else {
              showToast(extractApiErrorMessage(error, '修改失败'), 'error', 12000);
            }
          } finally {
            setUpdatingProblem(false);
          }
        });

        if (cancelBtn) {
          cancelBtn.addEventListener('click', () => {
            if (isUpdatingProblem) return;
            appendFields?.dispose();
            closeDrawer();
          });
        }
      }

      const focusBtn = app.querySelector('[data-action="focus-create-problem"]');
      if (focusBtn) {
        focusBtn.addEventListener('click', () => {
          if (createProblemForm) {
            openDrawer();
            createProblemForm.title.focus();
            return;
          }
          navTo(
            problemListPath,
            compact({
              ...ctx.query,
              action: 'add',
              problemName: undefined,
              ...((inOpenAdminMode || inContestAdminMode) ? { tab: 'problems' } : { tab: undefined })
            })
          );
        });
      }
    }
  };
}

  return {
    renderGroupAdminContestDetail,
    renderContestAdminContestDetail: renderGroupAdminContestDetail
  };
}
