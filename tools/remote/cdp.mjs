#!/usr/bin/env node
// 通用 CDP 驱动器 —— 不依赖 ws 模块（Node 26 自带全局 WebSocket）。
//   node cdp.mjs list                     列出 target
//   node cdp.mjs newtab <url>             新开标签，打印 id
//   node cdp.mjs nav <tid> <url>          导航
//   node cdp.mjs eval <tid> <jsfile>      在页面里跑 js 文件，打印返回值
//   node cdp.mjs shot <tid> <out.png>     截图
//   node cdp.mjs paste <tid> <textfile>   往 xterm 粘贴（合成 paste 事件 + \r），实测可用
//   node cdp.mjs raw <tid> <textfile>     同 paste 但保留换行（heredoc 用）
//   node cdp.mjs term <tid>               打印终端可见文本
//   node cdp.mjs fetch <tid> <remotepath> 通过页面内 fetch 读远端文件（走 vscode-remote-resource shim）
import { readFileSync, writeFileSync } from 'node:fs';

const BASE = 'http://127.0.0.1:9222';
const [cmd, a1, a2] = process.argv.slice(2);

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

function connect(tid) {
  return new Promise((res, rej) => {
    const ws = new WebSocket('ws://127.0.0.1:9222/devtools/page/' + tid);
    ws.onopen = () => res(ws);
    ws.onerror = (e) => rej(new Error('ws error: ' + (e.message || e.type)));
  });
}

function call(ws, method, params = {}) {
  return new Promise((res, rej) => {
    const id = (call._id = (call._id || 0) + 1);
    const h = (m) => {
      const d = JSON.parse(m.data);
      if (d.id === id) { ws.removeEventListener('message', h); res(d.result); }
    };
    const t = setTimeout(() => { ws.removeEventListener('message', h); rej(new Error('timeout ' + method)); }, 20000);
    t.unref();
    ws.addEventListener('message', h);
    ws.send(JSON.stringify({ id, method, params }));
  });
}

