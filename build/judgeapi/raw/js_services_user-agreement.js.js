export async function loadUserAgreementHtml(fetchImpl = globalThis.fetch) {
  const response = await fetchImpl('/user-agreement-content.html', { cache: 'no-store' });
  if (!response.ok) {
    throw new Error(`用户协议暂时无法加载（HTTP ${response.status || '未知'}）`);
  }

  const html = await response.text();
  if (!String(html || '').trim()) {
    throw new Error('用户协议内容为空');
  }
  return html;
}
