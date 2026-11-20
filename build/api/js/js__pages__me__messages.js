export function createMeMessagePages(deps) {
  const {
    app,
    state,
    rerenderApp,
    escapeHtml,
    hashPath,
    ensureAuthedUserPage,
    api,
    showToast,
    meProfileShell,
    bindMeProfileShell,
    mePager,
    settle,
    failedBlock,
    messageActionLabel,
    messageStatusMeta,
    pendingMessageActions,
    canHandleMessage,
    getMeOverview
  } = deps;

async function renderMeMessages(ctx) {
  const auth = ensureAuthedUserPage();
  if (auth) return auth;

  const status = String(ctx.query.status || '');
  // 评审 B-F8/U29：msgPage 为非数字（?msgPage=abc）时 Number→NaN，需与其它页一样兜底为 1
  const rawPage = Number(ctx.query.msgPage);
  const page = Number.isFinite(rawPage) && rawPage >= 1 ? Math.floor(rawPage) : 1;
  const size = 20;
  const skip = (page - 1) * size;

  // 评审 B2/D1：失败与空数据分开，失败给重试入口
  const [responseResult, overviewResult] = await Promise.all([
    settle(
      api('/api/messages', {
        query: {
          userId: state.user._id,
          status: status || undefined,
          withCount: 1,
          skip,
          limit: size
        }
      })
    ),
    getMeOverview()
  ]);
  const response = responseResult.ok ? responseResult.data : null;
  const overview = overviewResult.ok ? overviewResult.data : null;

  const list = Array.isArray(response) ? response : response?.list || [];
  const total = Array.isArray(response) ? list.length : response?.total || list.length;

  // 评审 D11：状态筛选改为页签下方的二级筛选（.pf-subnav），分页换新外壳的 mePager，
  // 不再与主页签并排出现两代「页签 + 分页」控件
  const filterLink = (value, label) =>
    `<a class="${status === value ? 'on' : ''}"${status === value ? ' aria-current="page"' : ''} href="${hashPath('/me/messages', value ? { status: value } : {})}">${label}</a>`;

  const html = meProfileShell(
    `<div class="pf-subnav"><a href="${hashPath('/me')}">‹ 返回个人中心</a></div>
    <section class="pf-card section">
      <div class="pf-block-head">
        <h3>我的消息</h3>
        <span class="pf-block-meta">由顶部铃铛「查看全部消息」进入</span>
      </div>
      <nav class="pf-subnav pf-subnav--filter" aria-label="消息状态筛选">
        ${filterLink('', '全部')}${filterLink('unread', '未读')}${filterLink('handled', '已处理')}
      </nav>
      <div class="notice-list message-list-scroll" aria-live="polite" aria-atomic="false">
        ${
          !responseResult.ok
            ? failedBlock()
            : list
                .map((msg) => {
                  const meta = messageStatusMeta(msg);
                  const actionable = canHandleMessage(msg);
                  // 评审 U10：列表里多条消息都有「删除/标记已读」等同名按钮，读屏连读时无法区分——
                  // 给每个动作按钮加带标题的可访问名称
                  const msgTitle = msg.title || msg.type || '消息';
                  const actionButtons = actionable
                    ? pendingMessageActions(msg)
                        .map(
                          (action) =>
                            `<button class="btn small" data-action="message-action" data-msg-id="${msg._id}" data-msg-action="${escapeHtml(action)}" aria-label="${escapeHtml(
                              `${messageActionLabel(action)}：${msgTitle}`
                            )}">${escapeHtml(messageActionLabel(action))}</button>`
                        )
                        .join('')
                    : '';
                  const readButton = String(msg.status || '').toLowerCase() === 'unread'
                    ? `<button class="btn small" data-action="message-read" data-msg-id="${msg._id}" aria-label="标记已读：${escapeHtml(msgTitle)}">标记已读</button>`
                    : '';
                  const deleteButton = `<button class="btn small" data-action="message-delete" data-msg-id="${msg._id}" aria-label="删除：${escapeHtml(msgTitle)}">删除</button>`;
                  const resultHint = !actionable && ['accepted', 'rejected', 'expired'].includes(String(msg.status || '').toLowerCase())
                    ? `<span class="muted">处理结果：${meta.text}</span>`
                    : '';
                  return `<article class="notice-item">
            <div class="is-flex-between-center-gap10">
              <strong>${escapeHtml(msg.title || msg.type || '消息')}</strong>
              <span class="pill ${meta.pill}">${escapeHtml(meta.text)}</span>
            </div>
            <div class="muted is-mt-8">${escapeHtml(msg.content || '')}</div>
            <div class="form-actions is-mt-10">
              ${actionButtons}
              ${readButton}
              ${deleteButton}
              ${resultHint}
            </div>
          </article>`;
                })
                .join('') || '<div class="pf-empty pf-empty-block">暂无消息</div>'
        }
      </div>
      ${responseResult.ok ? mePager({ total, page, size }, '/me/messages', 'msg', { status: status || undefined }) : ''}
    </section>`,
    'messages',
    { overview, pageLabel: '我的消息' }
  );

  return {
    html,
    bind() {
      bindMeProfileShell();
      app.querySelectorAll('[data-action="me-retry"]').forEach((button) => {
        button.addEventListener('click', () => rerenderApp());
      });

      app.querySelectorAll('[data-action="message-action"]').forEach((button) => {
        button.addEventListener('click', async () => {
          try {
            await api(`/api/messages/${button.dataset.msgId}/action`, {
              method: 'POST',
              data: {
                userId: state.user._id,
                action: button.dataset.msgAction
              }
            });
            showToast('已处理消息');
            rerenderApp();
          } catch (error) {
            showToast(error.message || '操作失败', 'error');
          }
        });
      });

      app.querySelectorAll('[data-action="message-read"]').forEach((button) => {
        button.addEventListener('click', async () => {
          try {
            await api(`/api/messages/${button.dataset.msgId}/read`, {
              method: 'PATCH',
              data: { userId: state.user._id }
            });
            showToast('已标记为已读');
            rerenderApp();
          } catch (error) {
            showToast(error.message || '操作失败', 'error');
          }
        });
      });

      app.querySelectorAll('[data-action="message-delete"]').forEach((button) => {
        button.addEventListener('click', async () => {
          if (!confirm('确认删除该消息？')) return;
          try {
            await api(`/api/messages/${button.dataset.msgId}`, {
              method: 'DELETE',
              query: { userId: state.user._id }
            });
            showToast('消息已删除');
            rerenderApp();
          } catch (error) {
            showToast(error.message || '删除失败', 'error');
          }
        });
      });
    }
  };
}

  return {
    renderMeMessages
  };
}
