/**
 * 弹窗焦点管理共享工具（评审清单 8：Tab 陷阱逻辑原在 5 处弹窗逐字拷贝，
 * 且 focusables 选择器已出现口径分叉——收敛到单点）
 */

// 可聚焦元素超集选择器：覆盖各弹窗的全部控件类型
// （button/input/a[href]/select/textarea；sync 弹窗仅按钮也适用超集）
const MODAL_FOCUSABLE_SELECTOR = 'button:not([disabled]), input:not([disabled]):not([type="hidden"]), a[href], select:not([disabled]), textarea:not([disabled])';

/**
 * 创建弹窗 Tab 焦点陷阱处理器。
 * 用法：modal.addEventListener('keydown', (e) => { if (e.key === 'Escape') {...} else trapModalTab(e); });
 * 行为：Tab/Shift+Tab 在弹窗内首尾循环；弹窗内无可聚焦元素时阻止 Tab 逃逸到页面，
 * 焦点收到弹窗容器（需 tabindex="-1"，见各弹窗模板）。
 */
export function createModalTabTrap(modal) {
  return function trapModalTab(e) {
    if (e.key !== 'Tab') return;
    const focusables = Array.from(modal.querySelectorAll(MODAL_FOCUSABLE_SELECTOR))
      .filter((el) => el.offsetParent !== null);
    if (focusables.length === 0) {
      // 弹窗内无可用焦点：阻止 Tab 逃逸到页面，焦点保持在弹窗容器
      e.preventDefault();
      const container = modal.querySelector('[tabindex="-1"]') || modal;
      try { container.focus({ preventScroll: true }); } catch { container.focus(); }
      return;
    }
    const first = focusables[0];
    const last = focusables[focusables.length - 1];
    // [评审 U-P3-16] 焦点不在 focusables 列表（如 tabindex=-1 容器）时同样拦截回绕：
    // 容器在 DOM 上先于其子按钮，Shift+Tab 的默认去向是弹窗外的上一个可聚焦元素
    // （原判定只看首元素/包含性，容器持焦时可逃逸到遮罩后方页面）
    const activeInFocusables = focusables.includes(document.activeElement);
    if (e.shiftKey) {
      if (!activeInFocusables || document.activeElement === first) {
        e.preventDefault();
        try { last.focus({ preventScroll: true }); } catch { last.focus(); }
      }
    } else {
      if (!activeInFocusables || document.activeElement === last) {
        e.preventDefault();
        try { first.focus({ preventScroll: true }); } catch { first.focus(); }
      }
    }
  };
}
