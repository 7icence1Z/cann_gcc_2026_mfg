# -*- coding: utf-8 -*-
"""v2238-cellfill：**自适应格边长** —— 把单格池长填到 `nmax` 的 76%，减少"每格固定成本 × 格数"。

血统 = `v2221-s4pack-c4dma`（唯一变量 = 阶段 2 的格边长 `cs`）。
依据 = `probe7.py` 在 c5 判题形状上的实测扫描表（见 `build/v2230_s4/GAP_C5_C4.md` §3 / LOG `_grid.log`）：
  K=1.00 → 1 686 格 / 池均 811 / `qn==1` 格 295 / 池 DMA 40 542 道
  K=1.20 → 1 030 格 / 池均 1 310 / `qn==1` 格  36 / 池 DMA 24 192 道 / 单格最大 1 728 = `nmax`（**零溢出**）
  K≥1.26 → 单格最大破 `nmax`(1 728) ⇒ 268 格整格掉出 `spOK` 快路 ⇒ **不可取**
语义：`cs` 只增 ⇒ 仍 `cs ≥ r`；±1 环带覆盖 2·cs ≥ 2r 不变 ⇒ 逐字节等价。
"""
import io
import os
import shutil

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2221-s4pack-c4dma')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2238-cellfill')

ANCHOR = """        if (!(span > 0.0f) || gg <= 2) { bad = true; }
    }
    if (DD == 2) { gn[2] = 1; cs[2] = 1.0f; iv[2] = 1.0f; }"""

PATCH = """        if (!(span > 0.0f) || gg <= 2) { bad = true; }
    }
    // ===== [v2238] 自适应格边长：把单格池长填到 `nmax` 的 76%，压"每格固定成本 × 格数" =====
    //   [PROBE] `probe7`（c5 判据形状 n=57344 / m=5120 / D=3 / 40 核，全核合并计数）：
    //     K=1.00 → 1 686 格、池均 811、`qn==1` 格 295、池 DMA 40 542 道
    //     K=1.10 → 1 331 格、池均 1 024、`qn==1` 格 113、池 DMA 31 695 道
    //     K=1.20 → 1 030 格、池均 1 310、`qn==1` 格  36、池 DMA 24 192 道（单格最大 1 728 = `nmax`，**零溢出**）
    //     K=1.26 → 268 格单格池长破 `nmax=1728` ⇒ 整格掉出 `spOK` 快路 ⇒ **不可取**
    //   语义：`cs` 只增 ⇒ 仍 `cs ≥ r`；±1 环带覆盖范围 2·cs ≥ 2r 不变；逐点 `d² ≤ r²` 过滤照旧 ⇒ **逐字节等价**。
    //   三条硬门：① 单维格数 ≥ 3（保持环带结构）② 总格数 ≥ 320（负载均衡：≥ 8 格/核）
    //             ③ 估计池长 `3^D·n/cells ≤ 0.76·nmax`（防单格掉出快路）
    {
        const int64_t nAl = (DD == 2) ? 9 : 27;
        const int64_t bud = (int64_t)((float)RadiusCsrUB<DD>::nmax * 0.76f);
        float kBest = 1.0f;
        for (int32_t it = 1; it <= 12; ++it) {
            const float kk = 1.0f + 0.10f * (float)it;
            int32_t cc = 1; bool okAll = true;
            for (int32_t d = 0; d < DD; ++d) {
                const float c2 = cs[d] * kk;
                const float g2 = (gmx[d] - gmn[d]) / c2;
                int32_t gg = (int32_t)g2;
                if ((float)gg < g2) { ++gg; }
                if (gg > G) { gg = G; }
                if (gg < 1) { gg = 1; }
                if (gg < 3) { okAll = false; }
                cc *= gg;
            }
            if ((!okAll) || (cc < 320)) { break; }
            if (nAl * (int64_t)a.n / (int64_t)cc > bud) { break; }
            kBest = kk;
        }
        if (kBest > 1.0f) {
            for (int32_t d = 0; d < DD; ++d) {
                cs[d] *= kBest;
                iv[d] = 1.0f / cs[d];
                const float g2 = (gmx[d] - gmn[d]) * iv[d];
                int32_t gg = (int32_t)g2;
                if ((float)gg < g2) { ++gg; }
                if (gg > G) { gg = G; }
                if (gg < 1) { gg = 1; }
                gn[d] = gg;
            }
        }
    }
    if (DD == 2) { gn[2] = 1; cs[2] = 1.0f; iv[2] = 1.0f; }"""


def main():
    if os.path.isdir(DST):
        shutil.rmtree(DST)
    shutil.copytree(SRC, DST)
    kp = os.path.join(DST, 'op_kernel', 'radius.cpp')
    t = io.open(kp, encoding='utf-8', newline='').read()
    assert t.count(ANCHOR) == 1, '锚点命中 %d' % t.count(ANCHOR)
    t = t.replace(ANCHOR, PATCH, 1)
    io.open(kp, 'w', encoding='utf-8', newline='\n').write(t)
    print('CRLF =', t.count('\r\n'))
    print('noinline =', t.count('__attribute__((noinline))'))
    tot = 0
    for dp, _, fs in os.walk(DST):
        for g in fs:
            if g == 'NOTES.md':
                continue
            n = os.path.getsize(os.path.join(dp, g))
            tot += n
            print('  %-28s %7d' % (os.path.relpath(os.path.join(dp, g), DST), n))
    print('4 文件合计 =', tot, ' 余量 =', 390000 - tot)


if __name__ == '__main__':
    main()
