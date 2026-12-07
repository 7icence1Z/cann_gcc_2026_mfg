# -*- coding: utf-8 -*-
"""v2268-c2rev-c4soa 的补丁器（幂等）：v2267-c4-soa 的整目录 + v2266-c2-revert 的**唯一一行**改动。

用法（每次重建都先整目录重拷再跑，别手改）：
    python -X utf8 -B build/v2268_pack/apply_2268.py            # 写
    python -X utf8 -B build/v2268_pack/apply_2268.py --check    # 只查不写

唯一变量：`RadiusSmallDirect` 里的 `segA`（base L2309 / 本包同号）常量化为 false，
并把 `gate322` 补一次 `(void)` 引用防 -Wunused —— 与 `ops/radius/v2266-c2-revert` 逐字同源（注释更短）。
其余一律不动：v2267 的 A1–A7 八个区间原样继承，host / 两个头文件与底盘逐字节相同。
"""
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PKG = os.path.join(ROOT, 'ops', 'radius', 'v2268-c2rev-c4soa')
KER = os.path.join(PKG, 'op_kernel', 'radius.cpp')
NSRC = os.path.join(ROOT, 'build', 'v2268_pack', 'NOTES_2268.md')

ANCHOR = '    const bool segA = a.seg && (a.bx > 1) && (a.by > 0) && (DD == 2) && (!FP16) && (kk < 64) && (!gate322);'

# 与 v2266-c2-revert L2309-2310 语义逐字同源，只把注释压短（4 文件体积只剩 ~1.2 KB 余量）
REPL = (
    '    const bool segA = false;   // [v2268 = v2266 v2267] v2136 夺路由致 c2 +0.45 us ⇒ 关掉，c2 退回 RadiusRunSegVec\n'
    '    (void)gate322;             // gate322 原本只被 segA 消费；保留一次引用，防 -Wunused'
)


def patch(text, old, new, tag):
    n = text.count(old)
    assert n == 1, '%s: anchor count = %d (expected 1)\n%r' % (tag, n, old)
    return text.replace(old, new)


def main():
    write = '--check' not in sys.argv
    raw = io.open(KER, encoding='utf-8', newline='').read()
    assert '\r' not in raw, 'CR 出现在底盘里'
    out = patch(raw, ANCHOR, REPL, 'C2REV')
    # 复查：segA 只应剩这一处赋值，gate322 的 (void) 恰一处
    assert out.count('const bool segA = false;') == 1
    assert out.count('(void)gate322;') == 1
    assert out.count('\r') == 0
    print('%s: %d B -> %d B (%+d)' % ('patched' if write else 'check  ', len(raw), len(out),
                                      len(out.encode('utf-8')) - len(raw.encode('utf-8'))))
    if not write:
        return 0
    with io.open(KER, 'w', encoding='utf-8', newline='\n') as f:
        f.write(out)
    back = io.open(KER, encoding='utf-8', newline='').read()
    assert back == out, '回读不一致'
    assert '\r' not in back, 'CR count = %d' % back.count('\r')
    print('written, CR count = 0')
    if os.path.exists(NSRC):
        t = io.open(NSRC, encoding='utf-8', newline='').read()
        assert '\r' not in t
        with io.open(os.path.join(PKG, 'NOTES.md'), 'w', encoding='utf-8', newline='\n') as f:
            f.write(t)
        print('NOTES.md <- %s (%d B)' % (os.path.basename(NSRC), len(t.encode('utf-8'))))
    return 0


if __name__ == '__main__':
    sys.exit(main())
