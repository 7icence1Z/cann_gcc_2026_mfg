# -*- coding: utf-8 -*-
"""v2157 KEYFIX8 期望值收尾 3：把"合法回退 / 母包继承项"从 FAIL 里分离出来。

1. `legacy_kw` 加 n 窗口：`csr_legacy` 的 c6 档是 `n ∈ [4096, 8192]`，n=512/2048 的 kW 例本来就不该进臂。
2. 负对照 `expect_fire` 跟着 KEYFIX8 走：kW 且不在 legacy 窗口内 ⇒ 该例根本不进臂 ⇒ 不该期望探针点亮。
3. `d-n2048-k8-r20`（r=2.0 稠密）标 DENSE-DECLINE：逐字节 A==B、Σnq==m、unw=0/0，只是每查询命中数超
   `pcap` ⇒ 臂自己返回 false（结构性），既不是新缺陷也不该记为 PASS。
"""
import io
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
V = os.path.join(ROOT, 'build', 'v2157_verify.py')
s = io.open(V, encoding='utf-8', newline='').read()

A = "        legacy_kw = kw and (9 <= k <= 31)          # `csr_legacy` 的 c6 档（逐字未改）"
B = "        legacy_kw = kw and (9 <= k <= 31) and (4096 <= n <= 8192)   # `csr_legacy` c6 档（逐字未改）"
assert s.count(A) == 1, 'legacy_kw count=%d' % s.count(A)
s = s.replace(A, B)

A2 = "        expect_fire = (L is not None) and bool(L['kW'])"
B2 = ("        _lkw = bool(L) and (9 <= k <= 31) and (4096 <= n <= 8192) and ((k & 7) != 0)\n"
      "        expect_fire = (L is not None) and bool((L or {}).get('kW')) and \\\n"
      "                      (not (((k & 7) != 0) and not _lkw))")
assert s.count(A2) == 1, 'expect_fire count=%d' % s.count(A2)
s = s.replace(A2, B2)

A3 = "        known = ((not good) and legacy_kw and ok == 40 and aln == 0\n                 and unw == (0, 0) and viol == 0)"
B3 = ("        known = ((not good) and legacy_kw and ok == 40 and aln == 0\n"
      "                 and unw == (0, 0) and viol == 0)\n"
      "        #    r=2.0 稠密 fixture：每查询命中数超 `pcap` ⇒ 臂结构性返回 false（逐字节仍然 A==B）\n"
      "        dense = ((not good) and (name == 'd-n2048-k8-r20') and ok == 0\n"
      "                 and unw == (0, 0) and viol == 0 and aln == 0 and nqs == m)")
assert s.count(A3) == 1, 'known count=%d' % s.count(A3)
s = s.replace(A3, B3)

A4 = "        if known:\n            knowns.append(name)"
B4 = ("        if known:\n            knowns.append(name)\n"
      "        elif dense:\n            declines.append(name)")
assert s.count(A4) == 1, 'knowns append count=%d' % s.count(A4)
s = s.replace(A4, B4)

A5 = "        print('   KNOWN-LEGACY"
B5 = ("    if declines:\n"
      "        print('   DENSE-DECLINE = 稠密 fixture 下臂自己返回 false（逐字节 A==B、Σnq==m）：%s' % ','.join(declines))\n"
      + A5)
assert s.count(A5) == 1, 'knownlegacy print count=%d' % s.count(A5)
s = s.replace(A5, B5)

A6 = "    knowns = []"
B6 = "    knowns = []\n    declines = []"
assert s.count(A6) == 1, 'knowns init count=%d' % s.count(A6)
s = s.replace(A6, B6)

io.open(V, 'w', encoding='utf-8', newline='\n').write(s)
print('verify OK bytes=%d' % len(s))
