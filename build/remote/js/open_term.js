(() => {
  const hits = [...document.querySelectorAll('a, li, span, div, button')]
    .filter(e => e.children.length === 0 && e.textContent.trim() === '\u7ec8\u7aef');
  if (!hits.length) return 'NO_TERM_LABEL';
  hits[hits.length - 1].click();
  return 'CLICKED ' + hits.length;
})()
