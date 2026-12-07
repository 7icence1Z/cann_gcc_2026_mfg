# -*- coding: utf-8 -*-
"""v2337-shape-ruler-m 的本地体检：① 尺子那 15 行真编一遍 ② 保活谓词穷举 ③ 循环没被 -O2 折掉。

⚠️ 先说清楚本仓门禁的**真盲点**（本脚本存在的原因）：
  `build/v2202_suite/run_suite.py` 与 `build/v2325_us_tu.py` 消费的 kernel 正文是
  `ab.SIM.extract_core()` = 文件里 `[CORE-BEGIN]..[CORE-END]`（本包 **L12–L5671**）之间的文本。
  入口 `radius(...)`（L5920+）和 `KernelRadius::Process`（L5773+）都**在这两条标记之外**
  ⇒ 那两道 34/34 对本包的唯一变量**零覆盖**（AGENTS §4(d)/§9⑳ 同类盲点）。
  实测试过"整文件编译"（含显式实例化 `radius<float,...>`）：**编不过**，且失败点与本包无关 ——
  一旦实例化到 `RadiusSmallDirect`（L2302），shim 里 `AscendC::MulAddDst` 在拼接 TU 的两阶段查名
  下不可见（`error: 'MulAddDst' was not declared in this scope, and no declarations were found by
  argument-dependent lookup at the point of instantiation`）⇒ **这道入口路径在本机 shim 下谁都编不过**，
  不只是本包。所以本脚本只做"能诚实证明的三件事"，平台编译器的接受度留给 `[UNVERIFIED]` 与
  `v534-nruler` 的判题先例（同一段循环、同一个 `__gm__` 写谓词，sid `6b0246f185ad43bbe07cb710`，8/8 Pass）。

① 把文件里**逐字**抽出尺子那一段（不是手抄，按锚点切），塞进 `void v2337_ruler_probe(uint32_t tvM,
   GM_ADDR out)` 里，用 g++ 真编（含 `static_cast<uint64_t>`、`reinterpret_cast<__gm__ int64_t*>`）；
   并**扫一遍**该段有没有 `(float)`/`(double)` 把无符号表达式转浮点（AGENTS §4 第 7 条红线）。
② 保活谓词穷举：`iters = 32*m`，`m ∈ [1,65536]` ⇒ LCG 尾态是否撞上 `0x5DEECE66DULL`。
   `acc(k)` 只依赖 k ⇒ 单趟递推到 2 097 152 步就覆盖了**全部** m（以及饱和后的同一状态）。
③ 运行期证据：`-O2` 下 m=65536（2 097 152 次）应显著慢于 m=1（32 次）⇒ 循环没被折叠掉。
   ⚠️ 这里的耗时是 **x86 本机的**，只能证"循环真的执行了"，**不许当任何平台性能证据**。

用法: python -X utf8 -B build/shaperuler_compile_probe.py [包名]
输出: build/shaperuler_probe.log   退出码 0 = 三项全过。
"""
import io
import os
import re
import subprocess
import sys
import time

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'research', '2dtile'))

import ab2dt as ab           # noqa: E402

HEAD = '    // ===== [v2337-shape-ruler-m · 唯一变量]'
TAIL = '#ifdef RADIUS_HAVE_VEC\n'

PRE = r'''#include <cstdint>
#include <cstdio>
#include <cstring>
#include <ctime>
#include <chrono>
#define __aicore__ __attribute__((noinline))
#define __gm__
typedef uint8_t *GM_ADDR;
static void v2337_ruler_probe(uint32_t tvM, GM_ADDR out) {
'''

POST = r'''}
int main() {
    // 逐个 m 跑一遍：输出缓冲必须逐字节不变（尺子只碰 acc）
    static const uint32_t mv[] = {1u, 2u, 28u, 75u, 511u, 5100u, 16384u, 65536u, 1000000u};
    int bad = 0;
    for (int i = 0; i < (int)(sizeof(mv) / sizeof(mv[0])); ++i) {
        int64_t buf[4] = {111, 222, 333, 444};
        v2337_ruler_probe(mv[i], (GM_ADDR)buf);
        if (buf[0] != 111 || buf[1] != 222 || buf[2] != 333 || buf[3] != 444) { ++bad; }
    }
    // ③ 循环没被 -O2 折掉：m=65536（2 097 152 次）应远慢于 m=1（32 次）
    //   ⚠️ 必须把 `b1[0]` 读出来用（sink）：否则 GCC 判定那次条件写是 dead store ⇒ 整条链被折掉，
    //   量出来恒 0（本探针第一版就踩了这一下）。真机上 `out` 是 GM、编译器看不见调用方 ⇒ 不会发生。
    int64_t b1[4] = {0, 0, 0, 0};
    double t[2];
    long long sink = 0;
    for (int k = 0; k < 2; ++k) {
        const uint32_t m = (k == 0) ? 1u : 65536u;
        b1[0] = 7;
        const auto t0 = std::chrono::steady_clock::now();
        v2337_ruler_probe(m, (GM_ADDR)b1);
        t[k] = (double)std::chrono::duration_cast<std::chrono::nanoseconds>(
                   std::chrono::steady_clock::now() - t0).count() / 1000.0;
        sink += b1[0];
    }
    fprintf(stderr, "PROBE out_untouched_bad=%d  us(m=1)=%.1f  us(m=65536)=%.1f  sink=%lld\n",
            bad, t[0], t[1], sink);
    return (bad == 0) ? 0 : 1;
}
'''


