# -*- coding: utf-8 -*-
import re, difflib, hashlib, sys
PKG = 'v2026-grand-us4-csr'
p = f'ops/radius/{PKG}/op_kernel/radius.cpp'
t = open(p, 'rb').read()
s = t.decode('utf-8')
print('bytes=%d md5=%s CRLF=%d' % (len(t), hashlib.md5(t).hexdigest(), t.count(b'\r\n')))
# 控制字符
ctrl = sorted({hex(ord(c)) for c in s if ord(c) < 0x20 and c not in '\n\t'})
print('control chars:', ctrl if ctrl else 'none')
# 禁 unsigned<->float
bad = re.findall(r'\(float\)\s*\(\s*(?:uint32_t|uint64_t|uint16_t|uint8_t|unsigned)', s)
bad += re.findall(r'\(float\)\s*\(\s*\w*(?:st|len|cnt|nq|kk)\s*[*+-]', s)
print('(float)(unsigned...) suspects:', sorted(set(bad))[:10])
# 结构自检
for k in ['bool RadiusGlobalCSR', 'struct DevSyncAll', 'if constexpr (!SMALL_US) {',
          '#endif  // RADIUS_HAVE_VEC', 'template bool RadiusGlobalCSR<2, false, RadiusCsrNoSync>']:
    print('  %-52s x%d' % (k, s.count(k)))
print('SyncAll calls in file:', s.count('AscendC::SyncAll'), '| syncAll() barrier sites:',
      len(re.findall(r'^\s*syncAll\(\);\s+// #', s, re.M)))
# host workspace
h = open(f'ops/radius/{PKG}/op_host/radius.cpp', encoding='utf-8', newline='').read()
print('workspace set to 0:', bool(re.search(r'currentWorkspace\[0\]\s*=\s*0\s*;', h)))

# 与 v2025 的差异区块统计
a = open('ops/radius/v2025-us4-ultra/op_kernel/radius.cpp', encoding='utf-8', newline='').read().split('\n')
b = s.split('\n')
sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
ops = [o for o in sm.get_opcodes() if o[0] != 'equal']
print('diff hunks vs v2025: %d' % len(ops))
for tag, i1, i2, j1, j2 in ops:
    print('  %-8s a[%d:%d] %d lines -> b[%d:%d] %d lines | first b line: %r'
          % (tag, i1, i2, i2 - i1, j1, j2, j2 - j1, (b[j1][:70] if j1 < len(b) else '')))
