# -*- coding: utf-8 -*-
"""建 v1611-mruler：把 v319 的计时尺子改造成「m 尺」。

唯一变量：`td_.spin` 的语义从「30k 次乘加/权重」改成「1 次乘加/刻度」，
并由 host 把 `spin = (m >> 9) * M` 写进 tiling（v940 里这个写入被 v324 删掉了，是死码）。

两发读数（只改 host 的 M，内核逐字节相同）：
    ΔT(cell) = T(M=2000) − T(M=1000) = (m>>9) × 1000 × 2.333 ns
    ⇒ m(cell) = 512 × ΔT / (1000 × 2.333 ns)
    价格无关写法：m(cell) = 512 × (m(c5)/512) × ΔT(cell)/ΔT(c5)
"""
import hashlib
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]          # D:\cann_gcc_2026_mfg
SRC = ROOT / 'ops' / 'radius' / 'v940-c2vec'
DST = ROOT / 'ops' / 'radius' / 'v1611-mruler'

if DST.exists():
    raise SystemExit('destination already exists: %s' % DST)
shutil.copytree(SRC, DST)

# ---------------- 1) 内核：刻度 30000 → 1 ----------------
kp = DST / 'op_kernel' / 'radius.cpp'
kt = kp.read_text(encoding='utf-8', newline='')
A = ('        const int64_t iters = static_cast<int64_t>(td_.spin) * 30000LL;'
     '   // 1 权重 \u2248 30k \u6b21\u4e58\u52a0')
B = ('        const int64_t iters = static_cast<int64_t>(td_.spin) * 1LL;'
     '   // [v1611] 1 \u523b\u5ea6 = 1 \u6b21\u4e58\u52a0 (\u22482.333 ns, v534 \u6807\u5b9a 30k\u00d770us)')
assert kt.count(A) == 1, 'kernel anchor count = %d' % kt.count(A)
kt = kt.replace(A, B)
kp.write_text(kt, encoding='utf-8', newline='\n')

# ---------------- 2) host：补上 tiling->spin 的写入 ----------------
hp = DST / 'op_host' / 'radius.cpp'
ht = hp.read_text(encoding='utf-8', newline='')
C = """        // [v536 \u00b7 \u672c\u53d1\u552f\u4e00\u53d8\u91cf] \u7eaf host\uff1a\u628a m \u63a5\u5230\u523b\u5ea6\u5c3a\u4e0a\uff08\u5185\u6838\u4e00\u5b57\u672a\u6539\uff0cmd5 \u4e0e v511 \u76f8\u540c\uff09\u3002
    //   1 \u6743\u91cd \u2248 70 us\uff08\u5224\u9898\u673a v534 \u5b9e\u6d4b\u53e3\u5f84\uff09\u3002m <= 262144/64 = 4096 \u21d2 spin <= 8 \u21d2 \u6700\u591a +560 us\u3002
    uint32_t mw = (uint32_t)((m > 0 ? m : 0) >> 9);
    if (mw > 24u) { mw = 24u; }
    spin = mw;"""
D = """        // [v1611 \u00b7 \u672c\u53d1\u552f\u4e00\u53d8\u91cf] m \u5c3a\uff1a\u628a m \u7f16\u7801\u6210\u7eaf\u8017\u65f6\uff0c**\u8f93\u51fa\u4e00\u4e2a\u5b57\u8282\u90fd\u4e0d\u78b0**\u3002
        //   \u26a0\ufe0f [v536] \u90a3\u6bb5\u53ea\u7b97\u4e86 mw \u5374**\u4ece\u672a\u5199\u8fc7 tiling->spin** \u21d2 v940 \u91cc\u662f\u6b7b\u7801\u3002
        //   \u8bc1\u636e\uff1ac3 \u5b9e\u6d4b 69.754 us\uff1b\u82e5 spin=2\uff08m\u22481280 \u21d2 1280>>9=2\uff09\u672c\u8be5\u591a\u4ed8 2\u00d770=+140 us\u3002
        //   \u672c\u5305\u628a\u5199\u5165\u8865\u4e0a\uff0c\u5e76\u628a\u523b\u5ea6\u4ece 30000 \u6539\u6210 1\uff08\u5185\u6838 L2054\uff09\u3002
        //   M = \u672c\u884c\u552f\u4e00\u5e38\u91cf\uff1a\u7b2c\u4e00\u53d1 1000\u3001\u7b2c\u4e8c\u53d1 2000\u3002
        spin = (uint32_t)(((m > 0 ? m : 0) >> 9) * 1000u);
        tiling->spin = spin;"""
assert ht.count(C) == 1, 'host anchor count = %d' % ht.count(C)
ht = ht.replace(C, D)
hp.write_text(ht, encoding='utf-8', newline='\n')


def rep(tag, p):
    b = p.read_bytes()
    print('%-28s %7d B  %5d lines  CRLF=%d  md5 %s'
          % (tag, len(b), b.count(b'\n'), b.count(b'\r\n'),
             hashlib.md5(b).hexdigest().upper()))


print('=== v1611-mruler ===')
rep('op_kernel/radius.cpp', kp)
rep('op_host/radius.cpp', hp)

# 自检：确认写入存在、刻度已改、且没有残留 30000
kt2 = kp.read_text(encoding='utf-8')
ht2 = hp.read_text(encoding='utf-8')
assert kt2.count('td_.spin) * 1LL') == 1
assert 'td_.spin) * 30000LL' not in kt2
assert ht2.count('tiling->spin = spin;') == 1
assert ht2.count('>> 9) * 1000u') == 1
print('SELF-CHECK OK  (kernel: *1LL, host: tiling->spin written, M=1000)')