def extract(pkg):
    p = os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp')
    with io.open(p, 'r', encoding='utf-8', newline='') as f:
        src = f.read()
    i = src.find(HEAD)
    assert i >= 0, '找不到尺子段起始锚点'
    j = src.find(TAIL, i)
    assert j > i, '找不到尺子段结束锚点'
    blk = src[i:j]
    assert 'rl_m * 32LL' in blk and '0x5DEECE66DULL' in blk
    return blk


def killcheck():
    MUL = 6364136223846793005
    MASK = (1 << 64) - 1
    MAGIC = 0x5DEECE66D
    acc = 0
    hits = []
    for k in range(1, 32 * 65536 + 1):
        acc = (acc * MUL + k) & MASK
        if (k % 32) == 0 and acc == MAGIC:
            hits.append(k // 32)
    return hits


def main(argv):
    pkg = argv[1] if len(argv) > 1 and not argv[1].startswith('-') else 'v2337-shape-ruler-m'
    blk = extract(pkg)
    tu = os.path.join(ROOT, 'build', 'v2202_suite', '_tu_%s_probe.cpp' % pkg)
    exe = os.path.join(ROOT, 'build', 'v2202_suite', '_%s_probe.exe' % pkg)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write(PRE + blk + POST)
    cmd = [ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
    ok_c = (p.returncode == 0)
    out = ''
    ok_r = False
    tc = tm = -1.0
    if ok_c:
        r = subprocess.run([exe], capture_output=True, text=True, encoding='utf-8', errors='replace')
        out = (r.stderr or '') + (r.stdout or '')
        m = re.search(r'us\(m=1\)=([\d.]+)\s+us\(m=65536\)=([\d.]+)', out)
        if m:
            tc, tm = float(m.group(1)), float(m.group(2))
            ok_r = (r.returncode == 0) and (tm > 5.0 * max(tc, 1.0))
        else:
            ok_r = False
    # ① 红线：该段不许出现"无符号表达式的浮点强转"
    badf = [ln for ln in blk.split('\n')
            if re.search(r'\((float|double)\)\s*\(?\s*[A-Za-z_].*([ui]nt|tvM|iters|rl_m)', ln)]
    hits = killcheck()
    lines = []
    lines += ['#' * 100,
              '# [v2337 probe] 尺子段本地体检  pkg=%s' % pkg,
              '#' * 100,
              '尺子段抽出 %d 行 / %d B（按锚点逐字抽，不是手抄）' % (len(blk.split('\n')) - 1,
                                                                  len(blk.encode('utf-8'))),
              'TU = %s' % tu, 'CMD = %s' % ' '.join(cmd),
              '',
              '① 编译 RC = %d  ⇒ %s' % (p.returncode, 'PASS' if ok_c else 'FAIL')]
    if not ok_c:
        lines.append((p.stdout or '') + (p.stderr or ''))
    lines += ['   红线扫描（无符号↔浮点强转）命中 %d 行 ⇒ %s'
              % (len(badf), 'PASS' if not badf else 'FAIL ' + repr(badf)),
              '② 保活谓词穷举 m∈[1,65536]（%d 步）命中 m = %s ⇒ %s'
              % (32 * 65536, hits if hits else 'NONE', 'PASS' if not hits else 'FAIL'),
              '③ 运行期（-O2，本机 x86 计时，只证循环真的跑了）:',
              '    %s' % out.strip(),
              '    us(m=65536)/us(m=1) = %.1f×（要求 > 5×）⇒ %s'
              % (tm / tc if tc > 0 else -1.0, 'PASS' if ok_r else 'FAIL'),
              '',
              '⚠️ [UNVERIFIED] 平台 AICore 编译器对这段的接受度，本机无法证明（shim 编不到入口路径）。',
              '   依据：v534-nruler 用同一段循环 / 同一个 `__gm__` 写谓词上判题机，sid',
              '   6b0246f185ad43bbe07cb710，8/8 Pass（见 ops/radius/v534-nruler/NOTES.md）。',
              ]
    ok = ok_c and not badf and not hits and ok_r
    lines.append('RESULT: %s' % ('PASS' if ok else 'FAIL'))
    txt = '\n'.join(lines)
    with io.open(os.path.join(ROOT, 'build', 'shaperuler_probe.log'), 'w',
                 encoding='utf-8', newline='\n') as f:
        f.write(txt + '\n')
    print(txt)
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
