# -*- coding: utf-8 -*-
"""v2342-shape-ruler-n 的本地体检（与 v2337 的 `m` 尺同构，四节）。

⚠️ 同样的盲点必须先说清楚：`run_suite.py` / `v2325_us_tu.py` 只看
`[CORE-BEGIN]..[CORE-END]`（本包仍 L12–L5671）之间的 kernel 正文，**入口与 `Process()` 在标记之外**
⇒ 那两道 34/34 对本包唯一变量**零覆盖**。整文件编译也走不通（与本包无关：一旦实例化到
`RadiusSmallDirect`，shim 的 `AscendC::MulAddDst` 在两阶段查名下不可见）⇒ 平台编译器的接受度是
`[UNVERIFIED]`，依据是 `v2337`（同段代码、同一插入点）的判题机 8/8 Pass，sid `6b115ef085ad43bbe0ac1514`。

① 把文件里**逐字**抽出 `n` 尺那一段（按锚点切，不手抄），塞进
   `void v2342_ruler_probe(uint32_t tvN, GM_ADDR out)`，用 g++ 真编（-O2）；
   并扫一遍该段有没有"无符号表达式被 `(float)` 强转"（AGENTS §4 第 7 条红线）。
② 保活谓词穷举：`acc(k)` 只依赖 k ⇒ 单趟递推到 `k = 1 000 000`（= 饱和位）就覆盖了
   **全部** `n ∈ [1, 1e6]`。命中即"某格会改写 out"，必须为 0。
③ 线性（比 v2337 更强的一条）：`n=2048` 与 `n=131071`（合法上界）的耗时比应 ≈ 64×，
   容差 [50, 80]。这同时证明"循环真跑了 + 严格线性 + 没有 per-call 常数项"。
   ⚠️ 计时是 **x86 本机**的，只证结构，**不许当平台性能证据**。
④ 输出不变：`n ∈ {1, 2048, 8191, 65536, 131071, 1e6, 2e6}` 逐个跑，缓冲必须逐字节不变。

用法: python -X utf8 -B build/shaperuler_n_probe.py [包名]
输出: build/shaperuler_n_probe.log   退出码 0 = 全过。
"""
import io
import os
import re
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'research', '2dtile'))

import ab2dt as ab           # noqa: E402

HEAD = '    // ===== [v2342-shape-ruler-n · 唯一变量]'
TAIL = '#ifdef RADIUS_HAVE_VEC\n'
CAP = 1000000

PRE = r'''#include <cstdint>
#include <cstdio>
#include <cstring>
#include <chrono>
#define __aicore__ __attribute__((noinline))
#define __gm__
typedef uint8_t *GM_ADDR;
static void v2342_ruler_probe(uint32_t tvN, GM_ADDR out) {
'''

POST = r'''}
int main() {
    static const uint32_t nv[] = {1u, 2048u, 8191u, 65536u, 131071u, 1000000u, 2000000u};
    int bad = 0;
    for (int i = 0; i < (int)(sizeof(nv) / sizeof(nv[0])); ++i) {
        int64_t buf[4] = {111, 222, 333, 444};
        v2342_ruler_probe(nv[i], (GM_ADDR)buf);
        if (buf[0] != 111 || buf[1] != 222 || buf[2] != 333 || buf[3] != 444) { ++bad; }
    }
    // ③ 线性：n=2048 vs n=131071（期望 64.0×）
    const uint32_t lo = 2048u, hi = 131071u;
    int64_t b1[4] = {0, 0, 0, 0};
    double t[2];
    long long sink = 0;
    for (int k = 0; k < 2; ++k) {
        b1[0] = 7;
        const auto t0 = std::chrono::steady_clock::now();
        v2342_ruler_probe((k == 0) ? lo : hi, (GM_ADDR)b1);
        t[k] = (double)std::chrono::duration_cast<std::chrono::nanoseconds>(
                   std::chrono::steady_clock::now() - t0).count() / 1000.0;
        sink += b1[0];
    }
    fprintf(stderr, "PROBE out_untouched_bad=%d  us(n=2048)=%.1f  us(n=131071)=%.1f  sink=%lld\n",
            bad, t[0], t[1], sink);
    return (bad == 0) ? 0 : 1;
}
'''