async function evaluate(tid, expression, userGesture = false) {
  const ws = await connect(tid);
  const r = await call(ws, 'Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true, userGesture });
  ws.close();
  if (r.exceptionDetails) throw new Error('JS: ' + (r.exceptionDetails.exception?.description || r.exceptionDetails.text));
  return r.result?.value;
}

// 找到当前 WebIDE 的 resource shim 前缀（每次连接都会变，必须现场取）
const HASH_JS = `(() => {
  const n = performance.getEntriesByType('resource').map(e => e.name).find(n => /\\/oss-[0-9a-f]{20,}\\//.test(n));
  return n ? n.match(/oss-[0-9a-f]+/)[0] : null;
})()`;

// 注意：IDE 里可能同时存在多个 .xterm（主终端 + 小面板），务必挑「面积最大」的那个，
// 挑 DOM 里最后一个会打偏（2026-11-18 实测踩到：小面板 997x85 抢走了 paste）。
const PASTE_JS = (text, withNewlines) => `(() => {
  const xs = [...document.querySelectorAll('.xterm')].filter(x => x.offsetWidth > 300 && x.offsetHeight > 80);
  if (!xs.length) return 'NO_XTERM';
  xs.sort((a, b) => (b.offsetWidth * b.offsetHeight) - (a.offsetWidth * a.offsetHeight));
  const root = xs[0];
  const ta = root.querySelector('textarea');
  const r = root.getBoundingClientRect();
  root.dispatchEvent(new MouseEvent('mousedown', {bubbles:true, clientX:r.x+r.width/2, clientY:r.y+r.height-20}));
  root.dispatchEvent(new MouseEvent('mouseup', {bubbles:true, clientX:r.x+r.width/2, clientY:r.y+r.height-20}));
  ta.focus();
  const dt = new DataTransfer();
  dt.setData('text/plain', ${JSON.stringify(text)} + '\\r');
  ta.dispatchEvent(new ClipboardEvent('paste', { clipboardData: dt, bubbles: true, cancelable: true }));
  return 'PASTED ' + (${JSON.stringify(text)}).length;
})()`;

const FOCUS_JS = `(() => {
  const xs = [...document.querySelectorAll('.xterm')].filter(x => x.offsetWidth > 300);
  xs.sort((a, b) => (b.offsetWidth * b.offsetHeight) - (a.offsetWidth * a.offsetHeight));
  const ta = xs[0] && xs[0].querySelector('textarea');
  if (!ta) return 'NO_TA';
  ta.focus();
  return 'FOCUSED';
})()`;

if (cmd === 'list') {
  for (const t of await (await fetch(BASE + '/json/list')).json()) {
    console.log(`${t.id}  [${t.type}]  ${t.title.slice(0, 60)}\n    ${t.url.slice(0, 140)}`);
  }
} else if (cmd === 'newtab') {
  console.log((await (await fetch(BASE + '/json/new?' + encodeURIComponent(a1), { method: 'PUT' })).json()).id);
} else if (cmd === 'nav') {
  const ws = await connect(a1);
  await call(ws, 'Page.enable');
  await call(ws, 'Page.navigate', { url: a2 });
  ws.close();
  console.log('nav ok');
} else if (cmd === 'eval') {
  const v = await evaluate(a1, readFileSync(a2, 'utf8'), true);
  console.log(typeof v === 'string' ? v : JSON.stringify(v, null, 1));
} else if (cmd === 'shot') {
  const ws = await connect(a1);
  writeFileSync(a2, Buffer.from((await call(ws, 'Page.captureScreenshot', { format: 'png' })).data, 'base64'));
  console.log('shot ' + a2);
  ws.close();
} else if (cmd === 'paste' || cmd === 'raw') {
  const raw = readFileSync(a2, 'utf8');
  const text = cmd === 'raw' ? raw : raw.replace(/\r?\n/g, ' ');
  // 血泪守卫：`paste` 会把换行合并成空格 ⇒ heredoc 的终止符永远到不了自己那行 ⇒ shell 卡在 PS2，
  // 之后每条命令都被静默吞掉（看起来像"终端没反应/文件写不进去"）。多行内容必须用 raw。
  if (cmd === 'paste' && (text.includes('<<') || raw.trim().split(/\r?\n/).length > 1)) {
    throw new Error("paste 只能送单行命令；这个文件多行或含 '<<'，请改用 raw");
  }
  console.log(await evaluate(a1, PASTE_JS(text, cmd === 'raw'), true));
} else if (cmd === 'term') {
  const expr = `(() => {
    const xs = [...document.querySelectorAll('.xterm')].filter(x => x.offsetWidth > 300 && x.offsetHeight > 80);
    if (!xs.length) return 'NO_XTERM';
    return xs[xs.length - 1].innerText;
  })()`;
  console.log(await evaluate(a1, expr, true));
} else if (cmd === 'ctrl') {
  // 发真正的 Ctrl-<char>（paste 通道只能送文本，送不了 Ctrl-C 这种控制键）
  await evaluate(a1, FOCUS_JS, true);
  const ch = (a2 || 'c').toLowerCase();
  const code = 'Key' + ch.toUpperCase();
  const vk = ch.toUpperCase().charCodeAt(0);
  const ws = await connect(a1);
  for (const type of ['rawKeyDown', 'keyUp']) {
    await call(ws, 'Input.dispatchKeyEvent', { type, modifiers: 2, key: ch, code, windowsVirtualKeyCode: vk, nativeVirtualKeyCode: vk });
  }
  ws.close();
  console.log('ctrl-' + ch + ' sent');
} else if (cmd === 'push') {
  // 分块 heredoc 推文件：一次贴 ~1.4 KB，避免长贴被截断（实测 6 KB 单贴会被吃掉尾巴，
  // 尾部 `RADEOF` 丢失 ⇒ shell 卡在 PS2 续行，之后所有命令都被吞掉）。
  const body = readFileSync(a2, 'utf8').replace(/\r\n/g, '\n');
  const remote = process.argv[5];
  const lines = body.split('\n');
  const chunks = [];
  let cur = [];
  let curB = 0;
  for (const ln of lines) {
    const b = Buffer.byteLength(ln, 'utf8') + 1;
    if (curB + b > 1400 && cur.length) { chunks.push(cur); cur = []; curB = 0; }
    cur.push(ln);
    curB += b;
  }
  if (cur.length) chunks.push(cur);
  for (let i = 0; i < chunks.length; i++) {
    const text = (i === 0 ? `cat > ${remote} <<'RADEOF'\n` : `cat >> ${remote} <<'RADEOF'\n`) +
      chunks[i].join('\n') + '\nRADEOF\n';
    const r = await evaluate(a1, PASTE_JS(text, true), true);
    if (!String(r).startsWith('PASTED')) throw new Error(r);
    await sleep(500);
  }
  console.log(`pushed ${a2} -> ${remote} in ${chunks.length} chunk(s), ${Buffer.byteLength(body, 'utf8')} B`);
} else if (cmd === 'pushb64') {
  // 最稳的推文件方式：本地 base64 → 每行一条 `echo -n <chunk> >> /tmp/up.b64`（**不用 heredoc**）。
  // heredoc 一旦有一个终止符没落地，shell 就卡在 PS2 续行，之后所有命令被静默吞掉（实测踩过两次）。
  const body = readFileSync(a2, 'utf8');
  const remote = process.argv[5];
  const b64 = Buffer.from(body, 'utf8').toString('base64');
  const CH = 1200;
  const chunks = [];
  for (let i = 0; i < b64.length; i += CH) chunks.push(b64.slice(i, i + CH));
  await evaluate(a1, PASTE_JS(`rm -f /tmp/up.b64`, true), true);
  await sleep(400);
  for (const c of chunks) {
    const r = await evaluate(a1, PASTE_JS(`echo -n ${c} >> /tmp/up.b64`, true), true);
    if (!String(r).startsWith('PASTED')) throw new Error(r);
    await sleep(350);
  }
  const fin = await evaluate(a1, PASTE_JS(
    `base64 -d /tmp/up.b64 > ${remote} && rm -f /tmp/up.b64 && md5sum ${remote}`, true), true);
  console.log(`pushb64 ${a2} -> ${remote} ${Buffer.byteLength(body)} B in ${chunks.length} chunk(s)`);
} else if (cmd === 'fetch') {
  const hash = await evaluate(a1, HASH_JS);
  if (!hash) throw new Error('no shim hash');
  // 注意：这个 shim 会被浏览器 HTTP 缓存，同一个 URL 第二次读会拿到旧内容（甚至旧 404）。
  // 必须 cache:'no-store' + 每次加不同的 query 串，否则「改了文件读不到」会被误诊成"终端卡住"。
  const expr = `(async () => {
    const r = await fetch('https://127.0.0.1/${hash}/vscode-remote-resource?path=' + ${JSON.stringify(encodeURIComponent(a2))} + '&tkn=&_=' + Date.now() + Math.random(), { credentials: 'include', cache: 'no-store' });
    return { status: r.status, body: await r.text() };
  })()`;
  const v = await evaluate(a1, expr, true);
  if (v.status !== 200) console.log('HTTP ' + v.status);
  process.stdout.write(v.body);
} else {
  console.log('usage: list|newtab|nav|eval|shot|paste|raw|term|fetch');
  process.exit(1);
}
