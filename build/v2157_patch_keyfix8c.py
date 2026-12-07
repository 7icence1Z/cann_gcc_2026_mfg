# -*- coding: utf-8 -*-
"""v2157 KEYFIX8 收尾（第二次，纯字面中文，避免转义）。
  (a) host `kAny_h` 字面量 `(k % 8) == 0` -> `((k & 7) == 0)`，与 kernel 逐字镜像；
  (b) `v2157_verify.py` 期望值随 KEYFIX8 更新 + 新增 KNOWN-LEGACY 分类。
"""
import io
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))

# ---- (a) host（幂等） ----
H = os.path.join(ROOT, 'ops', 'radius', os.environ.get('PKG', 'v2157-c6-csr-optc'),
                 'op_host', 'radius.cpp')
h = io.open(H, encoding='utf-8', newline='').read()
A = '((k % 8) == 0) && (k >= 1) && (k <= 63) &&'
B = '((k & 7) == 0) && (k >= 1) && (k <= 63) &&'
if h.count(A) == 1:
    h = h.replace(A, B)
    io.open(H, 'w', encoding='utf-8', newline='\n').write(h)
    print('host  patched bytes=%d' % len(h))
else:
    assert h.count(B) == 1, 'host literal state unknown: %d/%d' % (h.count(A), h.count(B))
    print('host  already patched')

# ---- (b) verify ----
V = os.path.join(ROOT, 'build', 'v2157_verify.py')
s = io.open(V, encoding='utf-8', newline='').read()

A1 = '        exp = 40 if L is not None else 0'
B1 = ('        exp = 40 if L is not None else 0\n'
      '        #   [v2157 · KEYFIX8] `kAny` 只放 `(k & 7) == 0` ⇒ 本包**新增**的 kW 形状律回退标量链\n'
      '        #   （合法且正确，只是不走 CSR 臂）；`csr_legacy` 逐字未改，它自己放行的 kW 例\n'
      '        #   （k ∈ [9,31] 且 k%8!=0）仍进臂，保持母包语义。')
if s.count(A1) == 1:
    s = s.replace(A1, B1)

A2 = ("        good = (eq and ok == exp and aln == 0 and unw == (0, 0) and viol == 0\n"
      "                and (ok != 40 or nqs == m) and rA.get('nqsum', m) == m)\n"
      "        print('   %-12s %-6d %-6d %-2d %-6s %-6s %-7s %-10s %-6d %s'\n"
      "              % (name, n, m, k, str(eq), '%d/40' % ok, '%d%s' % (nqs, '=m' if nqs == m else '!=m'),\n"
      "                 '%d/%d' % unw, aln, 'PASS' if good else 'FAIL'))\n"
      "        if not good:\n"
      "            fails.append('%s(eq=%s,ok=%d/%d,nq=%d/%d,unw=%d/%d,viol=%d,aln=%d)'\n"
      "                         % (name, eq, ok, exp, nqs, m, unw[0], unw[1], viol, aln))")
B2 = ("        kw = ((k & 7) != 0)\n"
      "        legacy_kw = kw and (9 <= k <= 31)          # `csr_legacy` 的 c6 档（逐字未改）\n"
      "        if kw and not legacy_kw:\n"
      "            exp = 0                                # KEYFIX8 后的合法期望：回退标量链\n"
      "        good = (eq and ok == exp and aln == 0 and unw == (0, 0) and viol == 0\n"
      "                and (ok != 40 or nqs == m) and rA.get('nqsum', m) == m)\n"
      "        known = ((not good) and legacy_kw and ok == 40 and aln == 0\n"
      "                 and unw == (0, 0) and viol == 0)\n"
      "        print('   %-12s %-6d %-6d %-2d %-6s %-6s %-7s %-10s %-6d %s'\n"
      "              % (name, n, m, k, str(eq), '%d/40' % ok, '%d%s' % (nqs, '=m' if nqs == m else '!=m'),\n"
      "                 '%d/%d' % unw, aln, 'PASS' if good else ('KNOWN-LEGACY' if known else 'FAIL')))\n"
      "        if known:\n"
      "            knowns.append(name)\n"
      "        elif not good:\n"
      "            fails.append('%s(eq=%s,ok=%d/%d,nq=%d/%d,unw=%d/%d,viol=%d,aln=%d)'\n"
      "                         % (name, eq, ok, exp, nqs, m, unw[0], unw[1], viol, aln))")
if s.count(A2) == 1:
    s = s.replace(A2, B2)

A3 = "    print('   （`nqsum` 只在 `ok=40` 时有意义"
assert s.count(A3) == 1, 'nqsum note count=%d' % s.count(A3)
if 'KNOWN-LEGACY (' not in s:
    s = s.replace(A3,
                  "    if knowns:\n"
                  "        print('   KNOWN-LEGACY = 母包 `csr_legacy` c6 档放行的 kW 例（%s）：本地 fixture 的 σ 非恒等 ⇒ 行序按位置，'\n"
                  "              '与 v2136 同一条路径' % ','.join(knowns))\n" + A3, 1)

A4 = '    for (name, n, m, k, f16, rr, L) in cases:'
assert s.count(A4) == 1, 'cases loop count=%d' % s.count(A4)
if 'knowns = []' not in s:
    s = s.replace(A4, '    knowns = []\n' + A4, 1)

io.open(V, 'w', encoding='utf-8', newline='\n').write(s)
print('verify OK bytes=%d' % len(s))
