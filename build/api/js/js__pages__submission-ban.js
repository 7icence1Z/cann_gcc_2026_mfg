export const SUBMISSION_BAN_SCOPE_COPY = {
  problem: {
    label: '封禁该题提交',
    description: '使该用户在本题中现有的全部提交成绩无效，之后仍可继续提交。'
  },
  contest: {
    label: '封禁赛事提交',
    description: '使该用户在本赛事中现有的全部提交成绩无效，之后仍可继续提交。'
  },
  contest_remove: {
    label: '封禁并移出赛事',
    description: '使该用户在本赛事中的提交成绩无效，将其移出队伍，并禁止继续提交。'
  }
};

export function submissionBanScopeCopy(scope) {
  return SUBMISSION_BAN_SCOPE_COPY[String(scope || '')] || null;
}

export function renderSubmissionBanAction({ canManage, submissionId, targetLabel, escapeHtml }) {
  if (!canManage || !String(submissionId || '').trim()) return '';
  const esc = escapeHtml || ((v) => String(v ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c])));
  return `<button class="btn danger small submission-ban-btn" type="button" data-submission-id="${esc(submissionId)}" data-target-label="${esc(targetLabel)}" aria-label="封禁 ${esc(targetLabel)} 的提交">封禁</button>`;
}

export function renderSubmissionBanModal({ isTeamRanking }) {
  return `<div class="modal-mask is-hidden" id="submission-ban-modal">
    <section class="card submission-ban-dialog" role="dialog" aria-modal="true" aria-labelledby="submission-ban-title">
      <div class="toolbar is-mb-12">
        <div>
          <h3 class="section-title is-mb-4" id="submission-ban-title">封禁提交成绩</h3>
          <div class="section-sub">封禁对象：<strong id="submission-ban-target">-</strong></div>
        </div>
        <button class="btn small" type="button" data-action="close-submission-ban">关闭</button>
      </div>
      <form id="submission-ban-form">
        <div class="submission-ban-options">
          ${Object.entries(SUBMISSION_BAN_SCOPE_COPY).map(([scope, copy], index) => `<label class="submission-ban-option">
            <input type="radio" name="scope" value="${scope}" ${index === 0 ? 'checked' : ''} />
            <span><strong>${copy.label}</strong><small>${copy.description}</small></span>
          </label>`).join('')}
        </div>
        ${isTeamRanking ? '<p class="submission-ban-team-note">团队排行榜中，封禁对象是该行的实际提交者，不会批量封禁队内其他成员。</p>' : ''}
        <div class="submission-ban-warning">第三档会阻止该用户继续参加本赛事，请确认操作范围。</div>
        <div class="submission-ban-actions">
          <button class="btn" type="button" data-action="close-submission-ban">取消</button>
          <button class="btn danger" type="submit" id="submission-ban-confirm">确认封禁</button>
        </div>
      </form>
    </section>
  </div>`;
}

