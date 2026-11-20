
export function createMeSettingsPages(deps) {
  const {
    app,
    state,
    navTo,
    rerenderApp,
    escapeHtml,
    toLocalDateInput,
    saveUser,
    clearUser,
    profileAvatar,
    ensureAuthedUserPage,
    api,
    extractApiErrorMessage,
    showToast,
    meProfileShell,
    bindMeProfileShell,
    startGitCodeOAuthFlow,
    startHuaweiOAuthFlow,
    getMeOverview,
    invalidateMeOverview
  } = deps;

  function mountCaptcha(box) {
    if (!box) return null;
    let currentId = '';
    const draw = async () => {
      try {
        const result = await api('/api/users/captcha');
        currentId = String(result?.captchaId || '');
        box.innerHTML = String(result?.image || '');
      } catch {
        box.innerHTML = '<span style="color:#e74c3c;font-size:12px;">加载失败</span>';
        currentId = '';
      }
    };
    box.title = '点击刷新验证码';
    box.style.cursor = 'pointer';
    box.addEventListener('click', draw);
    draw();
    return { refresh: draw, getId: () => currentId };
  }

async function renderMeSettings(ctx = {}) {
  const auth = ensureAuthedUserPage();
  if (auth) return auth;

  const [profile, bindings] = await Promise.all([
    api(`/api/users/me/${state.user.ID}`).catch(() => state.user),
    api(`/api/users/me/${state.user.ID}/bindings`).catch(() => ({}))
  ]);

  const gender = String(profile.gender || '').toLowerCase();
  const genderValue = gender === 'male' ? '男' : gender === 'female' ? '女' : profile.gender || '';
  const profileBirthday = toLocalDateInput(profile.birthday);
  // 签名选填：空就是空，不做预填；名片对空签名有占位文案。
  const profileIntroduction = String(profile.introduction ?? '').trim();
  const bindResult = String(ctx?.query?.bindResult || '')
    .trim()
    .toLowerCase();
  const bindProvider = String(ctx?.query?.provider || '')
    .trim()
    .toLowerCase();
  const bindReason = String(ctx?.query?.reason || '')
    .trim()
    .toLowerCase();
  const bindUntil = String(ctx?.query?.until || '').trim();
  const emailBound =
    typeof bindings?.emailBound === 'boolean' ? bindings.emailBound : Boolean(profile?.email);
  const gitcodeBound =
    typeof bindings?.gitcodeBound === 'boolean' ? bindings.gitcodeBound : Boolean(profile?.gitcodeBound);
  const huaweiBound =
    typeof bindings?.huaweiBound === 'boolean' ? bindings.huaweiBound : Boolean(profile?.huaweiBound);
  const emailDisplay = bindings?.maskedEmail || profile?.email || '未绑定';
  const gitcodeDisplay = gitcodeBound
    ? bindings?.gitcodeUsername || bindings?.gitcode_username || '已绑定 GitCode 账号'
    : '未绑定 GitCode 账号';
  const huaweiDisplay = huaweiBound
    ? bindings?.huaweiUsername || bindings?.huawei_username || '已绑定华为帐号'
    : '未绑定华为帐号';
  const hasPassword = typeof bindings?.hasPassword === 'boolean' ? bindings.hasPassword : true;

  const overviewResult = await getMeOverview();
  const overview = overviewResult.ok ? overviewResult.data : null;

  const html = meProfileShell(
    `<section class="pf-card section me-settings-card">
      <h3 class="pf-sr-only">账号设置</h3>
      <form id="me-profile-form" class="me-settings-form">
        <div class="me-settings-row avatar">
          <span class="me-label">头像</span>
          <div class="avatar-box">
            <img src="${escapeHtml(profileAvatar(profile))}" alt="" />
            <button type="button" class="btn ghost small" aria-describedby="me-avatar-hint" title="当前版本暂不支持上传头像" data-role="me-avatar-btn">更换</button>
            <span id="me-avatar-hint" class="pf-sr-only">当前版本暂不支持上传头像</span>
          </div>
        </div>

        <div class="me-settings-row">
          <label for="me-nickname"><span class="required">*</span>用户名</label>
          <input class="field" name="nickname" id="me-nickname" value="${escapeHtml(profile.nickname || '')}" required aria-required="true" />
        </div>
        <div class="me-settings-row sign">
          <label for="me-introduction">个人签名<em class="me-optional">可选</em></label>
          <div class="me-sign-body">
            <textarea class="field" id="me-introduction" name="introduction" rows="3" maxlength="500" aria-describedby="me-sign-count" placeholder="例如：热爱算子优化，专注 Ascend C 高性能实现">${escapeHtml(
              profileIntroduction
            )}</textarea>
            <span class="me-sign-count" id="me-sign-count"><span data-role="me-sign-count">${profileIntroduction.length}</span>/500</span>
          </div>
        </div>
        <div class="me-settings-row bind">
          <span class="me-label">邮箱</span>
          <div class="me-bind-body">
            <div class="me-bind-head">
              <div class="value">${escapeHtml(emailDisplay)}</div>
              <span class="me-bind-status ${emailBound ? 'bound' : 'unbound'}">${emailBound ? '已绑定' : '未绑定'}</span>
            </div>
            ${
              emailBound
                ? `<div class="me-bind-actions">
              <button class="btn ghost" type="button" data-action="unbind-email">解绑邮箱</button>
            </div>`
                : `<div class="me-bind-form" data-bind-form="email">
              <input class="field" name="email" aria-label="邮箱地址" placeholder="请输入邮箱地址" value="${escapeHtml(profile.email || '')}" />
              <div class="me-bind-captcha-row"><input class="field" name="captcha" aria-label="图形验证码" placeholder="图形验证码" /><div class="me-bind-captcha-box"></div></div>
              <button class="btn small" type="button" data-action="bind-email-send">发送验证码</button>
              <input class="field code" name="code" aria-label="邮箱验证码" placeholder="请输入验证码" />
              ${
                !hasPassword
                  ? `<div class="pw-toggle-wrap"><input class="field" type="password" name="newPassword" aria-label="新密码" placeholder="请设置新密码（至少8位，含字母和数字）" style="padding-right:40px;" /><button type="button" class="pw-toggle-btn" aria-label="显示密码" aria-pressed="false"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19m-6.72-1.07a3 3 0 1 1-4.24-4.24"/><line x1="1" y1="1" x2="23" y2="23"/></svg></button></div>`
                  : ''
              }
              <button class="btn primary small" type="button" data-action="bind-email-confirm">确认绑定</button>
            </div>`
            }
          </div>
        </div>
        <div class="me-settings-row bind">
          <span class="me-label">GitCode</span>
          <div class="me-bind-body">
            <div class="me-bind-head">
              <div class="value">${escapeHtml(gitcodeDisplay)}</div>
              <span class="me-bind-status ${gitcodeBound ? 'bound' : 'unbound'}">${gitcodeBound ? '已绑定' : '未绑定'}</span>
            </div>
            ${
              gitcodeBound
                ? `<div class="me-bind-actions">
              <button class="btn ghost" type="button" data-action="unbind-gitcode">解绑 GitCode</button>
            </div>`
                : `<div class="me-bind-actions">
              <button class="btn ghost" type="button" data-action="bind-gitcode">绑定 GitCode</button>
            </div>`
            }
          </div>
        </div>
        <div class="me-settings-row bind">
          <span class="me-label">华为帐号</span>
          <div class="me-bind-body">
            <div class="me-bind-head">
              <div class="value">${escapeHtml(huaweiDisplay)}</div>
              <span class="me-bind-status ${huaweiBound ? 'bound' : 'unbound'}">${huaweiBound ? '已绑定' : '未绑定'}</span>
            </div>
            ${
              huaweiBound
                ? `<div class="me-bind-actions">
              <button class="btn ghost" type="button" data-action="unbind-huawei">解绑华为帐号</button>
            </div>`
                : `<div class="me-bind-actions">
              <button class="btn ghost" type="button" data-action="bind-huawei">绑定华为帐号</button>
            </div>`
            }
          </div>
        </div>

        <div class="me-settings-row gender" role="radiogroup" aria-labelledby="me-gender-label">
          <span class="me-label" id="me-gender-label">性别</span>
          <div class="gender-options">
            <label><input type="radio" name="gender" value="男" ${genderValue === '男' ? 'checked' : ''} /> 男</label>
            <label><input type="radio" name="gender" value="女" ${genderValue === '女' ? 'checked' : ''} /> 女</label>
          </div>
        </div>
        <div class="me-settings-row">
          <label for="me-birthday-input">生日</label>
          <input class="field" type="date" name="birthday" id="me-birthday-input" value="${escapeHtml(profileBirthday)}" />
        </div>
        <div class="me-settings-actions">
          <button class="btn primary" type="submit">保存</button>
          <span class="divider" aria-hidden="true">|</span>
          <button class="btn" type="button" data-action="reset-password">${hasPassword ? '密码重置' : '设置密码'}</button>
        </div>
      </form>
      <div class="me-settings-danger">
        <h4>危险操作</h4>
        <p>注销后账号将无法继续登录，历史提交和排行榜记录会保留为已注销用户。</p>
        <button class="btn danger" type="button" data-action="delete-account">注销账号</button>
      </div>
    </section>`,
    'settings',
    { overview }
  );

  return {
    html,
    bind() {
      bindMeProfileShell();

      // 评审 D-05/U16：头像「更换」为普通可聚焦按钮，点击给出「暂不支持」提示（不置灰，避免误以为可用）
      const avatarBtn = app.querySelector('[data-role="me-avatar-btn"]');
      if (avatarBtn) {
        avatarBtn.addEventListener('click', (event) => {
          event.preventDefault();
          showToast('当前版本暂不支持上传头像');
        });
      }

      // 北京时间（UTC+8）格式化——与后端冷却文案同口径，避免非 UTC+8 用户
      // 在不同入口看到同一截止点的不同钟点
      const formatBindUntil = (iso) => {
        const d = new Date(iso);
        if (!iso || Number.isNaN(d.getTime())) return '';
        const beijing = new Date(d.getTime() + 8 * 60 * 60 * 1000);
        return `${beijing.toISOString().slice(0, 10)} ${beijing.toISOString().slice(11, 16)}`;
      };
      const getBindFailureMessage = (reason) => {
        if (reason === 'gitcode_already_bound') return '该 GitCode 已绑定其他账号';
        if (reason === 'huawei_already_bound') return '该华为帐号已绑定其他账号';
        if (reason === 'gitcode_username_missing') return '无法从 GitCode 获取用户名，绑定失败，请稍后重试';
        if (reason === 'identity_cooldown') {
          const providerLabel = bindProvider === 'gitcode' ? '该 GitCode 账号' : bindProvider === 'huawei' ? '该华为帐号' : '该账号';
          const untilText = formatBindUntil(bindUntil);
          return untilText
            ? `${providerLabel}近期从其他账号释放，处于冷却期，暂时无法绑定，请于北京时间 ${untilText} 后再试`
            : `${providerLabel}近期从其他账号释放，处于冷却期，暂时无法绑定`;
        }
        if (reason === 'missing_user' || reason === 'user_not_found') return '绑定失败，请重新登录后重试';
        return '第三方账号绑定失败，请稍后重试';
      };

      if (bindResult) {
        if (bindResult === 'success') {
          const providerName = bindProvider === 'gitcode' ? 'GitCode' : bindProvider === 'huawei' ? '华为帐号' : '第三方账号';
          showToast(`${providerName} 绑定成功`);
        } else {
          showToast(getBindFailureMessage(bindReason), 'error');
        }
        navTo('/me/settings');
        return;
      }

      // 头像上传未上线：按钮可点击，点击提示「暂不支持」（见下方 toast 绑定）

      const profileForm = app.querySelector('#me-profile-form');
      if (profileForm) {
        // 签名：界面与服务端统一上限 500 字（原界面 200/服务端 500 不一致，评审 U32）
        const signField = profileForm.querySelector('textarea[name="introduction"]');
        const signCount = profileForm.querySelector('[data-role="me-sign-count"]');
        const syncSignCount = () => {
          if (!signField) return;
          if (signCount) signCount.textContent = String(signField.value.length);
        };
        if (signField) signField.addEventListener('input', syncSignCount);

        profileForm.addEventListener('submit', async (event) => {
          event.preventDefault();
          // 评审 D4：保存期间禁用 + loading 文案，防止连点重复提交
          const saveBtn = profileForm.querySelector('[type="submit"]');
          await withLoading(saveBtn, '保存中…', async () => {
            await api(`/api/users/me/${state.user.ID}`, {
              method: 'PUT',
              data: {
                nickname: profileForm.nickname.value.trim(),
                gender: profileForm.gender.value || '',
                birthday: profileForm.birthday.value || undefined,
                introduction: profileForm.introduction.value.trim(),
              }
            });
            saveUser({
              ...state.user,
              nickname: profileForm.nickname.value.trim(),
              // 性别变更同步到登录态：否则页头头像仍按旧性别生成，与名片（走 overview）不一致
              gender: profileForm.gender.value || '',
              introduction: profileForm.introduction.value.trim(),
            });
            showToast('资料已更新');
            // 评审 U26：资料变更后清掉共享 overview 缓存，名片立即反映新昵称/签名
            invalidateMeOverview();
            rerenderApp();
          }).catch((error) => {
            showToast(error.message || '更新失败', 'error');
          });
        });

        const passwordBtn = profileForm.querySelector('[data-action="reset-password"]');
        if (passwordBtn) {
          passwordBtn.addEventListener('click', () => {
            if (document.querySelector('[data-pw-modal]')) return;
            const isSet = !hasPassword;
            const modal = document.createElement('div');
            modal.className = 'modal-mask';
            modal.setAttribute('data-pw-modal', '');
            const eyeOpen = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/><circle cx="12" cy="12" r="3"/></svg>';
            const eyeClose = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19m-6.72-1.07a3 3 0 1 1-4.24-4.24"/><line x1="1" y1="1" x2="23" y2="23"/></svg>';
            const pwFieldHtml = (name, placeholder, autocomplete) => `<div class="pw-toggle-wrap"><input class="field" type="password" name="${name}" placeholder="${placeholder}" style="padding-right:40px;" autocomplete="${autocomplete}" /><button type="button" class="pw-toggle-btn" data-pw-toggle="${name}" aria-label="显示密码" aria-pressed="false">${eyeClose}</button></div>`;
            modal.innerHTML = `
              <div class="auth-box" style="width:400px;max-width:calc(100vw - 32px);box-sizing:border-box;" role="dialog" aria-modal="true" aria-label="${isSet ? '设置密码' : '密码重置'}">
                <h3 style="margin:0 0 16px;text-align:center;">${isSet ? '设置密码' : '密码重置'}</h3>
                ${hasPassword ? `
                <div class="form-group">
                  <label class="form-label">旧密码</label>
                  ${pwFieldHtml('oldPassword', '请输入旧密码', 'current-password')}
                </div>` : ''}
                <div class="form-group">
                  <label class="form-label">新密码</label>
                  ${pwFieldHtml('newPassword', '至少8位，含字母和数字', 'new-password')}
                  <div class="pw-strength-hint" style="font-size:12px;margin-top:4px;color:#999;">密码至少8位，需包含字母和数字</div>
                </div>
                <div class="form-group">
                  <label class="form-label">确认新密码</label>
                  ${pwFieldHtml('confirmPassword', '请再次输入新密码', 'new-password')}
                </div>
                <div style="display:flex;gap:8px;justify-content:flex-end;margin-top:18px;">
                  <button class="btn" type="button" data-action="pw-cancel">取消</button>
                  <button class="btn primary" type="button" data-action="pw-submit">${isSet ? '设置' : '确认'}</button>
                </div>
              </div>`;
            modal.style.opacity = '0';
            modal.style.transition = 'opacity 0.2s ease';
            const pwBox = modal.querySelector('.auth-box');
            if (pwBox) {
              pwBox.style.transform = 'scale(0.95)';
              pwBox.style.transition = 'transform 0.2s ease';
            }
            document.body.appendChild(modal);
            requestAnimationFrame(() => {
              requestAnimationFrame(() => {
                modal.style.opacity = '1';
                if (pwBox) pwBox.style.transform = '';
              });
            });

            const scrollbarWidth = window.innerWidth - document.documentElement.clientWidth;
            const prevOverflow = document.body.style.overflow;
            const prevPaddingRight = document.body.style.paddingRight;
            document.body.style.overflow = 'hidden';
            if (scrollbarWidth > 0) document.body.style.paddingRight = scrollbarWidth + 'px';
            const prevFocus = document.activeElement;

            const cancelBtn = modal.querySelector('[data-action="pw-cancel"]');
            const newPasswordInput = modal.querySelector('input[name="newPassword"]');
            const confirmPasswordInput = modal.querySelector('input[name="confirmPassword"]');
            const oldPasswordInput = modal.querySelector('input[name="oldPassword"]');
            const submitBtn = modal.querySelector('[data-action="pw-submit"]');
            const hintEl = modal.querySelector('.pw-strength-hint');

            modal.querySelectorAll('.pw-toggle-btn').forEach((btn) => {
              btn.addEventListener('click', () => {
                const input = btn.closest('.pw-toggle-wrap').querySelector('input');
                if (input.type === 'password') { input.type = 'text'; btn.innerHTML = eyeOpen; btn.setAttribute('aria-pressed', 'true'); btn.setAttribute('aria-label', '隐藏密码'); }
                else { input.type = 'password'; btn.innerHTML = eyeClose; btn.setAttribute('aria-pressed', 'false'); btn.setAttribute('aria-label', '显示密码'); }
              });
            });

            let escHandler = null;
            let tabHandler = null;
            let isClosing = false;
            const closeModal = () => {
              if (isClosing) return;
              isClosing = true;
              if (escHandler) document.removeEventListener('keydown', escHandler);
              if (tabHandler) modal.removeEventListener('keydown', tabHandler);
              document.body.style.overflow = prevOverflow;
              document.body.style.paddingRight = prevPaddingRight;
              modal.style.opacity = '0';
              modal.style.pointerEvents = 'none';
              if (pwBox) pwBox.style.transform = 'scale(0.95)';
              setTimeout(() => {
                modal.remove();
                if (prevFocus && prevFocus.focus) prevFocus.focus();
              }, 200);
            };
        cancelBtn.addEventListener('click', closeModal);
        modal.addEventListener('modal:cleanup', closeModal);

            escHandler = (e) => {
              if (e.key === 'Escape') {
                closeModal();
              }
            };
            document.addEventListener('keydown', escHandler);

            tabHandler = (e) => {
              if (e.key !== 'Tab') return;
              const focusable = modal.querySelectorAll('input, button:not([disabled]):not([tabindex="-1"])');
              if (focusable.length === 0) return;
              const first = focusable[0];
              const last = focusable[focusable.length - 1];
              if (e.shiftKey && document.activeElement === first) {
                e.preventDefault();
                last.focus();
              } else if (!e.shiftKey && document.activeElement === last) {
                e.preventDefault();
                first.focus();
              }
            };
            modal.addEventListener('keydown', tabHandler);

            (oldPasswordInput || newPasswordInput).focus();

            const checkStrength = (pw) => {
              if (!pw) return { ok: false, msg: '请输入新密码' };
              if (pw.length < 8) return { ok: false, msg: '密码至少8位' };
              if (pw.length > 128) return { ok: false, msg: '密码不能超过128位' };
              if (!/[a-zA-Z]/.test(pw) || !/\d/.test(pw)) return { ok: false, msg: '需包含字母和数字' };
              return { ok: true, msg: '密码强度合格' };
            };

            newPasswordInput.addEventListener('input', () => {
              const s = checkStrength(newPasswordInput.value);
              hintEl.textContent = s.msg;
              hintEl.style.color = s.ok ? '#52c41a' : '#e74c3c';
            });

            submitBtn.addEventListener('click', async () => {
              const newPassword = newPasswordInput.value;
              const confirmPassword = confirmPasswordInput.value;
              const s = checkStrength(newPassword);
              if (!s.ok) {
                showToast(s.msg, 'error');
                newPasswordInput.focus();
                return;
              }
              if (newPassword !== confirmPassword) {
                showToast('两次输入的密码不一致', 'error');
                confirmPasswordInput.focus();
                return;
              }
              cancelBtn.disabled = true;
              try {
                await withLoading(submitBtn, '提交中…', () =>
                  api(`/api/users/me/${state.user.ID}/password`, {
                    method: 'PUT',
                    data: {
                      ...(hasPassword && { oldPassword: oldPasswordInput.value }),
                      newPassword
                    }
                  })
                );
                closeModal();
                try { await api('/api/users/logout', { method: 'POST' }); } catch {}
                clearUser();
                showToast('密码修改成功，请重新登录');
                setTimeout(() => navTo('/auth/login'), 1500);
              } catch (error) {
                showToast(error.message || '修改失败', 'error');
                cancelBtn.disabled = false;
              }
            });
          });
        }
      }

      const isValidEmail = (value) => /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(value);
      const withLoading = async (button, loadingText, action) => {
        if (!button) return;
        const restoreLabel = button.dataset.originLabel || button.textContent || '';
        button.dataset.originLabel = restoreLabel;
        button.disabled = true;
        button.classList.add('loading');
        button.innerHTML = `<span class="btn-spinner" aria-hidden="true"></span><span>${loadingText}</span>`;
        try {
          return await action();
        } finally {
          button.disabled = false;
          button.classList.remove('loading');
          button.textContent = button.dataset.originLabel || restoreLabel;
        }
      };
      const refreshCurrentUser = async () => {
        try {
          const latest = await api(`/api/users/me/${state.user.ID}`);
          if (latest && latest._id && latest.ID) {
            saveUser({
              ...state.user,
              ...latest
            });
          }
        } catch {
          // ignore refresh failures
        }
      };
      const openDangerConfirmModal = ({ title, message, confirmText, requirePassword, requireTextConfirm, loadingText, onConfirm }) => {
        if (document.querySelector('[data-pw-modal]')) return;
        const modal = document.createElement('div');
        modal.className = 'modal-mask';
        modal.setAttribute('data-pw-modal', '');
        const eyeOpen = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/><circle cx="12" cy="12" r="3"/></svg>';
        const eyeClose = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19m-6.72-1.07a3 3 0 1 1-4.24-4.24"/><line x1="1" y1="1" x2="23" y2="23"/></svg>';
        const pwFieldHtml = (name, placeholder, autocomplete) => `<div class="pw-toggle-wrap"><input class="field" type="password" name="${name}" placeholder="${placeholder}" style="padding-right:40px;" autocomplete="${autocomplete}" /><button type="button" class="pw-toggle-btn" data-pw-toggle="${name}" aria-label="显示密码" aria-pressed="false">${eyeClose}</button></div>`;
        let bodyHtml = '';
        if (message) {
          bodyHtml += `<p style="margin:0 0 12px;color:#666;font-size:14px;">${message}</p>`;
        }
        if (requireTextConfirm) {
          bodyHtml += `<div class="form-group"><label class="form-label">请输入"${requireTextConfirm}"确认</label><input class="field" name="textConfirm" placeholder="${requireTextConfirm}" autocomplete="off" /></div>`;
        }
        if (requirePassword) {
          bodyHtml += `<div class="form-group"><label class="form-label">当前密码</label>${pwFieldHtml('dangerPassword', '请输入当前密码', 'off')}</div>`;
        }
        modal.innerHTML = `
          <div class="auth-box" style="width:400px;max-width:calc(100vw - 32px);box-sizing:border-box;" role="dialog" aria-modal="true" aria-label="${title}">
            <h3 style="margin:0 0 16px;text-align:center;">${title}</h3>
            ${bodyHtml}
            <div style="display:flex;gap:8px;justify-content:flex-end;margin-top:18px;">
              <button class="btn" type="button" data-action="pw-cancel">取消</button>
              <button class="btn danger" type="button" data-action="pw-submit">${confirmText || '确认'}</button>
            </div>
          </div>`;
        const scrollbarWidth = window.innerWidth - document.documentElement.clientWidth;
        const prevOverflow = document.body.style.overflow;
        const prevPaddingRight = document.body.style.paddingRight;
        document.body.style.overflow = 'hidden';
        if (scrollbarWidth > 0) document.body.style.paddingRight = scrollbarWidth + 'px';
        const prevFocus = document.activeElement;
        modal.style.opacity = '0';
        modal.style.transition = 'opacity 0.2s ease';
        const dangerBox = modal.querySelector('.auth-box');
        if (dangerBox) {
          dangerBox.style.transform = 'scale(0.95)';
          dangerBox.style.transition = 'transform 0.2s ease';
        }
        document.body.appendChild(modal);
        requestAnimationFrame(() => {
          requestAnimationFrame(() => {
            modal.style.opacity = '1';
            if (dangerBox) dangerBox.style.transform = '';
          });
        });
        const cancelBtn = modal.querySelector('[data-action="pw-cancel"]');
        const submitBtn = modal.querySelector('[data-action="pw-submit"]');
        const passwordInput = modal.querySelector('input[name="dangerPassword"]');
        const textConfirmInput = modal.querySelector('input[name="textConfirm"]');
        modal.querySelectorAll('.pw-toggle-btn').forEach((btn) => {
          btn.addEventListener('click', () => {
            const input = btn.closest('.pw-toggle-wrap').querySelector('input');
            if (input.type === 'password') { input.type = 'text'; btn.innerHTML = eyeOpen; btn.setAttribute('aria-pressed', 'true'); btn.setAttribute('aria-label', '隐藏密码'); }
            else { input.type = 'password'; btn.innerHTML = eyeClose; btn.setAttribute('aria-pressed', 'false'); btn.setAttribute('aria-label', '显示密码'); }
          });
        });
        let escHandler = null;
        let tabHandler = null;
        let isClosing = false;
        const closeModal = () => {
          if (isClosing) return;
          isClosing = true;
          if (escHandler) document.removeEventListener('keydown', escHandler);
          if (tabHandler) modal.removeEventListener('keydown', tabHandler);
          document.body.style.overflow = prevOverflow;
          document.body.style.paddingRight = prevPaddingRight;
          modal.style.opacity = '0';
          modal.style.pointerEvents = 'none';
          if (dangerBox) dangerBox.style.transform = 'scale(0.95)';
          setTimeout(() => {
            modal.remove();
            if (prevFocus && prevFocus.focus) prevFocus.focus();
          }, 200);
        };
        cancelBtn.addEventListener('click', closeModal);
        modal.addEventListener('modal:cleanup', closeModal);
        escHandler = (e) => {
          if (e.key === 'Escape') {
            closeModal();
          }
        };
        document.addEventListener('keydown', escHandler);
        tabHandler = (e) => {
          if (e.key !== 'Tab') return;
          const focusable = modal.querySelectorAll('input, button:not([disabled]):not([tabindex="-1"])');
          if (focusable.length === 0) return;
          const first = focusable[0];
          const last = focusable[focusable.length - 1];
          if (e.shiftKey && document.activeElement === first) {
            e.preventDefault();
            last.focus();
          } else if (!e.shiftKey && document.activeElement === last) {
            e.preventDefault();
            first.focus();
          }
        };
        modal.addEventListener('keydown', tabHandler);
        (textConfirmInput || passwordInput || submitBtn).focus();
        submitBtn.addEventListener('click', async () => {
          const password = passwordInput ? passwordInput.value : '';
          const textConfirm = textConfirmInput ? textConfirmInput.value.trim() : '';
          if (requireTextConfirm && textConfirm !== requireTextConfirm) {
            showToast(`请输入"${requireTextConfirm}"确认`, 'error');
            textConfirmInput.focus();
            return;
          }
          if (requirePassword && !password) {
            showToast('请输入当前密码', 'error');
            passwordInput.focus();
            return;
          }
          cancelBtn.disabled = true;
          try {
            await withLoading(submitBtn, loadingText || '处理中…', () =>
              onConfirm({ password, textConfirm })
            );
            closeModal();
          } catch (error) {
            showToast(extractApiErrorMessage(error, '操作失败'), 'error');
            cancelBtn.disabled = false;
          }
        });
      };
      const unbindLoginProvider = (provider, label) => {
        const remainingMethods = (emailBound ? 1 : 0) + (gitcodeBound ? 1 : 0) + (huaweiBound ? 1 : 0);
        if (remainingMethods <= 1) {
          showToast('仅剩一种登录方式，无法解绑', 'error');
          return;
        }
        openDangerConfirmModal({
          title: `确认解绑${label}`,
          message: `解绑后将无法使用${label === 'GitCode' ? ` ${label} ` : label}登录；且冷却期（默认 24 小时）内${label === 'GitCode' ? '该 GitCode 账号' : label === '华为帐号' ? '该华为帐号' : `该${label}`}无法绑定到其他账号。确定要继续吗？`,
          confirmText: '确认解绑',
          requirePassword: hasPassword,
          loadingText: '解绑中…',
          onConfirm: async ({ password }) => {
            await api(`/api/users/me/${state.user.ID}/bind/${provider}`, {
              method: 'DELETE',
              data: hasPassword ? { password } : {}
            });
            await refreshCurrentUser();
            showToast(`${label}已解绑`);
            rerenderApp();
          }
        });
      };
      const deleteAccount = () => {
        openDangerConfirmModal({
          title: '确认注销账号',
          message: '注销后账号将无法继续登录，历史提交和排行榜记录会保留为已注销用户；且冷却期（默认 24 小时）内原绑定的邮箱/手机号/GitCode/华为帐号无法绑定到其他账号。',
          confirmText: '确认注销',
          requirePassword: hasPassword,
          requireTextConfirm: '注销账号',
          loadingText: '注销中…',
          onConfirm: async ({ password }) => {
            await api(`/api/users/me/${state.user.ID}`, {
              method: 'DELETE',
              data: {
                ...(hasPassword && { password }),
                confirm: '注销账号'
              }
            });
            clearUser();
            showToast('账号已注销');
            setTimeout(() => navTo('/auth/login'), 1500);
          }
        });
      };

      const emailSendBtn = app.querySelector('[data-action="bind-email-send"]');
      if (emailSendBtn) {
        const emailForm = emailSendBtn.closest('[data-bind-form="email"]');
        const emailCaptcha = mountCaptcha(emailForm?.querySelector('.me-bind-captcha-box'));
        emailSendBtn.addEventListener('click', async () => {
          const form = emailSendBtn.closest('[data-bind-form="email"]');
          const emailInput = form?.querySelector('input[name="email"]');
          const captchaInput = form?.querySelector('input[name="captcha"]');
          const email = String(emailInput?.value || '').trim();
          if (!email) {
            showToast('请输入邮箱地址', 'error');
            return;
          }
          if (!isValidEmail(email)) {
            showToast('邮箱格式不正确', 'error');
            return;
          }
          if (!String(captchaInput?.value || '').trim()) {
            showToast('请输入图形验证码', 'error');
            emailCaptcha?.refresh();
            return;
          }
          try {
            await withLoading(emailSendBtn, '发送中…', () =>
              api(`/api/users/me/${state.user.ID}/bind/email/code`, {
                method: 'POST',
                data: {
                  email,
                  captchaId: emailCaptcha?.getId(),
                  captchaCode: captchaInput?.value
                }
              })
            );
            showToast('验证码已发送');
          } catch (error) {
            showToast(extractApiErrorMessage(error, '发送失败'), 'error');
            emailCaptcha?.refresh();
          }
        });
      }

      const emailConfirmBtn = app.querySelector('[data-action="bind-email-confirm"]');
      if (emailConfirmBtn) {
        emailConfirmBtn.addEventListener('click', async () => {
          const form = emailConfirmBtn.closest('[data-bind-form="email"]');
          const emailInput = form?.querySelector('input[name="email"]');
          const codeInput = form?.querySelector('input[name="code"]');
          const newPasswordInput = form?.querySelector('input[name="newPassword"]');
          const email = String(emailInput?.value || '').trim();
          const code = String(codeInput?.value || '').trim();
          if (!email || !code) {
            showToast('请输入邮箱和验证码', 'error');
            return;
          }
          if (!isValidEmail(email)) {
            showToast('邮箱格式不正确', 'error');
            return;
          }
          const newPasswordValue = String(newPasswordInput?.value || '');
          if (!hasPassword && !newPasswordValue) {
            showToast('请设置新密码', 'error');
            return;
          }
          if (newPasswordValue) {
            if (newPasswordValue.length < 8) {
              showToast('密码至少8位', 'error');
              return;
            }
            if (newPasswordValue.length > 128) {
              showToast('密码不能超过128位', 'error');
              return;
            }
            if (!/[a-zA-Z]/.test(newPasswordValue) || !/\d/.test(newPasswordValue)) {
              showToast('密码需包含字母和数字', 'error');
              return;
            }
          }
          try {
            await withLoading(emailConfirmBtn, '绑定中…', () =>
              api(`/api/users/me/${state.user.ID}/bind/email/confirm`, {
                method: 'POST',
                data: { email, code, ...(newPasswordValue && { newPassword: newPasswordValue }) }
              })
            );
            await refreshCurrentUser();
            showToast('邮箱绑定成功');
            rerenderApp();
          } catch (error) {
            showToast(extractApiErrorMessage(error, '绑定失败'), 'error');
          }
        });
      }

      app.querySelectorAll('.pw-toggle-btn').forEach((btn) => {
        if (btn.dataset.bound) return;
        btn.dataset.bound = '1';
        btn.addEventListener('click', () => {
          const input = btn.closest('.pw-toggle-wrap')?.querySelector('input');
          if (!input) return;
          if (input.type === 'password') { input.type = 'text'; btn.innerHTML = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/><circle cx="12" cy="12" r="3"/></svg>'; btn.setAttribute('aria-pressed', 'true'); btn.setAttribute('aria-label', '隐藏密码'); }
          else { input.type = 'password'; btn.innerHTML = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19m-6.72-1.07a3 3 0 1 1-4.24-4.24"/><line x1="1" y1="1" x2="23" y2="23"/></svg>'; btn.setAttribute('aria-pressed', 'false'); btn.setAttribute('aria-label', '显示密码'); }
        });
      });

      const gitcodeBindBtn = app.querySelector('[data-action="bind-gitcode"]');
      if (gitcodeBindBtn) {
        gitcodeBindBtn.addEventListener('click', () => {
          startGitCodeOAuthFlow('bind', {
            userId: state.user.ID,
            returnUrl: '/me/settings'
          });
        });
      }

      const emailUnbindBtn = app.querySelector('[data-action="unbind-email"]');
      if (emailUnbindBtn) {
        emailUnbindBtn.addEventListener('click', () => {
          unbindLoginProvider('email', '邮箱');
        });
      }

      const gitcodeUnbindBtn = app.querySelector('[data-action="unbind-gitcode"]');
      if (gitcodeUnbindBtn) {
        gitcodeUnbindBtn.addEventListener('click', () => {
          unbindLoginProvider('gitcode', 'GitCode');
        });
      }

      const huaweiBindBtn = app.querySelector('[data-action="bind-huawei"]');
      if (huaweiBindBtn) {
        huaweiBindBtn.addEventListener('click', () => {
          startHuaweiOAuthFlow('bind', {
            userId: state.user.ID,
            returnUrl: '/me/settings'
          });
        });
      }

      const huaweiUnbindBtn = app.querySelector('[data-action="unbind-huawei"]');
      if (huaweiUnbindBtn) {
        huaweiUnbindBtn.addEventListener('click', () => {
          unbindLoginProvider('huawei', '华为帐号');
        });
      }

      const deleteAccountBtn = app.querySelector('[data-action="delete-account"]');
      if (deleteAccountBtn) {
        deleteAccountBtn.addEventListener('click', () => {
          deleteAccount();
        });
      }
    }
  };
}

  return {
    renderMeSettings
  };
}
