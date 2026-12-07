# -*- coding: utf-8 -*-
import os, re, hashlib, shutil, sys

ROOT = r'D:\cann_gcc_2026_mfg'
os.chdir(ROOT)
NEW = 'v2026-grand-us4-csr'
BASE = 'v2025-us4-ultra'
SRC = 'v2014-c3q40-il8'

def rd(p):
    return open(p, 'r', encoding='utf-8', newline='').read()

def wr(p, t):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, 'w', encoding='utf-8', newline='\n').write(t)

def func_span(text, name):
    for m in re.finditer(re.escape(name), text):
        a, b = m.start(), m.end()
        if a > 0 and (text[a-1].isalnum() or text[a-1] == '_'):
            continue
        if b < len(text) and (text[b].isalnum() or text[b] == '_'):
            continue
        j = b
        while j < len(text) and text[j] in ' \t':
            j += 1
        if j < len(text) and text[j] == '<':
            d = 0
            while j < len(text):
                if text[j] == '<':
                    d += 1
                elif text[j] == '>':
                    d -= 1
                    if d == 0:
                        j += 1
                        break
                j += 1
        while j < len(text) and text[j] in ' \t':
            j += 1
        if j >= len(text) or text[j] != '(':
            continue
        d = 0
        while j < len(text):
            if text[j] == '(':
                d += 1
            elif text[j] == ')':
                d -= 1
                if d == 0:
                    j += 1
                    break
            j += 1
        k = j
        while k < len(text) and text[k] not in '{;':
            k += 1
        if k >= len(text) or text[k] == ';':
            continue
        d = 0
        e = k
        while e < len(text):
            if text[e] == '{':
                d += 1
            elif text[e] == '}':
                d -= 1
                if d == 0:
                    e += 1
                    break
            e += 1
        ls = text.rfind('\n', 0, m.start()) + 1
        return ls, e
    raise KeyError(name)

# ---- 0. fresh dir, copy 4 upload files from base ----
newdir = f'ops/radius/{NEW}'
if os.path.isdir(newdir):
    assert os.path.abspath(newdir).endswith('v2026-grand-us4-csr'), newdir
    shutil.rmtree(newdir)
os.makedirs(newdir + '/op_host', exist_ok=True)
os.makedirs(newdir + '/op_kernel', exist_ok=True)
for f in ['op_host/radius.cpp', 'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']:
    shutil.copyfile(f'ops/radius/{BASE}/{f}', f'{newdir}/{f}')

t = rd(f'ops/radius/{BASE}/op_kernel/radius.cpp')
t14 = rd(f'ops/radius/{SRC}/op_kernel/radius.cpp')

# ---- 1. RadiusUbDirect : v2025 body -> v2014 body ----
s25, e25 = func_span(t, 'RadiusUbDirect')
s14, e14 = func_span(t14, 'RadiusUbDirect')
old_ubd = t[s25:e25]
new_ubd = t14[s14:e14]
sig25 = t[s25:t.find('{', s25)]
sig14 = t14[s14:t14.find('{', s14)]
assert sig25 == sig14, 'signature mismatch!\n%r\n%r' % (sig25, sig14)
print('[0] RadiusUbDirect signature byte-identical (v2014 == v2025):\n' + sig25)
t = t[:s25] + new_ubd + t[e25:]
print('[1] RadiusUbDirect replaced: %d B -> %d B (net %+d)' % (len(old_ubd.encode()), len(new_ubd.encode()), len(new_ubd.encode()) - len(old_ubd.encode())))

# ---- 2. insert CSR block before CORE-END ----
csr = rd('build/v2026_grand/blk/csr_block_trim4.txt')
if not csr.endswith('\n'):
    csr += '\n'
assert csr.endswith('#endif  // RADIUS_HAVE_VEC\n'), 'CSR block must close its #ifdef'
assert csr.count('#ifdef RADIUS_HAVE_VEC') == csr.count('#endif') == 1, 'unbalanced'
anchor = '// ======== [CORE-END] ========'
assert t.count('\n' + anchor + '\n') == 1
t = t.replace('\n' + anchor + '\n', '\n' + csr + anchor + '\n', 1)
print('[2] CSR block inserted: %d B' % len(csr.encode()))

# ---- 3. DevSyncAll after namespace close ----
dev = rd('build/v2026_grand/blk/devsync.txt')
if not dev.endswith('\n'):
    dev += '\n'
anchor2 = '}  // namespace\n\ntemplate <class DT_X, bool SMALL_US = false>\nclass KernelRadius {'
assert t.count(anchor2) == 1
t = t.replace(anchor2,
              '}  // namespace\n\n' + dev +
              '\ntemplate <class DT_X, bool SMALL_US = false>\nclass KernelRadius {', 1)
print('[3] DevSyncAll inserted: %d B' % len(dev.encode()))

# ---- 4. call site inside Process(), guarded by if constexpr (!SMALL_US) ----
call = '''        // ---- [v2020/v2026] 40 核全局 CSR 流式邻域臂：D=2 / D=3 各一条，不吃就原路返回 ----
        //   门全在 CORE 段内（`RadiusGlobalCSR` 开头的标量检查）且只读 40 核同值量 ⇒ 全进或全退；
        //   [v2026] 包进 `if constexpr (!SMALL_US)` ⇒ µs 四格不实例化本臂（零体积税）。语义恒等：
        //   臂门含 `a.bn != 40`，而 host 侧 SMALL_US == 1 ⇒ `cap = 20` ⇒ 本臂永不接管。见 NOTES.md §2。
        if constexpr (!SMALL_US) {
            if (td_.d == 2u) {
                if (td_.isFp16 != 0u) {
                    if (RadiusGlobalCSR<2, true>(args_, DevSyncAll{})) { return; }
                } else {
                    if (RadiusGlobalCSR<2, false>(args_, DevSyncAll{})) { return; }
                }
            } else if (td_.d == 3u) {
                if (td_.isFp16 != 0u) {
                    if (RadiusGlobalCSR<3, true>(args_, DevSyncAll{})) { return; }
                } else {
                    if (RadiusGlobalCSR<3, false>(args_, DevSyncAll{})) { return; }
                }
            }
        }
'''
anchor3 = '    if (off == 0 && (kk & 7) == 0) {\n'
assert t.count(anchor3) == 1
t = t.replace(anchor3, anchor3 + call, 1)
print('[4] call site inserted: %d B' % len(call.encode()))

wr(f'{newdir}/op_kernel/radius.cpp', t)
print('[done] kernel bytes =', len(t.encode()))

tot = 0
for f in ['op_kernel/radius.cpp', 'op_host/radius.cpp', 'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']:
    b = open(f'{newdir}/{f}', 'rb').read()
    tot += len(b)
    assert b.count(b'\r\n') == 0, f
    print('  %-28s %8d  md5=%s  CRLF=%d' % (f, len(b), hashlib.md5(b).hexdigest(), b.count(b'\r\n')))
print('  TOTAL 4 upload files =', tot)
