(() => {
  const out = {};
  const xs = [...document.querySelectorAll('.xterm')].filter(x => x.offsetWidth > 300);
  out.sizes = xs.map(x => x.offsetWidth + 'x' + x.offsetHeight);
  const last = xs[xs.length - 1];
  if (last) {
    const rows = [...last.querySelectorAll('.xterm-rows > div')];
    out.n_rows = rows.length;
    out.tail = rows.slice(-8).map(d => (d.textContent || '').replace(/\u00a0/g, ' '));
    const sc = last.querySelector('.xterm-screen');
    out.screen_html_len = sc ? sc.innerHTML.length : -1;
    out.row0_html = rows.length ? rows[rows.length - 1].outerHTML.slice(0, 300) : '';
  }
  out.a11y_rows = document.querySelectorAll('.xterm-accessibility-tree > div').length;
  const res = performance.getEntriesByType('resource').map(e => e.name);
  out.shim = res.filter(n => n.includes('vscode-remote-resource')).slice(0, 3);
  out.oss = res.filter(n => /\/oss-[0-9a-f]{20,}/.test(n)).slice(0, 3);
  return out;
})()
