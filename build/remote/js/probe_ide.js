(() => {
  const xs = [...document.querySelectorAll('.xterm')];
  const big = xs.filter(x => x.offsetWidth > 300 && x.offsetHeight > 80);
  const rows = big.length ? [...big[big.length - 1].querySelectorAll('.xterm-rows > div')]
      .map(d => d.textContent.replace(/\u00a0/g, ' ')) : [];
  return {
    href: location.href,
    title: document.title,
    ready: document.readyState,
    xterm_total: xs.length,
    xterm_big: big.length,
    sizes: big.map(x => x.offsetWidth + 'x' + x.offsetHeight),
    has_textarea: big.length ? !!big[big.length - 1].querySelector('textarea') : false,
    term_tail: rows.filter(s => s.trim()).slice(-12),
    body_len: document.body.innerText.length,
    body_head: document.body.innerText.slice(0, 300)
  };
})()