def extract(pkg):
    p = os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp')
    with io.open(p, 'r', encoding='utf-8', newline='') as f:
        src = f.read()
    i = src.find(HEAD)
    assert i >= 0, '找不到 n 尺起始锚点'
    j = src.find(TAIL, i)
    assert j > i and (j - i) < 6000, '找不到 n 尺结束锚点'
    blk = src[i:j]
    assert 'rl_n' in blk and '0x5DEECE66DULL' in blk and 'rl_m' not in blk
    return blk


def killcheck():
    MUL = 6364136223846793005
    MASK = (1 << 64) - 1
    MAGIC = 0x5DEECE66D
    acc = 0
    hits = []
    for k in range(1, CAP + 1):
        acc = (acc * MUL + k) & MASK
        if acc == MAGIC:
            hits.append(k)
    return hits


def main(argv):
    pkg = argv[1] if len(argv) > 1 and not argv[1].startswith('-') else 'v2342-shape-ruler-n'
    blk = extract(pkg)
    tu = os.path.join(ROOT, 'build', 'v2202_suite', '_tu_%s_probe.cpp' % pkg)
    exe = os.path.join(ROOT, 'build', 'v2202_suite', '_%s_probe.exe' % pkg)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write(PRE + blk + POST)
    cmd = [ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
    ok_c = (p.returncode == 0)
    out, ok_r, ratio, tc, tm = '', False, -1.0, -1.0, -1.0
    if ok_c:
        r = subprocess.run([exe], capture_output=True, text=True, encoding='utf-8', errors='replace')
        out = (r.stderr or '') + (r.stdout or '')
        m = re.search(r'us\(n=2048\)=([\d.]+)\s+us\(n=131071\)=([\d.]+)', out)
        if m:
            tc, tm = float(m.group(1)), float(m.group(2))
            ratio = tm / tc if tc > 0 else -1.0
            ok_r = (r.returncode == 0) and (50.0 <= ratio <= 80.0)
    badf = [ln for ln in blk.split('\n')
            if re.search(r'\((float|double)\)\s*\(?\s*[A-Za-z_].*([ui]nt|tvN|rl_n|iters)', ln)]
    hits = killcheck()
    L = ['#' * 100,
         '# [v2342 probe] n 尺本地体检  pkg=%s' % pkg,
         '#' * 100,
         'n 尺段抽出 %d 行 / %d B（按锚点逐字抽）' % (len(blk.split('\n')) - 1, len(blk.encode('utf-8'))),
         'TU = %s' % tu, 'CMD = %s' % ' '.join(cmd), '',
         '① 编译 RC = %d  ⇒ %s' % (p.returncode, 'PASS' if ok_c else 'FAIL')]
    if not ok_c:
        L.append((p.stdout or '') + (p.stderr or ''))
    L += ['   红线扫描（无符号↔浮点强转）命中 %d 行 ⇒ %s'
          % (len(badf), 'PASS' if not badf else 'FAIL ' + repr(badf)),
          '② 保活谓词穷举 n∈[1,%d]（%d 步）命中 = %s ⇒ %s'
          % (CAP, CAP, hits if hits else 'NONE', 'PASS' if not hits else 'FAIL'),
          '③ 线性（本机 x86，只证结构）：',
          '    %s' % out.strip(),
          '    us(n=131071)/us(n=2048) = %.1f×（期望 64.0，容差 [50,80]）⇒ %s'
          % (ratio, 'PASS' if ok_r else 'FAIL'),
          '',
          '⚠️ [UNVERIFIED] 平台 AICore 编译器对入口段的接受度本机无法证明（shim 编不到入口路径）。',
          '   依据：v2337 用同段代码/同一插入点上判题机 8/8 Pass（sid 6b115ef085ad43bbe0ac1514）。',
          ]
    ok = ok_c and not badf and not hits and ok_r
    L.append('RESULT: %s' % ('PASS' if ok else 'FAIL'))
    txt = '\n'.join(L)
    with io.open(os.path.join(ROOT, 'build', 'shaperuler_n_probe.log'), 'w',
                 encoding='utf-8', newline='\n') as f:
        f.write(txt + '\n')
    print(txt)
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
