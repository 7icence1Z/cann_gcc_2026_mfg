import foundation from '../foundation.js';

export function createAuthPages(extraDeps = {}) {
  const deps = { ...foundation, ...extraDeps };
  const {
    app,
    navTo,
    compact,
    saveUser,
    shellDefault,
    shellAdmin,
    shellGroupAdmin,
    isGroupManagerLocal,
    isGroupAdminLocal,
    noPermissionHtml,
    ensureAuthedUserPage,
    apiPath,
    api,
    focusWithoutScroll,
    showToast,
    getGroup
  } = deps;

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

const oauthProviderMeta = {
  gitcode: { label: 'GitCode' },
  huawei: { label: '华为帐号' }
};

const eyeOpenSvg = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/><circle cx="12" cy="12" r="3"/></svg>';
const eyeCloseSvg = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19m-6.72-1.07a3 3 0 1 1-4.24-4.24"/><line x1="1" y1="1" x2="23" y2="23"/></svg>';
function pwField(name, placeholder, extra = '') {
  // [评审 U-P2-2] 与 me/settings.js 同款：button（键盘/读屏可操作）+ aria 状态
  return `<div class="pw-toggle-wrap"><input class="field" type="password" name="${name}" placeholder="${placeholder}" style="padding-right:40px;" ${extra} /><button type="button" class="pw-toggle-btn" aria-label="显示密码" aria-pressed="false">${eyeCloseSvg}</button></div>`;
}
function bindPasswordToggles(container) {
  container.querySelectorAll('.pw-toggle-btn').forEach((btn) => {
    if (btn.dataset.bound) return;
    btn.dataset.bound = '1';
    btn.addEventListener('click', () => {
      const input = btn.closest('.pw-toggle-wrap').querySelector('input');
      if (input.type === 'password') { input.type = 'text'; btn.innerHTML = eyeOpenSvg; btn.setAttribute('aria-pressed', 'true'); btn.setAttribute('aria-label', '隐藏密码'); }
      else { input.type = 'password'; btn.innerHTML = eyeCloseSvg; btn.setAttribute('aria-pressed', 'false'); btn.setAttribute('aria-label', '显示密码'); }
    });
  });
}

function getOAuthProviderMeta(provider) {
  return oauthProviderMeta[provider] || oauthProviderMeta.gitcode;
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

function startOAuthFlow(provider = 'gitcode', scene = 'login', options = {}) {
  const url = buildOAuthAuthorizeUrl(provider, scene, options);
  window.location.assign(url);
}

function startGitCodeOAuthFlow(scene = 'login', options = {}) {
  startOAuthFlow('gitcode', scene, options);
}

function startHuaweiOAuthFlow(scene = 'login', options = {}) {
  startOAuthFlow('huawei', scene, options);
}

async function renderAuthRegisterEntry(ctx) {
  const mode = String(ctx.query.mode || '').trim().toLowerCase();
  if (mode === 'gitcode') {
    return renderAuthRegisterGitCode(ctx);
  }
  if (mode === 'huawei') {
    return renderAuthRegisterHuawei(ctx);
  }
  if (mode === 'phone') {
    return renderAuthRegisterEmail();
  }
  return renderAuthRegisterEmail();
}

async function renderAuthOAuthCallback(ctx, provider = 'gitcode') {
  const ticket = String(ctx.query.ticket || '').trim();
  const oauthError = String(ctx.query.error || '').trim();
  const untilRaw = String(ctx.query.until || '').trim();
  const meta = getOAuthProviderMeta(provider);
  // 北京时间格式化（与后端冷却文案同口径）
  const formatUntil = (iso) => {
    const d = new Date(iso);
    if (!iso || Number.isNaN(d.getTime())) return '';
    const beijing = new Date(d.getTime() + 8 * 60 * 60 * 1000);
    return `${beijing.toISOString().slice(0, 10)} ${beijing.toISOString().slice(11, 16)}`;
  };
  const untilText = formatUntil(untilRaw);
  const providerLabel = provider === 'huawei' ? '该华为帐号' : '该 GitCode 账号';
  const errorText = oauthError === 'identity_cooldown'
    ? `${providerLabel}近期从其他账号释放，处于冷却期${untilText ? `（持续至北京时间 ${untilText}）` : ''}，暂时无法用于登录或注册新账号；若你刚解绑该账号且原账号仍可登录，可登录后在账号设置中重新绑定，绑回不受冷却限制`
    : '';
  const html = authShell(
    `<div class="auth-box">
      <button class="auth-close" type="button" data-action="auth-close" aria-label="关闭">×</button>
      <h3 class="auth-title">${meta.label}</h3>
      <div class="auth-sub">${errorText || '正在完成登录，请稍候…'}</div>
    </div>`
  );

  return {
    html,
    bind() {
      bindAuthClose();
      if (oauthError) {
        showToast(errorText || `${meta.label}登录失败，请稍后重试`, 'error');
        navTo('/auth/login');
        return;
      }
      if (!ticket) {
        showToast('登录票据缺失，请重试', 'error');
        navTo('/auth/login');
        return;
      }
      (async () => {
        try {
          const user = await api(`/api/users/oauth/${provider}/login/exchange`, {
            method: 'POST',
            data: { ticket }
          });
          saveUser(user);
          showToast(`${meta.label}登录成功`);
          navTo('/home');
        } catch (error) {
          showToast(error.message || `${meta.label}登录失败`, 'error');
          navTo('/auth/login');
        }
      })();
    }
  };
}

async function renderAuthGitCodeCallback(ctx) {
  return renderAuthOAuthCallback(ctx, 'gitcode');
}

async function renderAuthHuaweiCallback(ctx) {
  return renderAuthOAuthCallback(ctx, 'huawei');
}

async function renderAuthRegisterOAuth(ctx, provider = 'gitcode') {
  const registerTicket = String(ctx.query.ticket || '').trim();
  const meta = getOAuthProviderMeta(provider);
  const html = authShell(
    `<form id="register-${provider}-form" class="auth-box">
      <button class="auth-close" type="button" data-action="auth-close" aria-label="关闭">×</button>
      <h3 class="auth-title">注册账号</h3>
      <div class="auth-sub">已完成 ${meta.label} 验证，请补充站内账号信息</div>
      <div class="form-group"><label class="form-label">用户名</label><input class="field" name="username" placeholder="6至16位，建议大小写字母、数字" required /></div>
      <div class="form-group"><label class="form-label">密码</label>${pwField('password', '请输入密码', 'required autocomplete="new-password"')}</div>
      <div class="form-group">${pwField('confirmPassword', '请再次输入密码', 'required autocomplete="new-password"')}</div>
      <label class="auth-check"><input type="checkbox" name="agree" /> 同意 <a href="#/user-agreement" target="_blank" rel="noopener">《用户协议》</a></label>
      <div class="form-actions"><button class="btn primary is-w-full" type="submit">完成注册</button></div>
      <div class="auth-oauth-divider"><span>其他方式</span></div>
      <button class="auth-gitcode-btn" type="button" data-action="oauth-register-retry">重新使用 ${meta.label} 授权</button>
      <div class="footer-links"><a href="#/auth/register?mode=email">邮箱注册</a></div>
    </form>`
  );

  return {
    html,
    bind() {
      bindAuthClose();
      const form = app.querySelector(`#register-${provider}-form`);
      if (!form) return;
      bindPasswordToggles(form);

      const retryBtn = form.querySelector('[data-action="oauth-register-retry"]');
      if (retryBtn) {
        retryBtn.addEventListener('click', () => {
          startOAuthFlow(provider, 'login');
        });
      }

      form.addEventListener('submit', async (event) => {
        event.preventDefault();
        if (!registerTicket) {
          showToast(`注册票据缺失，请重新授权 ${meta.label}`, 'error');
          return;
        }
        if (form.password.value !== form.confirmPassword.value) {
          showToast('两次密码输入不一致', 'error');
          return;
        }
        if (!form.agree.checked) {
          showToast('请先同意用户协议', 'error');
          return;
        }
        try {
          const created = await api(`/api/users/register/${provider}`, {
            method: 'POST',
            data: {
              registerTicket,
              username: form.username.value.trim(),
              password: form.password.value
            }
          });
          const user = created && created._id && created.ID ? created : created?.user;
          if (user && user._id && user.ID) {
            saveUser(user);
            showToast('注册成功');
            navTo('/home');
            return;
          }
          showToast('注册成功，请手动登录');
          navTo('/auth/login');
        } catch (error) {
            showToast(error.message || '注册失败', 'error');
            if (String(error.message || '').toLowerCase().includes('expired')) {
            navTo('/auth/register');
          }
        }
      });
    }
  };
}

async function renderAuthRegisterGitCode(ctx) {
  return renderAuthRegisterOAuth(ctx, 'gitcode');
}

async function renderAuthRegisterHuawei(ctx) {
  return renderAuthRegisterOAuth(ctx, 'huawei');
}

function mountAuthCaptcha(box) {
  if (!box) return null;
  let currentId = '';

  const draw = async () => {
    try {
      const result = await api('/api/users/captcha');
      currentId = String(result?.captchaId || '');
      box.innerHTML = String(result?.image || '');
    } catch (error) {
      box.innerHTML = '<span class="is-captcha-error">验证码加载失败</span>';
      currentId = '';
    }
  };

  box.title = '点击刷新验证码';
  box.style.cursor = 'pointer';
  box.addEventListener('click', draw);
  draw();

  return {
    verify(value) {
      return String(value || '').trim().length > 0;
    },
    refresh: draw,
    getId() {
      return currentId;
    }
  };
}

async function renderAuthLogin(ctx) {
  const returnUrl = (ctx?.query?.returnUrl || '').replace(/^#/, '');
  const html = authShell(
    `<form id="login-form" class="auth-box">
      <button class="auth-close" type="button" data-action="auth-close" aria-label="关闭">×</button>
      <h3 class="auth-title">登录账号</h3>
      <div class="form-group"><label class="form-label">登录账号</label><input class="field" name="account" placeholder="电子邮箱" required /></div>
      <div class="form-group"><label class="form-label">验证信息</label><div class="auth-inline"><input class="field" name="captcha" placeholder="请输入图形验证码" /><div class="auth-ghost-box"></div></div></div>
      <div class="form-group"><label class="form-label">密码</label>${pwField('password', '请输入密码', 'required autocomplete="current-password"')}</div>
      <div class="form-actions"><button class="btn primary is-w-full" type="submit">登录</button></div>
      <div class="auth-oauth-divider"><span>或</span></div>
      <button class="auth-gitcode-btn" type="button" data-action="login-gitcode">使用 GitCode 登录</button>
      <button class="auth-gitcode-btn" type="button" data-action="login-huawei">使用华为帐号登录</button>
      <div class="footer-links"><a href="#/auth/register">注册</a><a href="#/auth/forget-password">忘记密码</a><a href="#/user-agreement" target="_blank" rel="noopener">用户协议</a></div>
    </form>`
  );

  return {
    html,
    bind() {
      bindAuthClose();
      const form = app.querySelector('#login-form');
      if (!form) return;
      bindPasswordToggles(form);
      const captcha = mountAuthCaptcha(form.querySelector('.auth-ghost-box'));
      const gitcodeBtn = form.querySelector('[data-action="login-gitcode"]');
      if (gitcodeBtn) {
        gitcodeBtn.addEventListener('click', () => {
          startGitCodeOAuthFlow('login');
        });
      }
      const huaweiBtn = form.querySelector('[data-action="login-huawei"]');
      if (huaweiBtn) {
        huaweiBtn.addEventListener('click', () => {
          startHuaweiOAuthFlow('login');
        });
      }

      form.addEventListener('submit', async (event) => {
        event.preventDefault();
        if (!form.captcha.value.trim()) {
          showToast('请输入图形验证码', 'error');
          captcha?.refresh();
          return;
        }
        try {
          const account = form.account.value.trim();
          const loginType = /^1\d{10}$/.test(account) || /^\d{6,15}$/.test(account) ? 'phone' : 'email';
          const user = await api('/api/users/login', {
            method: 'POST',
            data: {
              loginType,
              account,
              password: form.password.value,
              captchaId: captcha?.getId(),
              captchaCode: form.captcha.value
            }
          });
          saveUser(user);
          showToast('登录成功');
          navTo(returnUrl || '/home');
        } catch (error) {
          showToast(error.message || '登录失败', 'error');
          captcha?.refresh();
        }
      });
    }
  };
}

async function renderAuthForgetPassword() {
  const missingEmailHint = '该邮箱未绑定账号。如你通过第三方账号注册且尚未绑定邮箱，请先使用对应第三方账号登录，并在个人设置中绑定邮箱。';
  const html = authShell(
    `<form id="forget-password-form" class="auth-box">
      <button class="auth-close" type="button" data-action="auth-close" aria-label="关闭">×</button>
      <h3 class="auth-title">重置密码</h3>
      <div class="auth-sub">通过邮箱验证码重置密码</div>
      <div class="auth-sub">若你通过第三方账号注册且未绑定邮箱，请先使用对应第三方账号登录后，在个人设置中绑定邮箱。</div>
      <div class="form-group"><label class="form-label">邮箱</label><input class="field" name="email" placeholder="请输入注册邮箱" required /></div>
      <div class="form-group"><label class="form-label">验证信息</label><div class="auth-inline"><input class="field" name="captcha" placeholder="请输入图形验证码" /><div class="auth-ghost-box"></div></div></div>
      <div class="form-group"><div class="auth-inline"><input class="field" name="code" placeholder="请输入邮箱验证码" required /><button class="btn primary small" type="button" data-action="send-reset-code">发送验证码</button></div></div>
      <div class="form-group"><label class="form-label">新密码</label>${pwField('newPassword', '请输入新密码', 'required autocomplete="new-password"')}</div>
      <div class="form-group">${pwField('confirmPassword', '请再次输入新密码', 'required autocomplete="new-password"')}</div>
      <div class="form-actions"><button class="btn primary is-w-full" type="submit">重置密码</button></div>
      <div class="footer-links"><a href="#/auth/login">返回登录</a><a href="#/auth/register">注册账号</a></div>
    </form>`
  );

  return {
    html,
    bind() {
      bindAuthClose();
      const form = app.querySelector('#forget-password-form');
      if (!form) return;
      bindPasswordToggles(form);
      const captcha = mountAuthCaptcha(form.querySelector('.auth-ghost-box'));
      const sendBtn = form.querySelector('[data-action="send-reset-code"]');
      let cooldownTimer = 0;
      let cooldownRemaining = 0;
      const explainResetFailure = (error) => {
        const message = String(error?.message || '').trim().toLowerCase();
        if (message === 'user not found') {
          return missingEmailHint;
        }
        return error?.message || '';
      };

      const stopCooldown = () => {
        if (cooldownTimer) {
          window.clearInterval(cooldownTimer);
          cooldownTimer = 0;
        }
      };

      const renderCooldown = () => {
        if (!sendBtn) return;
        if (cooldownRemaining > 0) {
          sendBtn.disabled = true;
          sendBtn.textContent = `${cooldownRemaining}s后重发`;
          return;
        }
        sendBtn.disabled = false;
        sendBtn.textContent = '发送验证码';
      };

      const startCooldown = (seconds) => {
        cooldownRemaining = Math.max(1, Number(seconds) || 60);
        renderCooldown();
        stopCooldown();
        cooldownTimer = window.setInterval(() => {
          cooldownRemaining -= 1;
          if (cooldownRemaining <= 0) {
            cooldownRemaining = 0;
            stopCooldown();
          }
          renderCooldown();
        }, 1000);
      };

      if (sendBtn) {
        sendBtn.addEventListener('click', async () => {
          const email = form.email.value.trim();
          if (!email) {
            showToast('请输入注册邮箱', 'error');
            focusWithoutScroll(form.email);
            return;
          }
          if (!form.captcha.value.trim()) {
            showToast('请输入图形验证码', 'error');
            captcha?.refresh();
            return;
          }
          try {
            const result = await api('/api/users/password/reset/code', {
              method: 'POST',
              data: {
                email,
                captchaId: captcha?.getId(),
                captchaCode: form.captcha.value
              }
            });
            startCooldown(result?.retryAfterSeconds || 60);
            showToast('验证码已发送到邮箱');
          } catch (error) {
            showToast(explainResetFailure(error) || '发送失败', 'error', 10000);
            captcha?.refresh();
          }
        });
      }

      form.addEventListener('submit', async (event) => {
        event.preventDefault();
        if (form.newPassword.value !== form.confirmPassword.value) {
          showToast('两次密码输入不一致', 'error');
          focusWithoutScroll(form.confirmPassword);
          return;
        }
        try {
          await api('/api/users/password/reset', {
            method: 'POST',
            data: {
              email: form.email.value.trim(),
              code: form.code.value.trim(),
              newPassword: form.newPassword.value
            }
          });
          showToast('密码已重置，请使用新密码登录');
          navTo('/auth/login');
        } catch (error) {
          showToast(explainResetFailure(error) || '重置失败', 'error', 10000);
        }
      });
    }
  };
}

async function renderAuthRegisterEmail() {
  const html = authShell(
    `<form id="register-email-form" class="auth-box">
      <button class="auth-close" type="button" data-action="auth-close" aria-label="关闭">×</button>
      <h3 class="auth-title">注册账号</h3>
      <div class="auth-sub">已有账号，<a href="#/auth/login">去登录</a></div>
      <div class="auth-tabs single">
        <a class="active" href="#/auth/register?mode=email">邮箱地址注册</a>
      </div>
      <div class="form-group"><label class="form-label">用户名</label><input class="field" name="username" placeholder="6至16位，建议大小写字母、数字" required /></div>
      <div class="form-group"><label class="form-label">密码</label>${pwField('password', '请输入密码', 'required autocomplete="new-password"')}</div>
      <div class="form-group">${pwField('confirmPassword', '请再次输入密码', 'required autocomplete="new-password"')}</div>
      <div class="form-group"><label class="form-label">验证信息</label><input class="field" name="email" placeholder="邮箱" required /></div>
      <div class="form-group"><div class="auth-inline"><input class="field" name="captcha" placeholder="请输入图形验证码" /><div class="auth-ghost-box"></div></div></div>
      <div class="form-group"><div class="auth-inline"><input class="field" name="code" placeholder="6位数字验证" required /><button class="btn primary small" type="button" data-action="send-email-code">发送验证码</button></div></div>
      <div class="form-actions"><button class="btn primary is-w-full" type="submit">注册</button></div>
      <div class="auth-oauth-divider"><span>或</span></div>
      <button class="auth-gitcode-btn" type="button" data-action="register-gitcode">使用 GitCode 注册</button>
      <button class="auth-gitcode-btn" type="button" data-action="register-huawei">使用华为帐号注册</button>
      <label class="auth-check"><input type="checkbox" name="agree" /> 同意 <a href="#/user-agreement" target="_blank" rel="noopener">《用户协议》</a></label>
    </form>`
  );

  return {
    html,
    bind() {
      bindAuthClose();
      const form = app.querySelector('#register-email-form');
      if (!form) return;
      bindPasswordToggles(form);
      const captcha = mountAuthCaptcha(form.querySelector('.auth-ghost-box'));
      const sendBtn = form.querySelector('[data-action="send-email-code"]');
      const gitcodeBtn = form.querySelector('[data-action="register-gitcode"]');
      if (gitcodeBtn) {
        gitcodeBtn.addEventListener('click', () => {
          startGitCodeOAuthFlow('login');
        });
      }
      const huaweiBtn = form.querySelector('[data-action="register-huawei"]');
      if (huaweiBtn) {
        huaweiBtn.addEventListener('click', () => {
          startHuaweiOAuthFlow('login');
        });
      }
      let cooldownTimer = 0;
      let cooldownRemaining = 0;

      const stopCooldown = () => {
        if (cooldownTimer) {
          window.clearInterval(cooldownTimer);
          cooldownTimer = 0;
        }
      };

      const renderCooldown = () => {
        if (!sendBtn) return;
        if (cooldownRemaining > 0) {
          sendBtn.disabled = true;
          sendBtn.textContent = `${cooldownRemaining}s后重发`;
          return;
        }
        sendBtn.disabled = false;
        sendBtn.textContent = '发送验证码';
      };

      const startCooldown = (seconds) => {
        cooldownRemaining = Math.max(1, Number(seconds) || 60);
        renderCooldown();
        stopCooldown();
        cooldownTimer = window.setInterval(() => {
          cooldownRemaining -= 1;
          if (cooldownRemaining <= 0) {
            cooldownRemaining = 0;
            stopCooldown();
          }
          renderCooldown();
        }, 1000);
      };

      if (sendBtn) {
        sendBtn.addEventListener('click', async () => {
          const email = form.email.value.trim();
          if (!email) {
            showToast('请输入邮箱', 'error');
            focusWithoutScroll(form.email);
            return;
          }
          if (!form.captcha.value.trim()) {
            showToast('请输入图形验证码', 'error');
            captcha?.refresh();
            return;
          }
          try {
            const result = await api('/api/users/register/email/code', {
              method: 'POST',
              data: {
                email,
                captchaId: captcha?.getId(),
                captchaCode: form.captcha.value
              }
            });
            startCooldown(result?.retryAfterSeconds || 60);
            showToast('验证码已发送');
          } catch (error) {
            showToast(error.message || '发送失败', 'error');
            captcha?.refresh();
          }
        });
      }
      form.addEventListener('submit', async (event) => {
        event.preventDefault();
        if (form.password.value !== form.confirmPassword.value) {
          showToast('两次密码输入不一致', 'error');
          return;
        }
        if (!form.agree.checked) {
          showToast('请先同意用户协议', 'error');
          return;
        }
        if (!form.captcha.value.trim()) {
          showToast('请输入图形验证码', 'error');
          captcha?.refresh();
          return;
        }
        try {
          const created = await api('/api/users/register/email', {
            method: 'POST',
            data: {
              email: form.email.value.trim(),
              nickname: form.username.value.trim(),
              code: form.code.value.trim(),
              password: form.password.value,
              captchaId: captcha?.getId(),
              captchaCode: form.captcha.value
            }
          });
          const createdUser = created && created._id && created.ID ? created : created?.user;
          if (createdUser && createdUser._id && createdUser.ID) {
            saveUser(createdUser);
          } else {
            const account = form.email.value.trim();
            const password = form.password.value;
            try {
              const user = await api('/api/users/login', {
                method: 'POST',
                data: {
                  loginType: 'email',
                  account,
                  password
                }
              });
              if (user && user._id && user.ID) {
                saveUser(user);
              }
            } catch (_error) {
              showToast('注册成功，请手动登录');
              navTo('/auth/login');
              return;
            }
          }
          showToast('注册成功');
          navTo('/home');
        } catch (error) {
          showToast(error.message || '注册失败', 'error');
          captcha?.refresh();
        }
      });
    }
  };
}

async function renderAuthRegisterPhone() {
  return renderAuthRegisterEmail();
}

function adminGuard(active, message) {
  return {
    html: shellAdmin(noPermissionHtml(message), active),
    bind() {}
  };
}

async function ensureGroupAdminPage(groupId, active, options = {}) {
  const auth = ensureAuthedUserPage();
  if (auth) return { blocked: true, response: auth };
  const group = await getGroup(groupId);
  const requireAdmin = Boolean(options.requireAdmin);
  if (group?.is_public) {
    return {
      blocked: true,
      response: {
        html: shellDefault(
          `<main class="page-main">${noPermissionHtml('公共小组管理界面已关闭，请在超级后台编辑开放题库与开放赛事')}</main>`,
          { top: 'groups' }
        ),
        bind() {}
      }
    };
  }
  const isAdmin = isGroupAdminLocal(group);
  const isManager = isGroupManagerLocal(group);
  const canAccess = requireAdmin ? isAdmin : isManager;
  if (!canAccess) {
    const message = requireAdmin && isManager && !isAdmin ? '助教无权编辑赛事和题单' : '你不是该小组管理成员';
    return {
      blocked: true,
      response: {
        html: shellGroupAdmin(noPermissionHtml(message), active, groupId, group.title || group.name, { group }),
        bind() {}
      }
    };
  }
  return { blocked: false, group, isAdmin, isManager };
}

  return {
    renderAuthRegisterEntry,
    renderAuthGitCodeCallback,
    renderAuthHuaweiCallback,
    renderAuthRegisterGitCode,
    renderAuthRegisterHuawei,
    renderAuthLogin,
    renderAuthForgetPassword,
    renderAuthRegisterEmail,
    renderAuthRegisterPhone
  };
}
