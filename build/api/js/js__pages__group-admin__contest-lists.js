import { buildDefaultScoringRules } from '../scoring-rules-content.js';
import { renderRegistrationConfig, readLocalRegistrationConfig, bindRegistrationConfig } from '../../services/registration-form.js';
import { createModalTabTrap } from '../../services/modal.js';
import { showConfirm } from '../theory-constants.js';

export function createGroupAdminContestListPages(deps) {
  const {
    app,
    state,
    navTo,
    rerenderApp,
    preferredToken,
    contestPath,
    groupAdminPath,
    groupAdminContestPath,
    adminOpenContestsPath,
    adminOpenContestPath,
    hashPath,
    escapeHtml,
    fmtDate,
    shellAdmin,
    shellGroupAdmin,
    parseDateTimeLocal,
    contestCreatorId,
    contestCreatorLabel,
    listGroupContests,
    api,
    showToast,
    openOverlayModal,
    closeOverlayModal,
    unlockBodyForModal,
    getUsersByObjectId,
    ensureGroupAdminPage,
    resolvePublicGroupOrGuard,
    normalizeLinkTokenInput,
    isValidUrlToken,
    ICT_COMPETITION_STAGE_LABELS,
    GITCODE_COMPETITION_STAGE_LABELS,
    FREEZE_DURATION_MIN,
    FREEZE_DURATION_MAX,
    isWebsiteAdminLocal
  } = deps;

async function renderGroupAdminContests(ctx) {
  const inOpenAdminMode = String(ctx.path || '').startsWith('/admin/open-contests');
  let groupId = ctx.params.groupId;
  let group = null;
  if (inOpenAdminMode) {
    const guard = await resolvePublicGroupOrGuard('open-contests');
    if (guard.blocked) return guard.response;
    group = guard.publicGroup;
    groupId = guard.groupId;
  } else {
    const guard = await ensureGroupAdminPage(groupId, 'contests', { requireAdmin: true });
    if (guard.blocked) return guard.response;
    group = guard.group;
  }

  const keyword = String(ctx.query.q || '').trim().toLowerCase();
  const contests = await listGroupContests(groupId);
  const sourceList = contests.filter((item) => !item.ongoing);
  const filtered = sourceList.filter((contest) => {
    if (!keyword) return true;
    return [contest.title, contest.name, contest.desc].join(' ').toLowerCase().includes(keyword);
  });
  const contestCreatorMap = await getUsersByObjectId(sourceList.map((contest) => contestCreatorId(contest)));
  const listPath = inOpenAdminMode ? adminOpenContestsPath() : groupAdminPath(group, 'contests');
  const contestLinkPrefix = inOpenAdminMode ? '/public/' : `/${preferredToken(group || groupId, 'group')}/`;
  const contestManagePath = (contest) => (inOpenAdminMode ? adminOpenContestPath(contest) : groupAdminContestPath(group, contest));

  const contentHtml =
    `<section class="admin-main-drawer drawer-shell contest-create-shell">
      <div class="left">
        <div class="toolbar">
          <h3 class="section-title is-mb-0">赛事管理</h3>
        </div>
        <div class="toolbar is-mb-10">
          <button class="btn primary small" data-action="focus-create-contest">创建赛事</button>
          <form id="group-admin-contest-search" class="is-flex1-search">
            <input class="field" name="q" value="${escapeHtml(ctx.query.q || '')}" placeholder="输入关键字搜索、过滤" aria-label="搜索赛事" />
            <button class="btn small" type="submit">搜索</button>
          </form>
        </div>
        <div class="table-wrap">
          <table class="table">
            <thead><tr><th>赛事标题</th><th>赛事开始时间</th><th>赛事结束时间</th><th>题目数</th><th>参与用户数</th><th>更新时间</th><th>创建者</th><th>操作</th></tr></thead>
            <tbody>
              ${filtered
                .map(
                  (contest) => `<tr>
                  <td><a href="${hashPath(contestManagePath(contest))}">${escapeHtml(contest.title || contest.name)}</a></td>
                  <td>${fmtDate(contest.start_time)}</td>
                  <td>${fmtDate(contest.end_time)}</td>
                  <td>${contest.problemCount || contest.problems?.length || 0}</td>
                  <td>${contest.signupCount || 0}</td>
                  <td>${fmtDate(contest.update_time || contest.updatedAt || contest.create_time)}</td>
                  <td>${escapeHtml(contestCreatorLabel(contest, contestCreatorMap))}</td>
                  <td class="is-flex-gap8">
                    <a href="${hashPath(contestManagePath(contest))}">编辑</a>
                    <a href="${hashPath(contestPath(group, contest))}">查看</a>
                  </td>
                </tr>`
                )
                .join('') || '<tr><td colspan="8" class="empty">暂无赛事</td></tr>'}
            </tbody>
          </table>
        </div>
      </div>
      <aside class="right drawer-panel">
        <header class="contest-create-heading"><h3 class="section-title">创建赛事</h3></header>
        <div class="drawer-static-body">
          <form id="group-admin-create-contest">
            <section class="contest-create-section" aria-labelledby="create-basic-heading"><h4 id="create-basic-heading">基本信息</h4>
            <div class="form-group"><label class="form-label" for="create-contest-title">赛事标题 <span class="contest-create-required">*</span></label><input class="field" id="create-contest-title" name="title" placeholder="请输入赛事标题" required /></div>
            <div class="form-group"><label class="form-label" for="create-contest-name">赛事链接 <span class="contest-create-required">*</span></label><div class="link-input"><span class="link-prefix">${escapeHtml(
              contestLinkPrefix
            )}</span><input class="field" id="create-contest-name" name="name" placeholder="小写英文、数字、_ 或 -" pattern="[a-z0-9][a-z0-9_-]{0,31}" required /></div></div>
            <div class="form-group"><label class="form-label" for="create-contest-desc">赛事简介</label><textarea class="textarea" id="create-contest-desc" name="desc" rows="3" placeholder="请输入赛事简介"></textarea></div>
            <div class="form-group" role="radiogroup" aria-labelledby="cl-rg-5"><label class="form-label" id="cl-rg-5">组织形式（创建后不可更改）</label>
              <label class="is-inline-flex-center-gap6-mr14"><input type="radio" name="organization_mode" value="individual" checked />个人赛</label>
              <label><input type="radio" name="organization_mode" value="team" />本站队伍赛</label>
              <label class="is-inline-flex-center-gap6-mr14"><input type="radio" name="organization_mode" value="huawei_team" />Huawei 队伍赛</label>
              <label class="is-inline-flex-center-gap6"><input type="radio" name="organization_mode" value="gitcode_team" />GitCode 队伍赛</label>
            </div>
            <div class="form-group is-hidden" data-huawei-type-fields><label class="form-label">华为赛事类型（创建后不可更改）</label>
              <select class="select" name="huawei_contest_type">
                <option value="ict">ICT 大赛</option>
                <option value="ascend_operator">昇腾算子挑战赛</option>
              </select>
            </div>
            <div class="form-group is-hidden" data-competition-stage-fields><label class="form-label" for="create-competition-stage">赛段（创建后不可更改）</label>
              <select class="select" name="competition_stage" id="create-competition-stage">
                <option value="">请选择赛段</option>
                ${Object.entries(ICT_COMPETITION_STAGE_LABELS).map(([value, label]) => `<option value="${value}" data-ict-stage>${label}</option>`).join('')}
                ${Object.entries(GITCODE_COMPETITION_STAGE_LABELS).map(([value, label]) => `<option value="${value}" data-gitcode-stage>${label}</option>`).join('')}
              </select>
              <p class="form-hint is-form-hint-tertiary" data-stage-hint>不选 = 不限赛段（有队伍即可答题）；选择后仅该赛段有答题资格的队伍可答题</p>
            </div>
            <div class="form-group is-hidden" data-external-zone-fields><label class="form-label" data-zone-label>Huawei 赛事 Zone ID</label><input class="field" name="zone_id" placeholder="请输入赛事 Zone ID" /></div>
            </section>
            <section class="contest-create-section" aria-labelledby="create-schedule-heading"><h4 id="create-schedule-heading">赛程与报名</h4>
            <div class="contest-create-dates">
            <div class="form-group"><label class="form-label">赛事开始时间</label>
              <div class="auth-inline">
                <input class="field" type="date" name="start_date" aria-label="赛事开始日期" />
                <input class="field" type="time" name="start_clock" aria-label="开始时间" />
              </div>
            </div>
            <div class="form-group"><label class="form-label">赛事结束时间</label>
              <div class="auth-inline">
                <input class="field" type="date" name="end_date" aria-label="赛事结束日期" />
                <input class="field" type="time" name="end_clock" aria-label="结束时间" />
              </div>
            </div>
            </div>
            <div class="form-group is-hidden" data-signup-end-fields><label class="form-label">报名结束时间（可选，结束后队伍名单冻结并以本地为准）</label>
              <div class="auth-inline">
                <input class="field" type="date" name="signup_end_date" aria-label="报名结束日期" />
                <input class="field" type="time" name="signup_end_clock" aria-label="报名结束时间" />
              </div>
              <div class="form-hint is-form-hint-tertiary">须在赛事开始与结束时间之间；清空则不再冻结（提交后生效）。</div>
            </div>
            <div class="form-group" role="radiogroup" aria-labelledby="create-deadline-remind-label"><label class="form-label" id="create-deadline-remind-label">截止提醒</label>
              <label class="is-inline-flex-center-gap6-mr14"><input type="radio" name="deadline_remind" value="1" />开启</label>
              <label class="is-inline-flex-center-gap6"><input type="radio" name="deadline_remind" value="0" checked />关闭</label>
              <p class="form-hint is-form-hint-tertiary">开启后，截止前指定天数内进入赛事详情时会弹窗提醒用户</p>
            </div>
            <div class="form-group is-hidden" data-deadline-remind-days-group><label class="form-label">截止前提醒天数</label>
              <input class="field" type="number" name="deadline_remind_day" min="1" max="90" step="1" value="7" placeholder="1-90" />
            </div>
            ${isWebsiteAdminLocal() ? `<div class="form-group"><label class="form-label">首页展示顺序</label>
              <input class="field" type="number" name="home_display_order" min="-1" step="1" value="-1" placeholder="-1" />
              <div class="form-hint is-form-hint-tertiary">首页「进行中的赛事」按该值从大到小展示前 6 个；-1 为默认，排在已设置顺序的赛事之后</div>
            </div>` : ''}
            <div class="form-group" role="radiogroup" aria-labelledby="cl-rg-2"><label class="form-label" id="cl-rg-2">是否需要报名</label>
              <label class="is-inline-flex-center-gap6-mr14"><input type="radio" name="signup_required" value="1" />是</label>
              <label class="is-inline-flex-center-gap6"><input type="radio" name="signup_required" value="0" checked />否</label>
            </div>
            <div class="form-group is-hidden" data-signup-mode-fields role="radiogroup" aria-labelledby="cl-rg-6"><label class="form-label" id="cl-rg-6">报名按钮模式</label>
              <label class="is-inline-flex-center-gap6-mr14"><input type="radio" name="signup_mode" value="internal_info" checked />站内报名提示</label>
              <label><input type="radio" name="signup_mode" value="internal_form" />完整站内报名</label>
              <label class="is-inline-flex-center-gap6"><input type="radio" name="signup_mode" value="external_link" />外部报名链接</label>
            </div>
            ${renderRegistrationConfig({}, escapeHtml)}
            <div class="form-group is-hidden" data-signup-url-fields><label class="form-label">报名链接</label><input class="field" type="url" name="signup_url" placeholder="https://example.com/signup" /></div>
            </section>
            <section class="contest-create-section" aria-labelledby="create-ranking-heading"><h4 id="create-ranking-heading">排名与评分</h4>
            <div class="form-group" role="radiogroup" aria-labelledby="cl-rg-1"><label class="form-label" id="cl-rg-1">是否展示总排行榜</label>
              <label class="is-inline-flex-center-gap6-mr14"><input type="radio" name="show_total_ranking" value="1" checked />是</label>
              <label class="is-inline-flex-center-gap6"><input type="radio" name="show_total_ranking" value="0" />否</label>
            </div>
            <input type="hidden" name="ranking_mode" value="score" />
            <div class="form-group"><label class="form-label is-nowrap">计分规则</label>
              <select class="select" name="scoring_rule">
                <option value="default">各题得分直接相加</option>
                <option value="difficulty_weighted">得分×难度系数，每题第一名额外加难度×10分</option>
              </select>
            </div>
            <div class="form-group" role="radiogroup" aria-labelledby="create-freeze-mode-label"><label class="form-label" id="create-freeze-mode-label">封榜</label>
              <label class="is-inline-flex-center-gap6-mr14"><input type="radio" name="freeze_mode" value="window" />限时封榜</label>
              <label class="is-inline-flex-center-gap6-mr14"><input type="radio" name="freeze_mode" value="hidden" />关闭赛题排行榜</label>
              <label class="is-inline-flex-center-gap6"><input type="radio" name="freeze_mode" value="off" checked />不封榜</label>
              <p class="form-hint is-form-hint-tertiary">限时封榜：赛事结束前指定分钟数内冻结排行榜，结束后恢复；关闭赛题排行榜：持续隐藏排行榜直至改回其他选项，普通用户仅可查看自己的提交记录；管理员不受影响</p>
            </div>
            <div class="form-group is-hidden" data-freeze-duration-group><label class="form-label">封榜时长（分钟）</label>
              <input class="field" type="number" name="freeze_duration" min="${FREEZE_DURATION_MIN}" max="${FREEZE_DURATION_MAX}" step="1" value="30" placeholder="${FREEZE_DURATION_MIN}-${FREEZE_DURATION_MAX}" />
            </div>
            <div class="form-group" role="radiogroup" aria-labelledby="cl-rg-3"><label class="form-label" id="cl-rg-3">是否展示评分规则</label>
              <label class="is-inline-flex-center-gap6-mr14"><input type="radio" name="scoring_rules_enabled" value="1" />是</label>
              <label class="is-inline-flex-center-gap6"><input type="radio" name="scoring_rules_enabled" value="0" checked />否</label>
            </div>
            <div class="form-group is-hidden" data-scoring-rules-fields>
              <div class="is-flex-center-gap8"><label class="form-label" for="scoring-rules-input">评分规则（Markdown）</label> <button type="button" class="btn small" data-action="regenerate-scoring-rules" title="按当前表单选项重新生成默认规则">重新生成默认规则</button> <button type="button" class="btn small" data-action="open-scoring-fs" title="全屏编辑" aria-label="全屏编辑"><svg width="12" height="12" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M2 6V2h4M10 2h4v4M14 10v4h-4M6 14H2v-4"/></svg></button></div>
              <textarea class="textarea is-textarea-tall" name="scoring_rules_content" id="scoring-rules-input" rows="12" placeholder="评分规则内容，支持 Markdown"></textarea>
              <div class="form-hint is-form-hint-tertiary">以上默认规则根据当前表单选项自动生成，可直接修改。若修改了"计分规则"等选项后需要重新生成默认规则，可点击"重新生成默认规则"（手动修改的内容会被覆盖）。</div>
            </div>
            </section>
            <section class="contest-create-section" aria-labelledby="create-contest-mode-heading"><h4 id="create-contest-mode-heading">竞赛模式</h4>
            <div class="form-group">
              <label class="is-inline-flex-center-gap6"><input type="checkbox" name="contest_mode_enabled" value="1" />启用竞赛模式（隐藏部分测试点）</label>
            </div>
            <div class="form-group is-hidden" data-contest-mode-count><label class="form-label">公开测试点数量</label>
              <input class="field" type="number" name="visible_testcase_count" min="0" step="1" value="0" />
              <div class="form-hint is-form-hint-tertiary">前 N 个测试点对所有用户公开，之后的仅管理员可见；若 N 大于题目测试点数则全部公开，N=0 则全部隐藏。</div>
            </div>
            <div class="form-group is-hidden" data-contest-mode-display><label class="form-label" for="create-performance-display-count">结果显示测试点数</label>
              <input class="field" type="number" id="create-performance-display-count" name="performance_display_count" min="0" step="1" placeholder="留空跟随公开测试点数量" />
              <div class="form-hint is-form-hint-tertiary">参赛者可见前 N 个测试点的评测结果与耗时（含排行榜最优耗时），其余测试点的结果与耗时显示为「隐藏」。留空 = 跟随公开测试点数量；不能小于公开测试点数量；填大于题目测试点数的数 = 全部显示；仅竞赛模式开启时生效，创建后随时可改（含比赛进行中）。</div>
            </div>
            </section>
            <section class="contest-create-section" aria-labelledby="create-submit-heading"><h4 id="create-submit-heading">提交设置</h4>
            <div class="form-group" role="group" aria-labelledby="cl-rg-4"><label class="form-label" id="cl-rg-4">GitCode 提交配置</label>
              <label class="is-inline-flex-center-gap6"><input type="checkbox" name="submit_enabled" value="1" />启用 GitCode 提交</label>
            </div>
            <div class="form-group is-hidden" data-submit-fields><label class="form-label">仓库 URL</label>
              <input class="field" type="url" name="submit_repo_url" placeholder="https://gitcode.com/cann/cann-ops-competitions/tree/master/03_university/.../submissions" />
              <div class="form-hint is-form-hint-tertiary">包含完整路径，如 https://gitcode.com/cann/cann-ops-competitions/tree/master/03_university/.../submissions</div>
            </div>
            <div class="form-group is-hidden" data-submit-fields><label class="form-label">比赛名称</label>
              <input class="field" type="text" name="submit_competition_name" placeholder="算子挑战赛江山赛区预赛" />
            </div>
            <input type="hidden" name="ongoing" value="0" />
            </section>
          </form>
        </div>
        <div class="drawer-static-foot">
          <button class="btn" type="button" data-action="reset-create-contest">取消</button>
          <button class="btn primary" type="submit" form="group-admin-create-contest">创建赛事</button>
        </div>
      </aside>
    </section>`;
  const scoringFsModalHtml = `
    <div class="modal-mask is-hidden" id="scoring-fs-modal">
      <section class="card section is-modal-desc-fullscreen" role="dialog" aria-modal="true" aria-label="评分规则全屏编辑">
        <div class="toolbar is-mb-8">
          <div>
            <h3 class="section-title is-mb-2" id="scoring-fs-title">评分规则 - 全屏编辑</h3>
            <div class="section-sub">支持 Markdown 语法，按 Esc 或点击关闭退出</div>
          </div>
          <button class="btn small" type="button" data-action="close-scoring-fs">关闭</button>
        </div>
        <textarea class="textarea is-desc-fullscreen-textarea" id="scoring-fs-textarea" aria-label="评分规则内容" placeholder="支持 Markdown 语法"></textarea>
      </section>
    </div>`;

  const html = inOpenAdminMode
    ? shellAdmin(contentHtml + scoringFsModalHtml, 'open-contests', { publicGroup: group })
    : shellGroupAdmin(contentHtml + scoringFsModalHtml, 'contests', groupId, group.title || group.name, { group });

  return {
    html,
    bind() {
      // 评分规则全屏编辑（与编辑表单同款交互：打开复制内容，关闭回写）
      const scoringFsModal = app.querySelector('#scoring-fs-modal');
      const scoringFsTabTrap = createModalTabTrap(scoringFsModal);
      const scoringFsTextarea = app.querySelector('#scoring-fs-textarea');
      if (scoringFsModal && scoringFsTextarea) {
        unlockBodyForModal('scoring-fs');
        let scoringFsSource = null;
        const closeScoringFs = () => {
          if (!scoringFsSource) return;
          const source = scoringFsSource;
          scoringFsSource = null;
          if (source.isConnected) {
            source.value = scoringFsTextarea.value;
            source.dispatchEvent(new Event('input', { bubbles: true }));
            source.dispatchEvent(new Event('change', { bubbles: true }));
          }
          closeOverlayModal(scoringFsModal, 'scoring-fs');
          source.focus();
        };
        app.querySelectorAll('[data-action="open-scoring-fs"]').forEach((button) => {
          button.addEventListener('click', () => {
            const textarea = button.closest('.form-group')?.querySelector('textarea[name="scoring_rules_content"]');
            if (!textarea) return;
            if (scoringFsSource) closeScoringFs();
            scoringFsSource = textarea;
            scoringFsTextarea.value = textarea.value;
            openOverlayModal(scoringFsModal, 'scoring-fs');
            scoringFsTextarea.focus();
          });
        });
        app.querySelectorAll('[data-action="close-scoring-fs"]').forEach((button) => {
          button.addEventListener('click', closeScoringFs);
        });
        scoringFsModal.addEventListener('click', (event) => {
          if (event.target === scoringFsModal) closeScoringFs();
        });
        scoringFsModal.addEventListener('keydown', (e) => {
          if (getComputedStyle(scoringFsModal).display === 'none') return;
          if (e.key === 'Escape') {
            e.preventDefault();
            e.stopPropagation();
            closeScoringFs();
          } else { scoringFsTabTrap(e); }
        });
      }

      const searchForm = app.querySelector('#group-admin-contest-search');
      if (searchForm) {
        searchForm.addEventListener('submit', (event) => {
          event.preventDefault();
          navTo(listPath, {
            q: searchForm.q.value.trim()
          });
        });
      }

      const drawerRoot = app.querySelector('.admin-main-drawer.drawer-shell');
      const openDrawer = () => {
        if (drawerRoot) drawerRoot.classList.add('drawer-open');
      };
      const closeDrawer = () => {
        if (String(ctx.query.create || '') === '1') {
          navTo(listPath);
          return;
        }
        if (drawerRoot) drawerRoot.classList.remove('drawer-open');
      };

      const form = app.querySelector('#group-admin-create-contest');
      if (!form) return;
      bindRegistrationConfig(form, {escapeHtml, showToast});

      const externalZoneFields = form.querySelector('[data-external-zone-fields]');
      const zoneLabel = form.querySelector('[data-zone-label]');
      const huaweiTypeFields = form.querySelector('[data-huawei-type-fields]');
      const syncOrganizationFields = () => {
        const mode = form.organization_mode.value;
        const isExternalTeam = mode === 'huawei_team' || mode === 'gitcode_team';
        if (externalZoneFields) externalZoneFields.style.display = isExternalTeam ? 'block' : 'none';
        form.zone_id.required = isExternalTeam;
        if (!isExternalTeam) form.zone_id.value = '';
        const signupEndFields = form.querySelector('[data-signup-end-fields]');
        if (signupEndFields) {
          signupEndFields.style.display = isExternalTeam ? 'block' : 'none';
          if (!isExternalTeam) {
            form.signup_end_date.value = '';
            form.signup_end_clock.value = '';
          }
        }
        if (zoneLabel) {
          zoneLabel.textContent = mode === 'gitcode_team' ? 'GitCode 赛事 Zone ID' : 'Huawei 赛事 Zone ID';
        }
        // [第七轮] 赛段提示按模式切换：ICT 术语是"赛段"（资格赛/决赛），"赛程"是
        // GitCode 官方用语。[第九轮] 移除"需管理员绑定 GitCode 账号"前置句——平台
        // queryType=1 已支持带赛程校验（无需 gitcodeId），绑定不再是创建赛段赛事的前提
        const stageHint = form.querySelector('[data-stage-hint]');
        if (stageHint) {
          stageHint.textContent = mode === 'gitcode_team'
            ? '不选 = 不限赛程（有队伍即可答题）；选择后仅该赛程有答题资格的队伍可答题'
            : '不选 = 不限赛段（有队伍即可答题）；选择后仅该赛段有答题资格的队伍可答题';
        }
        if (huaweiTypeFields) huaweiTypeFields.style.display = mode === 'huawei_team' ? 'block' : 'none';
        const stageFields = form.querySelector('[data-competition-stage-fields]');
        if (stageFields) {
            const isIct = mode === 'huawei_team' && form.huawei_contest_type?.value === 'ict';
            const isGitCodeTeam = mode === 'gitcode_team';
            stageFields.style.display = (isIct || isGitCodeTeam) ? 'block' : 'none';
            // 按模式切换选项可用性：ICT 显示 CODE_0XX 选项，GitCode 显示赛程 1/2/3
            // disabled + display:none 双保险（Safari/WebKit 不支持 option 的 display 隐藏，disabled 兜底）
            const stageSelect = form.competition_stage;
            if (stageSelect) {
                // [第八轮] 按模式重建选项列表：Safari/WebKit 不支持 option 的 display:none，
                // 旧方案（disabled + display 切换）在 iOS 上跨模式选项仍灰显可见（连续四轮
                // 评审挑战后采纳重建——所有浏览器行为一致）。静态模板中的双模式选项仅作
                // 无 JS 时的回退，首次 syncOrganizationFields 即被替换
                const labels = isIct ? ICT_COMPETITION_STAGE_LABELS : GITCODE_COMPETITION_STAGE_LABELS;
                const current = stageSelect.value;
                stageSelect.innerHTML = '<option value="">请选择赛段</option>'
                    + Object.entries(labels).map(([value, label]) => `<option value="${value}" data-${isIct ? 'ict' : 'gitcode'}-stage>${label}</option>`).join('');
                // 当前值仍属于新模式则保留，否则重置为空（跨模式值不带入提交载荷）
                stageSelect.value = current && stageSelect.querySelector(`option[value="${current}"]`) ? current : '';
            }
        }
      };
      form.querySelectorAll('input[name="organization_mode"]').forEach((input) => {
        input.addEventListener('change', syncOrganizationFields);
      });
      form.huawei_contest_type?.addEventListener('change', syncOrganizationFields);
      syncOrganizationFields();

      const contestModeCb = form.querySelector('input[name="contest_mode_enabled"]');
      const contestModeCount = form.querySelector('[data-contest-mode-count]');
      const contestModeDisplay = form.querySelector('[data-contest-mode-display]');
      // 隐藏时同步 disabled：display:none 的输入框仍参与浏览器原生约束校验，
      // 非法残值会在不可见控件上静默拦截提交（见 members.js 同款事故注释）；
      // disabled 控件跳过校验且不进提交载荷，与"未勾选不发键"门禁语义一致
      const syncContestMode = () => {
        const show = contestModeCb?.checked === true;
        if (contestModeCount) contestModeCount.classList.toggle('is-hidden', !show);
        if (contestModeDisplay) contestModeDisplay.classList.toggle('is-hidden', !show);
        const visibleInput = form.querySelector('[name="visible_testcase_count"]');
        const displayInput = form.querySelector('[name="performance_display_count"]');
        if (visibleInput) visibleInput.disabled = !show;
        if (displayInput) displayInput.disabled = !show;
        if (show && displayInput && visibleInput) {
          const v = Number(visibleInput.value || 0);
          if (Number.isFinite(v) && v >= 0) displayInput.min = String(v);
        }
      };
      contestModeCb?.addEventListener('change', syncContestMode);
      // 公开数输入联动显示数下限（与设置表单同款）
      const visibleCountField = form.querySelector('[name="visible_testcase_count"]');
      visibleCountField?.addEventListener('input', syncContestMode);
      visibleCountField?.addEventListener('change', syncContestMode);
      syncContestMode();

      const submitEnabledCheckbox = form.querySelector('input[name="submit_enabled"]');
      const submitFields = form.querySelectorAll('[data-submit-fields]');
      const syncSubmitFields = () => {
        const checked = submitEnabledCheckbox?.checked;
        submitFields.forEach((el) => { el.style.display = checked ? 'block' : 'none'; });
      };
      if (submitEnabledCheckbox) {
        submitEnabledCheckbox.addEventListener('change', syncSubmitFields);
        syncSubmitFields();
      }

      const signupModeFields = form.querySelector('[data-signup-mode-fields]');
      const signupUrlFields = form.querySelector('[data-signup-url-fields]');
      const syncSignupFields = () => {
        const signupRequired = form.signup_required.value === '1';
        if (signupModeFields) signupModeFields.style.display = signupRequired ? 'block' : 'none';
        const signupMode = form.signup_mode?.value || 'internal_info';
        if (signupUrlFields) signupUrlFields.style.display = (signupRequired && signupMode === 'external_link') ? 'block' : 'none';
      };
      form.querySelectorAll('input[name="signup_required"]').forEach((radio) => {
        radio.addEventListener('change', syncSignupFields);
      });
      form.querySelectorAll('input[name="signup_mode"]').forEach((radio) => {
        radio.addEventListener('change', syncSignupFields);
      });
      syncSignupFields();

      const scoringRulesFields = form.querySelector('[data-scoring-rules-fields]');
      const regenerateScoringRules = async () => {
        // 内容非空时确认后再覆盖（防误触丢失手动内容）
        const current = form.scoring_rules_content?.value ?? '';
        if (current.trim()) {
          if (!await showConfirm('将按当前表单选项重新生成默认规则并覆盖现有内容，确定？')) return;
        }
        form.scoring_rules_content.value = buildDefaultScoringRules({
          scoringRule: form.scoring_rule?.value || 'default',
          rankingMode: form.ranking_mode?.value || 'score'
        });
      };
      const syncScoringRulesFields = async () => {
        if (!scoringRulesFields) return;
        const enabled = form.scoring_rules_enabled.value === '1';
        scoringRulesFields.style.display = enabled ? 'block' : 'none';
        if (enabled) {
          // 关→开：内容为空直接生成；非空时确认后再覆盖
          await regenerateScoringRules();
        }
      };
      form.querySelectorAll('[data-action="regenerate-scoring-rules"]').forEach((button) => {
        button.addEventListener('click', () => { void regenerateScoringRules(); });
      });
      form.querySelectorAll('input[name="scoring_rules_enabled"]').forEach((radio) => {
        radio.addEventListener('change', () => { void syncScoringRulesFields(); });
      });
      void syncScoringRulesFields();

      const freezeDurationGroup = form.querySelector('[data-freeze-duration-group]');
      form.querySelectorAll('input[name="freeze_mode"]').forEach((radio) => {
        radio.addEventListener('change', () => {
          if (freezeDurationGroup) {
            freezeDurationGroup.style.display = radio.value === 'window' ? 'block' : 'none';
          }
        });
      });

      const deadlineRemindDayGroup = form.querySelector('[data-deadline-remind-days-group]');
      form.querySelectorAll('input[name="deadline_remind"]').forEach((radio) => {
        radio.addEventListener('change', () => {
          if (deadlineRemindDayGroup) {
            deadlineRemindDayGroup.style.display = radio.value === '1' ? 'block' : 'none';
          }
        });
      });

      if (String(ctx.query.create || '') === '1') {
        openDrawer();
        setTimeout(() => {
          if (document.body.contains(form)) form.title.focus();
        }, 0);
      }

      // [评审 U-P2-1] 提交按钮在 <form> 外部（form 属性关联），form.querySelector
      // 恒 null——原防重复提交是死代码。改用 document 级 form 属性选择器
      const contestCreateSubmitBtn = app.querySelector('button[form="group-admin-create-contest"]');
      form.addEventListener('submit', async (event) => {
        event.preventDefault();
        const title = form.title.value.trim();
        const contestName = normalizeLinkTokenInput(form.name.value, contestLinkPrefix).toLowerCase();
        if (!title || !contestName) {
          showToast('请填写赛事标题与链接标识', 'error');
          if (!title) {
            form.title.focus();
          } else {
            form.name.focus();
          }
          return;
        }
        if (!isValidUrlToken(contestName)) {
          showToast('赛事URL仅支持小写英文字母、数字、_、-，且不能以符号开头', 'error', 10000);
          form.name.focus();
          return;
        }
        form.name.value = contestName;
        const hasStartDate = Boolean(form.start_date.value);
        const hasStartClock = Boolean(form.start_clock.value);
        const hasEndDate = Boolean(form.end_date.value);
        const hasEndClock = Boolean(form.end_clock.value);
        if (hasStartDate !== hasStartClock || hasEndDate !== hasEndClock) {
          showToast('请完整填写开始/结束时间（日期和时间）', 'error');
          return;
        }
        if (!hasStartDate || !hasEndDate) {
          showToast('请填写赛事开始时间和结束时间', 'error');
          return;
        }
        const startTimeRaw =
          form.start_date.value && form.start_clock.value ? `${form.start_date.value}T${form.start_clock.value}` : '';
        const endTimeRaw = form.end_date.value && form.end_clock.value ? `${form.end_date.value}T${form.end_clock.value}` : '';
        const parsedStartTime = parseDateTimeLocal(startTimeRaw);
        const parsedEndTime = parseDateTimeLocal(endTimeRaw);
        if (!parsedStartTime || !parsedEndTime) {
          showToast('时间格式无效，请重新选择', 'error');
          return;
        }
        if (new Date(parsedEndTime).getTime() <= new Date(parsedStartTime).getTime()) {
          showToast('结束时间必须晚于开始时间', 'error');
          return;
        }
        const signupRequired = form.signup_required.value !== '0';
        const signupMode = form.signup_mode.value || 'internal_info';
        const signupUrl = form.signup_url.value.trim();
        const organizationMode = ['individual', 'team', 'huawei_team', 'gitcode_team'].includes(form.organization_mode.value)
          ? form.organization_mode.value
          : 'individual';
        const isExternalTeamMode = organizationMode === 'huawei_team' || organizationMode === 'gitcode_team';
        // 与编辑表单一致：只填日期或只填时间时明确报错，而非静默丢弃
        const signupEndHasDate = Boolean(form.signup_end_date?.value);
        const signupEndHasClock = Boolean(form.signup_end_clock?.value);
        if (isExternalTeamMode && signupEndHasDate !== signupEndHasClock) {
          showToast('请完整填写报名结束时间（日期和时间）', 'error');
          form.signup_end_date?.focus();
          return;
        }
        const signupEndRaw = isExternalTeamMode && signupEndHasDate && signupEndHasClock
          ? `${form.signup_end_date.value}T${form.signup_end_clock.value}`
          : '';
        const parsedSignupEndTime = signupEndRaw ? parseDateTimeLocal(signupEndRaw) : null;
        if (signupEndRaw && !parsedSignupEndTime) {
          showToast('报名结束时间格式无效，请重新选择', 'error');
          return;
        }
        if (parsedSignupEndTime) {
          const signupEndTs = new Date(parsedSignupEndTime).getTime();
          if (signupEndTs < new Date(parsedStartTime).getTime() || signupEndTs > new Date(parsedEndTime).getTime()) {
            showToast('报名结束时间须在赛事开始与结束时间之间', 'error');
            return;
          }
        }
        const zoneId = form.zone_id.value.trim();
        if ((organizationMode === 'huawei_team' || organizationMode === 'gitcode_team') && !zoneId) {
          showToast(organizationMode === 'gitcode_team' ? '请填写 GitCode 赛事 Zone ID' : '请填写 Huawei 赛事 Zone ID', 'error');
          form.zone_id.focus();
          return;
        }
        if (signupRequired && signupMode === 'external_link' && !/^https?:\/\/\S+$/i.test(signupUrl)) {
          showToast('请填写有效的报名链接（http/https）', 'error');
          form.signup_url.focus();
          return;
        }
        // [评审 F-P3-6] 前置校验：限时封榜依赖结束时间（后端会 400），前端先报
        // 免一次失败往返（与编辑表单的必填校验风格一致）
        if (form.freeze_mode?.value === 'window' && !form.end_date?.value) {
          showToast('开启限时封榜需填写赛事结束时间', 'error');
          form.end_date?.focus();
          return;
        }
        if (form.freeze_mode?.value === 'window') {
          const fd = Number(form.freeze_duration?.value);
          if (!Number.isFinite(fd) || !Number.isInteger(fd) || fd < FREEZE_DURATION_MIN || fd > FREEZE_DURATION_MAX) {
            showToast(`封榜时长须为${FREEZE_DURATION_MIN}-${FREEZE_DURATION_MAX}分钟的整数`, 'error');
            form.freeze_duration?.focus();
            return;
          }
        }
        if ((form.deadline_remind?.value || '0') === '1') {
          const rd = Number(form.deadline_remind_day?.value);
          if (!Number.isFinite(rd) || !Number.isInteger(rd) || rd < 1 || rd > 90) {
            showToast('提醒天数须为1-90的整数', 'error');
            form.deadline_remind_day?.focus();
            return;
          }
        }
        // 竞赛模式结果显示范围前置校验（与 freeze_duration 同款范式）。
        // 类型/安全整数无条件；"≥公开数"仅勾选时（创建表单控件随勾选显隐，
        // 有值必然已勾选，此处保持与设置表单同构的两段结构）
        if (form.performance_display_count && form.performance_display_count.value !== '') {
          const display = Number(form.performance_display_count.value);
          if (!Number.isSafeInteger(display) || display < 0) {
            showToast('结果显示测试点数须为非负整数', 'error');
            form.performance_display_count?.focus();
            return;
          }
          if (form.contest_mode_enabled?.checked) {
            const visible = Math.max(0, Math.floor(Number(form.visible_testcase_count?.value) || 0));
            if (display < visible) {
              showToast('结果显示测试点数不能小于公开测试点数量，请同步调整', 'error');
              form.performance_display_count?.focus();
              return;
            }
          }
        }
        if (contestCreateSubmitBtn) contestCreateSubmitBtn.disabled = true;
        try {
          await api('/api/contests', {
            method: 'POST',
            data: {
              group_id: groupId,
              name: contestName,
              title,
              desc: form.desc.value.trim(),
              ranking_mode: form.ranking_mode.value || 'score',
              scoring_rule: form.scoring_rule?.value || 'default',
              show_total_ranking: form.show_total_ranking.value !== '0',
              // [评审 A-P3-3] 显式兜底：单选组缺失时回落 'off'（防意外开启封榜）
              freeze_ranking: (form.freeze_mode?.value || 'off') !== 'off',
              freeze_hide_ranking: (form.freeze_mode?.value || 'off') === 'hidden',
              ...(form.freeze_mode?.value === 'window' && form.freeze_duration && {
                freeze_duration: Number(form.freeze_duration.value) || 0
              }),
              ongoing: form.ongoing.value === '1',
              signup_required: signupRequired,
              signup_mode: signupMode,
              signup_url: signupRequired && signupMode === 'external_link' ? signupUrl : '',
              ...(isExternalTeamMode && { signup_end_time: parsedSignupEndTime || null }),
              scoring_rules_enabled: form.scoring_rules_enabled?.value === '1',
              ...(form.scoring_rules_enabled?.value === '1' && {
                scoring_rules_content: form.scoring_rules_content?.value ?? ''
              }),
              contest_mode_enabled: form.contest_mode_enabled?.checked === true,
              ...(form.contest_mode_enabled?.checked === true && {
                visible_testcase_count: Math.max(0, Math.floor(Number(form.visible_testcase_count?.value) || 0)),
                ...(form.performance_display_count?.value !== '' && form.performance_display_count?.value != null && {
                  performance_display_count: Number(form.performance_display_count.value)
                })
              }),
              organization_mode: organizationMode,
              ...readLocalRegistrationConfig(form),
              ...((organizationMode === 'huawei_team' || organizationMode === 'gitcode_team') && { zone_id: zoneId }),
              ...(organizationMode === 'huawei_team' && { huawei_contest_type: form.huawei_contest_type?.value || 'ict' }),
              ...(organizationMode === 'huawei_team' && form.huawei_contest_type?.value === 'ict' && {
                  competition_stage: form.competition_stage?.value || ''
              }),
              ...(organizationMode === 'gitcode_team' && {
                  competition_stage: form.competition_stage?.value || ''
              }),
              start_time: parsedStartTime,
              end_time: parsedEndTime,
              submit_enabled: form.submit_enabled?.checked === true,
              submit_repo_url: form.submit_repo_url?.value.trim() || '',
              submit_competition_name: form.submit_competition_name?.value.trim() || '',
              is_deadline_remind: (form.deadline_remind?.value || '0') === '1',
              ...((form.deadline_remind?.value || '0') === '1' && {
                deadline_remind_day: Number(form.deadline_remind_day?.value) || 0
              }),
              // 首页展示顺序：控件仅超管可见（不存在即不发键），空值回落 -1
              ...(form.home_display_order && {
                home_display_order: Number(form.home_display_order.value || -1)
              })
            }
          });
          showToast('赛事创建成功');
          closeDrawer();
          if (String(ctx.query.create || '') === '1') return;
          rerenderApp();
        } catch (error) {
          showToast(error.message || '创建失败', 'error', 10000);
        } finally {
          if (contestCreateSubmitBtn) contestCreateSubmitBtn.disabled = false;
        }
      });

      const resetBtn = app.querySelector('[data-action="reset-create-contest"]');
      if (resetBtn) {
        resetBtn.addEventListener('click', () => {
          form.reset();
          syncOrganizationFields();
          syncSubmitFields();
          syncSignupFields();
          // reset() 不触发 change 事件也不清理内联 display：需手动同步条件分组显隐，
          // 否则出现"单选已回默认值但分组仍展开"的矛盾状态
          void syncScoringRulesFields();
          syncContestMode();
          if (freezeDurationGroup) {
            freezeDurationGroup.style.display = form.freeze_mode?.value === 'window' ? 'block' : 'none';
          }
          closeDrawer();
        });
      }

      const focusBtn = app.querySelector('[data-action="focus-create-contest"]');
      if (focusBtn) {
        focusBtn.addEventListener('click', () => {
          openDrawer();
          form.title.focus();
        });
      }
    }
  };
}

  return {
    renderGroupAdminContests
  };
}