export function bindSubmissionBanModal({
  api,
  showToast,
  openOverlayModal,
  closeOverlayModal,
  onSuccess
}) {
  const modalEl = document.querySelector('#submission-ban-modal');
  const formEl = document.querySelector('#submission-ban-form');
  const targetEl = document.querySelector('#submission-ban-target');
  const confirmEl = document.querySelector('#submission-ban-confirm');
  const closeButtons = document.querySelectorAll('[data-action="close-submission-ban"]');
  let inFlight = false;
  let triggerBtn = null;

  const onEsc = (event) => {
    if (!modalEl || !modalEl.isConnected) {
      document.removeEventListener('keydown', onEsc);
      document.removeEventListener('keydown', focusTrap);
      return;
    }
    if (event.key === 'Escape') closeModal();
  };

  const focusTrap = (event) => {
    if (!modalEl || !modalEl.isConnected || modalEl.style.display === 'none') {
      document.removeEventListener('keydown', focusTrap);
      return;
    }
    if (event.key !== 'Tab') return;
    const focusable = [...new Set(Array.from(modalEl.querySelectorAll(
      'button:not([disabled]), a[href]:not([tabindex="-1"]), input:not([disabled]):not([type="hidden"]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"]):not([disabled])'
    )).filter((el) => el.offsetParent !== null))];
    if (focusable.length === 0) return;
    const first = focusable[0];
    const last = focusable[focusable.length - 1];
    if (event.shiftKey) {
      if (document.activeElement === first || !modalEl.contains(document.activeElement)) {
        event.preventDefault();
        last.focus();
      }
    } else {
      if (document.activeElement === last || !modalEl.contains(document.activeElement)) {
        event.preventDefault();
        first.focus();
      }
    }
  };

  const performClose = () => {
    closeOverlayModal(modalEl, 'submission-ban-modal');
    if (formEl) {
      const defaultScope = Object.keys(SUBMISSION_BAN_SCOPE_COPY)[0];
      const defaultRadio = formEl.querySelector(`input[name="scope"][value="${defaultScope}"]`);
      if (defaultRadio) defaultRadio.checked = true;
    }
    document.removeEventListener('keydown', onEsc);
    document.removeEventListener('keydown', focusTrap);
    if (triggerBtn?.isConnected) triggerBtn.focus();
    triggerBtn = null;
  };

  const closeModal = () => {
    if (inFlight) return;
    performClose();
  };

  document.querySelectorAll('.submission-ban-btn').forEach((button) => {
    button.addEventListener('click', () => {
      if (!modalEl || !formEl) return;
      triggerBtn = button;
      formEl.dataset.submissionId = String(button.dataset.submissionId || '');
      if (targetEl) targetEl.textContent = button.dataset.targetLabel || '-';
      openOverlayModal(modalEl, 'submission-ban-modal');
      document.addEventListener('keydown', onEsc);
      document.addEventListener('keydown', focusTrap);
      formEl.querySelector('input[name="scope"]:checked')?.focus();
    });
  });

  closeButtons.forEach((button) => {
    button.addEventListener('click', closeModal);
  });

  if (modalEl) {
    modalEl.addEventListener('click', (event) => {
      if (event.target === modalEl) closeModal();
    });
  }

  if (formEl) {
    formEl.addEventListener('submit', async (event) => {
      event.preventDefault();
      if (inFlight) return;
      const submissionId = String(formEl.dataset.submissionId || '').trim();
      const scope = String(new FormData(formEl).get('scope') || '');
      if (!submissionId || !submissionBanScopeCopy(scope)) return;
      inFlight = true;
      if (confirmEl) {
        confirmEl.disabled = true;
        confirmEl.textContent = '处理中…';
      }
      closeButtons.forEach((btn) => { btn.disabled = true; });
      let banSucceeded = false;
      try {
        const result = await api(`/api/submissions/${encodeURIComponent(submissionId)}/ban`, {
          method: 'POST',
          data: { scope }
        });
        const count = Number(result?.affected_submission_count || 0);
        const rankingFailureCount = Array.isArray(result?.ranking_failures)
          ? result.ranking_failures.length
          : 0;
        showToast(
          rankingFailureCount
            ? `封禁已生效，新增标记 ${count} 条提交；${rankingFailureCount} 个题目的排行榜将在后续访问时重建`
            : `封禁已生效，新增标记 ${count} 条提交`,
          rankingFailureCount ? 'warning' : 'success'
        );
        performClose();
        banSucceeded = true;
      } catch (error) {
        showToast(error?.message || '封禁失败，请稍后重试', 'error');
      } finally {
        inFlight = false;
        if (confirmEl?.isConnected) {
          confirmEl.disabled = false;
          confirmEl.textContent = '确认封禁';
        }
        closeButtons.forEach((btn) => { if (btn.isConnected) btn.disabled = false; });
      }
      if (banSucceeded && typeof onSuccess === 'function') {
        try { onSuccess(); } catch (_) {}
      }
    });
  }
}
