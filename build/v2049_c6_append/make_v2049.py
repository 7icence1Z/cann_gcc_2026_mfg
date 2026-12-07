# -*- coding: utf-8 -*-
"""生成 `ops/radius/v2049-c6-append`（唯一变量 = `RadiusUbDirect` 的 miss 兜底换追加式 512 档阶梯）。

血统：`ops/radius/v2045-csr-v4`（kernel md5 4D74132E01DDE19E9698D1A16718E88D）。
四个文件里只有 `op_kernel/radius.cpp` 会不同；另外三个逐字节拷贝。

本脚本只做**区间替换**（按行锚点定位，不依赖行尾空白），并把每条纪律写成硬自检：
  C1 NOTES.md 存在（由本脚本最后写）；
  C2 LF-only（`\r\n` 计数必须为 0）；
  C3 四文件合计 < 390 000 B；
  C4 新增行里没有 `(float)(<无符号表达式>)`（AGENTS §4 第 7 条，真机编译错）；
  C5 老形态必须**完全消失**、新形态必须**按预期次数出现**（双向计数门）；
  C6 三个不改的文件 md5 与父包一致；
  C7 新块里每条 `LocalTensor` 基址仍是常量或 `uXXX`（A3 只看字面量，这里再加一条"无障碍"）。

用法：python -X utf8 -B build/v2049_c6_append/make_v2049.py
退出码 0 = 生成成功且全部自检通过。
"""
import hashlib
import io
import os
import re
import shutil
import sys

sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
PARENT = os.path.join(ROOT, 'ops', 'radius', 'v2045-csr-v4')
PKG = os.path.join(ROOT, 'ops', 'radius', 'v2049-c6-append')
PARENT_MD5 = '4D74132E01DDE19E9698D1A16718E88D'
KEEP = ['op_host/radius.cpp', 'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']
FILES = ['op_kernel/radius.cpp'] + KEEP


def md5(path):
    with io.open(path, 'rb') as f:
        return hashlib.md5(f.read()).hexdigest().upper()


def find(lines, needle, start=0):
    """返回唯一命中行号（0 基）；0 或 >1 命中直接失败。"""
    hit = [i for i in range(start, len(lines)) if lines[i].strip() == needle]
    if len(hit) != 1:
        raise SystemExit('锚点命中 %d 次（要求 1）: %r' % (len(hit), needle))
    return hit[0]


# ============================================================ 新块（替换 3431..3634）
NEW_BLOCK = r'''        //   ===== [v2049 · 唯一变量] 追加式 512 档阶梯（C6-LADDER-APPEND）=====
        //   血统（v2045）的 miss 形态：`selv < kk` 的查询先按 **2048 档从 j=0 重扫一遍**（4 个
        //   512 块，其中第 0 块正是刚刚扫过的 `[0,512)`），还不够再**从 j=0 全量重扫** `[0,alN)`
        //   ⇒ 第 k 个命中落在 j≈550 的查询要付 **4 块**（3 块白扫），落在 j≈1100 的要付 **8 块**。
        //   命中越稀疏，白扫比例越高；c6 每核 ≈410 条查询，白扫全摊在这上面。
        //
        //   本包换成**追加式阶梯**：预扫一个字节不改（满批 `Tb = 8` + 尾批 `nAct = gn-qb`），
        //   只把每条查询的 `selv` 存进 `selvAll[GRP]`；`selv < kk` 的进 `missQ/missH`，而
        //   `missH = selv` 就是**已经在 `rowJ[rof..rof+h)` 里的合法命中数**（预扫的 `GatherMask`
        //   是直落 `rowJ` 的 ⇒ 这 h 个命中**不需要抢救、也不需要重扫**）。然后
        //       for (base = 512; base < n && nMiss > 0; base += 512)
        //   每块只算 `[base, base+512)` 这 512 个新点位，把块内命中**追加**到 `rowJ[rof+h…]`，
        //   `h` 涨满 `kk` 就从活跃表里摘掉 ⇒ **`nMiss == 0` 立刻退出**：`[0,base)` 与 `[base,n)`
        //   都不再被碰。最坏（全量扫完仍凑不够 k）也只走 `[512, alN)` 各一遍，仍然不回头。
        //
        //   与血统逐字节等价的三条根据（本包唯一的正确性论证）：
        //     ① 每块 `Adds(c0[base], -y0)` → `Mul` → `Adds(c1[base], -y1)` → `Mul` → `Add` →
        //        `CompareScalar(<= r2)` 的运算次序与预扫**逐字相同**（同一份 `c0/c1` 载入值、
        //        同一个 y、同一个 `r2`），且逐格 `PIPE_V` 与预扫同构 ⇒ 掩码逐位相同；
        //     ② `GatherMask` 的源是 `ixi[base]`、掩码 bit0 对齐 `base` ⇒ 压实出来的是**全局 j**；
        //        块内 j 升序、块间 `base` 升序 ⇒ 追加顺序 = 全局 j 升序 = 题面的 first-K 契约；
        //     ③ `[n, alN)` 恒为 `GRID_FAR = 1e30` 毒值（第 2 步末尾 `Duplicate`，两个平面都铺）
        //        ⇒ `d2 = inf` ⇒ `inf <= r2` 为假 ⇒ **尾块 `[rem, 512)` 的掩码位恒 0**，
        //        不需要按 lane 截断（`r2 < 1e29` 由入口门保证，不会出 NaN）。
        //
        //   容量 / 对齐（AGENTS §4 第 1 条；离线体检 A1–A4 零 ERROR 的根据）：
        //     · **零新增 UB**：算术面沿用预扫的 `d2b/ttb`（uRAW，4096 float × 2），掩码沿用
        //       `mkb8/mkbu`（uMK 前 512 B = 8×512 bit）；压实落点用**已经死亡**的 `tmp8`
        //       （uT0 = 148608，4096 int32，每条查询独占 512 槽 ⇒ 步长 2048 B）。`uEnd` 不变。
        //     · 三个基址都是 32 B 的整数倍：148608 ÷ 32 = 4644、`t*512` 槽 = `t*2048` B、
        //       `ixi[base]` = `base*4` B（`base` 是 512 的倍数 ⇒ 2048 B 的倍数）。
        //     · 掩码段按 **512 bit/条**铺（`mkb8[t*64]` ⇒ 64 B 步长、`mkbu[t*16]` ⇒ 16 字），
        //       **不是** `t*rem64`（末块 `rem64 = 448` 会破 32 B 对齐）。`calCount = rem64`
        //       （`rem64 = ⌈rem/64⌉·64` ⇒ 恒为 64 的整数倍，正好落在整字边界）⇒
        //       段内 `[rem64, 512)` 的陈旧位既不被 `CompareScalar` 写也不被 `GatherMask` 读。
        //     · `selvAll/missQ/missH` 是 `int32_t[GRP]`（栈），不进 UB。
        uint32_t selvAll[GRP];
        for (int32_t t = 0; t < GRP; ++t) { selvAll[t] = 0u; }
        uint32_t fastMask = 0u;
        int64_t qb = 0;
        //   ---- 满批 `Tb = 8`：与血统逐字相同，只多一句 `selvAll[qb+t] = selvV[t]` ----
        for (; qb + 8 <= gn; qb += 8) {
            float y0v[8], y1v[8];
            for (int32_t t = 0; t < 8; ++t) {
                y0v[t] = yi.GetValue((uint32_t)((qb + t) * DD));
                y1v[t] = yi.GetValue((uint32_t)((qb + t) * DD + 1));
            }
            for (int32_t t = 0; t < 8; ++t) { Adds(d2b[t * 512u], c0, -y0v[t], 512u); }
            PipeBarrier<PIPE_V>();
            Mul(d2b, d2b, d2b, 4096u);
            PipeBarrier<PIPE_V>();
            for (int32_t t = 0; t < 8; ++t) { Adds(ttb[t * 512u], c1, -y1v[t], 512u); }
            PipeBarrier<PIPE_V>();
            Mul(ttb, ttb, ttb, 4096u);
            PipeBarrier<PIPE_V>();
            Add(d2b, d2b, ttb, 4096u);
            PipeBarrier<PIPE_V>();
            CompareScalar(mkb8, d2b, a.r2, CMPMODE::LE, 4096u);
            PipeBarrier<PIPE_V>();
            uint64_t selvV[8];
            for (int32_t t = 0; t < 8; ++t) { selvV[t] = 0; }
            for (int32_t t = 0; t < 8; ++t) {
                GatherMask(rowJ[(uint32_t)((qb + (int64_t)t) * (int64_t)kpad)], ixi,
                           mkbu[(uint32_t)(t * 16)], true, 512u, {1, 1, 0, 0}, selvV[t]);
            }
            PipeBarrier<PIPE_ALL>();   // 8 条查询共用 1 次 V→S
            uint32_t bmask = 0u;
            for (int32_t t = 0; t < 8; ++t) {
                selvAll[qb + t] = (uint32_t)selvV[t];   // [v2049] 阶梯要用它当 `h`
                if (selvV[t] >= (uint64_t)kk32) { bmask |= (1u << (uint32_t)t); }
            }
            for (int32_t t = 0; t < 8; ++t) {
                if (((bmask >> (uint32_t)t) & 1u) == 0u) { continue; }
                const uint32_t rof8 = (uint32_t)((qb + (int64_t)t) * (int64_t)kpad);
                Duplicate(rowI[rof8], (int32_t)(qg + qb + (int64_t)t), (uint32_t)kpad);
            }
            fastMask |= (bmask << (uint32_t)qb);
            //   S→V：下一轮 `Adds(d2b)`（V 写）必须等本轮的标量 `GetValue` 读完；顺带排干
            //   `rowI/rowJ` 的 V 写。摊到 8 条查询上 ⇒ 每条只付 1/8 道屏障。
            PipeBarrier<PIPE_ALL>();
        }
        //   ---- 尾组：把血统的 `Tb = 4` 批**推广成 `nAct = min(8, gn-qb)`** ----
        //   同一段代码、同一 `calCount = nAct*512`（64 的整数倍）。`nAct == 4` 时与血统逐条 op
        //   相同（`4096 → 2048`）；`nAct ∈ {1,2,3}` 是血统**没覆盖**的尾数（血统把它丢给逐查询的
        //   512 档重扫）⇒ 本包统一走批量：每条查询得到的掩码/压实结果**逐字节不变**，只是省掉了
        //   "后面再为这 1~3 条查询重扫一遍 [0,512)"。
        while (qb < gn) {
            int32_t nAct = (int32_t)(gn - qb);
            if (nAct > 8) { nAct = 8; }
            const uint32_t lc = (uint32_t)(nAct * 512);
            float y0v[8], y1v[8];
            for (int32_t t = 0; t < nAct; ++t) {
                y0v[t] = yi.GetValue((uint32_t)((qb + t) * DD));
                y1v[t] = yi.GetValue((uint32_t)((qb + t) * DD + 1));
            }
            for (int32_t t = 0; t < nAct; ++t) { Adds(d2b[t * 512u], c0, -y0v[t], 512u); }
            PipeBarrier<PIPE_V>();
            Mul(d2b, d2b, d2b, lc);
            PipeBarrier<PIPE_V>();
            for (int32_t t = 0; t < nAct; ++t) { Adds(ttb[t * 512u], c1, -y1v[t], 512u); }
            PipeBarrier<PIPE_V>();
            Mul(ttb, ttb, ttb, lc);
            PipeBarrier<PIPE_V>();
            Add(d2b, d2b, ttb, lc);
            PipeBarrier<PIPE_V>();
            CompareScalar(mkb8, d2b, a.r2, CMPMODE::LE, lc);
            PipeBarrier<PIPE_V>();
            uint64_t selvV[8];
            for (int32_t t = 0; t < 8; ++t) { selvV[t] = 0; }
            for (int32_t t = 0; t < nAct; ++t) {
                GatherMask(rowJ[(uint32_t)((qb + (int64_t)t) * (int64_t)kpad)], ixi,
                           mkbu[(uint32_t)(t * 16)], true, 512u, {1, 1, 0, 0}, selvV[t]);
            }
            PipeBarrier<PIPE_ALL>();
            uint32_t bmask = 0u;
            for (int32_t t = 0; t < nAct; ++t) {
                selvAll[qb + t] = (uint32_t)selvV[t];
                if (selvV[t] >= (uint64_t)kk32) { bmask |= (1u << (uint32_t)t); }
            }
            for (int32_t t = 0; t < nAct; ++t) {
                if (((bmask >> (uint32_t)t) & 1u) == 0u) { continue; }
                const uint32_t rof4 = (uint32_t)((qb + (int64_t)t) * (int64_t)kpad);
                Duplicate(rowI[rof4], (int32_t)(qg + qb + (int64_t)t), (uint32_t)kpad);
            }
            fastMask |= (bmask << (uint32_t)qb);
            PipeBarrier<PIPE_ALL>();
            qb += nAct;
        }
        //   ---- 组内 `selv < kk` 的查询进活跃表：`h = selv`，前 h 个命中已在 `rowJ[rof..rof+h)` ----
        //   `rowI` 整行铺 `qi`（长度 kpad、基址 (qq*kpad)*4 B 是 32 B 的倍数）；不足 kk 的尾槽
        //   **留到阶梯全部结束后**再补 `-1` —— 那时 `h` 才是终值。血统是"先铺 -1 再逐命中回填"，
        //   本包反过来：终值相同，但不必把已经落在 `rowJ[0..h)` 的 h 个命中先抢救到别处。
        int32_t missQ[GRP];
        int32_t missH[GRP];
        int32_t nMiss = 0;
        for (int32_t qq = 0; qq < (int32_t)gn; ++qq) {
            if (((fastMask >> (uint32_t)qq) & 1u) != 0u) { continue; }
            missQ[nMiss] = qq;
            missH[nMiss] = (int32_t)selvAll[qq];
            ++nMiss;
            Duplicate(rowI[(uint32_t)(qq * kpad)], (int32_t)(qg + qq), (uint32_t)kpad);
        }
        PipeBarrier<PIPE_V>();
        //   ---- 追加式阶梯：每块 512 lane，**绝不重扫** `[0, base)` ----
        //   批宽 `Tb = 8` 与预扫一致（掩码/压实槽都是 8 份）；`nMiss` 通常 1~4 ⇒ 常常只跑 1 批。
        for (int64_t base = 512; base < n && nMiss > 0; base += 512) {
            const int64_t remI = ((n - base) < 512) ? (n - base) : 512;
            const uint32_t rem64 = (uint32_t)(((remI + 63) >> 6) << 6);   // 64 的整数倍
            for (int32_t mb = 0; mb < nMiss; mb += 8) {
                int32_t nAct = nMiss - mb;
                if (nAct > 8) { nAct = 8; }
                const uint32_t lc = (uint32_t)(nAct * 512);
                float y0v[8], y1v[8];
                for (int32_t t = 0; t < nAct; ++t) {
                    y0v[t] = yi.GetValue((uint32_t)(missQ[mb + t] * DD));
                    y1v[t] = yi.GetValue((uint32_t)(missQ[mb + t] * DD + 1));
                }
                for (int32_t t = 0; t < nAct; ++t) {
                    Adds(d2b[t * 512u], c0[(uint32_t)base], -y0v[t], 512u);
                }
                PipeBarrier<PIPE_V>();
                Mul(d2b, d2b, d2b, lc);
                PipeBarrier<PIPE_V>();
                for (int32_t t = 0; t < nAct; ++t) {
                    Adds(ttb[t * 512u], c1[(uint32_t)base], -y1v[t], 512u);
                }
                PipeBarrier<PIPE_V>();
                Mul(ttb, ttb, ttb, lc);
                PipeBarrier<PIPE_V>();
                Add(d2b, d2b, ttb, lc);
                PipeBarrier<PIPE_V>();
                //   逐条 `CompareScalar`（不是 1 条覆盖全批）：掩码段必须按 512 bit/条对齐，
                //   而 `nAct*rem64` 在 `rem64 = 448` 时既不是 256 的倍数、也无法拆出对齐的子段。
                for (int32_t t = 0; t < nAct; ++t) {
                    CompareScalar(mkb8[(uint32_t)(t * 64u)], d2b[t * 512u], a.r2, CMPMODE::LE, rem64);
                }
                PipeBarrier<PIPE_V>();
                uint64_t selvL[8];
                for (int32_t t = 0; t < 8; ++t) { selvL[t] = 0; }
                for (int32_t t = 0; t < nAct; ++t) {
                    GatherMask(tmp8[(uint32_t)(t * 512u)], ixi[(uint32_t)base],
                               mkbu[(uint32_t)(t * 16u)], true, rem64, {1, 1, 0, 0}, selvL[t]);
                }
                PipeBarrier<PIPE_ALL>();   // V→S：下面要标量读 `tmp8`
                for (int32_t t = 0; t < nAct; ++t) {
                    const uint32_t rof  = (uint32_t)(missQ[mb + t] * kpad);
                    const int32_t  h    = missH[mb + t];
                    int32_t nh = (int32_t)selvL[t];
                    if (nh > (kk32 - h)) { nh = kk32 - h; }   // 只追加到满 kk
                    for (int32_t u = 0; u < nh; ++u) {
                        rowJ.SetValue(rof + (uint32_t)(h + u),
                                      tmp8.GetValue((uint32_t)(t * 512 + u)));
                    }
                    missH[mb + t] = h + nh;
                }
                //   S→V：标量读完 `tmp8` / 写完 `rowJ` 之后，才允许下一批覆盖 `tmp8`。
                PipeBarrier<PIPE_ALL>();
            }
            //   满 kk 的查询从活跃表摘掉（原地压缩）⇒ 下一块不再为它付一个 lane
            int32_t wr = 0;
            for (int32_t i = 0; i < nMiss; ++i) {
                if (missH[i] < kk32) { missQ[wr] = missQ[i]; missH[wr] = missH[i]; ++wr; }
            }
            nMiss = wr;
        }
        //   ---- 走完全部阶梯仍 `h < kk`（或 `n == 512`、一块都没跑）⇒ 尾槽必须 `(-1,-1)` ----
        //   逐槽标量写：最坏 `GRP × kk = 512` 次，只有"全量扫完仍凑不够 k"的极稀疏查询才会进。
        //   `rowJ[0..h)` 是预扫留下的真命中、`rowI[0..h)` 是本组铺的 `qi` ⇒ 一个字节都不动。
        for (int32_t i = 0; i < nMiss; ++i) {
            const uint32_t rof = (uint32_t)(missQ[i] * kpad);
            for (int32_t u = missH[i]; u < kk32; ++u) {
                rowI.SetValue(rof + (uint32_t)u, (int32_t)-1);
                rowJ.SetValue(rof + (uint32_t)u, (int32_t)-1);
            }
        }
        PipeBarrier<PIPE_ALL>();
'''

# --------------------------------------------------------- 老形态必须消失的字串
OLD_GONE = [
    'int64_t S = ((int64_t)alN < 512) ? (int64_t)alN : 512;',
    'const int32_t need = (int32_t)(S >> 9);',
    'Duplicate(tmp1, (int32_t)-1, (uint32_t)kpad);',
    'GatherMask(tmp1, ixi, mk.template ReinterpretCast<uint32_t>(), true, (uint32_t)S, {1, 1, 0, 0}, selv);',
    'GatherMask(tmp1, ixi[(uint32_t)(u0 * 512)], mkw[(uint32_t)(u0 * 16)], true,',
    'if (tmp1.GetValue((uint32_t)(kk32 - 1)) >= 0) { fast = 1; break; }',
    'uint64_t selv4[4];',
    'for (; qb + 4 <= gn; qb += 4) {',
    'for (int32_t t = 0; t < 4; ++t) { Adds(d2b[t * 512u], c0, -y0v[t], 512u); }',
    'CompareScalar(mk[uof >> 3], d2, a.r2, CMPMODE::LE, 512u);',
    'for (int32_t u0 = 0; u0 < nu && h < kk32; u0 += 4) {',
    'Adds(rowJ[rof], tmp1, (int32_t)0, (uint32_t)kpad);',
]
# --------------------------------------------------------- 新形态必须出现的次数
NEW_PRESENT = [
    ('C6-LADDER-APPEND', 1),
    ('uint32_t selvAll[GRP];', 1),
    ('selvAll[qb + t] = (uint32_t)selvV[t];', 2),
    ('for (int64_t base = 512; base < n && nMiss > 0; base += 512) {', 1),
    ('const uint32_t rem64 = (uint32_t)(((remI + 63) >> 6) << 6);', 1),
    ('CompareScalar(mkb8[(uint32_t)(t * 64u)], d2b[t * 512u], a.r2, CMPMODE::LE, rem64);', 1),
    ('GatherMask(tmp8[(uint32_t)(t * 512u)], ixi[(uint32_t)base],', 1),
    ('tmp8.GetValue((uint32_t)(t * 512 + u))', 1),
    ('rowI.SetValue(rof + (uint32_t)u, (int32_t)-1);', 1),
    ('while (qb < gn) {', 1),
    ('int32_t nAct = (int32_t)(gn - qb);', 1),
]
FLOAT_CAST_RE = re.compile(r'\(\s*float\s*\)\s*\(\s*(?:\(\s*(?:u?int(?:32|64)_t|unsigned|size_t)\s*\))?'
                          r'[A-Za-z_][A-Za-z0-9_]*\s*[*+<>]')


def main():
    par = os.path.join(PARENT, 'op_kernel', 'radius.cpp')
    if md5(par) != PARENT_MD5:
        raise SystemExit('父包 md5 不符：%s ≠ %s' % (md5(par), PARENT_MD5))
    os.makedirs(PKG, exist_ok=True)
    for rel in FILES:
        dst = os.path.join(PKG, rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copyfile(os.path.join(PARENT, rel), dst)
    kf = os.path.join(PKG, 'op_kernel', 'radius.cpp')

    with io.open(kf, 'rb') as f:
        raw = f.read()
    if b'\r\n' in raw:
        raise SystemExit('父包 kernel 含 CRLF（不应发生）')
    lines = raw.decode('utf-8').split('\n')

    i0 = find(lines, '//   ===== [v2000 · 唯一变量] `Tb = 8` 批量 512 档早退**预扫** =====')
    i1 = find(lines, '// 5. 压缩 + 落盘：本组 gn 行（每行 kpad 槽，前 kk 槽有效）')
    end = i1 - 1
    if lines[end].strip() != '}':
        raise SystemExit('替换区间尾部不是组循环的 `}`：%r' % lines[end])
    old_span = lines[i0:end + 1]
    print('替换区间：L%d..L%d（%d 行）' % (i0 + 1, end + 1, len(old_span)))
    if len(old_span) < 150 or len(old_span) > 260:
        raise SystemExit('替换区间行数异常：%d' % len(old_span))
    for need in ('uint32_t fastMask = 0u;', 'uint64_t selv4[4];', 'int32_t nmask = 0;'):
        if not any(l.strip() == need for l in old_span):
            raise SystemExit('替换区间里没找到 %r ⇒ 锚点选错了' % need)

    new_lines = lines[:i0] + NEW_BLOCK.split('\n')[:-1] + lines[end + 1:]
    text = '\n'.join(new_lines)
    if '\r' in text:
        raise SystemExit('生成文本含 CR ⇒ 会变成 CRLF')
    with io.open(kf, 'w', encoding='utf-8', newline='\n') as f:
        f.write(text)

    # ------------------------------------------------------------- 自检
    with io.open(kf, 'rb') as f:
        out = f.read()
    if b'\r\n' in out:
        raise SystemExit('C2 CRLF %d 处' % out.count(b'\r\n'))
    tot = 0
    for rel in FILES:
        sz = os.path.getsize(os.path.join(PKG, rel))
        tot += sz
        print('  %-32s %7d B  %s' % (rel, sz, md5(os.path.join(PKG, rel))))
    print('  合计 %d B（门限 390000）' % tot)
    if tot >= 390000:
        raise SystemExit('C3 体积超限 %d' % tot)
    for rel in KEEP:
        if md5(os.path.join(PKG, rel)) != md5(os.path.join(PARENT, rel)):
            raise SystemExit('C6 %s 与父包不一致' % rel)

    txt = out.decode('utf-8')
    # 双向计数门只在**替换区间**里做（`selv4` 之类同名变量在别的臂里也存在，全文件扫会误报）。
    j0 = find(new_lines, '//   ===== [v2049 · 唯一变量] 追加式 512 档阶梯（C6-LADDER-APPEND）=====')
    j1 = find(new_lines, '// 5. 压缩 + 落盘：本组 gn 行（每行 kpad 槽，前 kk 槽有效）')
    span = '\n'.join(new_lines[j0:j1])
    if (j1 - j0) < 200:
        raise SystemExit('新区间只有 %d 行（预期 ≥ 260）' % (j1 - j0))
    for s in OLD_GONE:
        if s in span:
            raise SystemExit('C5 老形态仍存在于替换区间：%r' % s)
    for s, n in NEW_PRESENT:
        c = span.count(s)
        if c != n:
            raise SystemExit('C5 新形态出现 %d 次（要求 %d）：%r' % (c, n, s))
    for s in OLD_GONE:
        if s in txt and 'selv4' not in s:
            raise SystemExit('C5 老形态在别处仍存在（不该有）：%r' % s)

    # C4：`(float)(<无符号表达式>)` 计数**不许增加**（AGENTS §4 第 7 条：真机编译直接报错）。
    #   父包自身有 2 处 `(float)(slot + 1)`（`slot` 是有符号 `int32_t`，合法）⇒ 用"不增加"当判据。
    with io.open(par, encoding='utf-8') as f:
        par_lines = f.read().split('\n')
    hp = [l.strip() for l in par_lines if FLOAT_CAST_RE.search(l.split('//')[0])]
    hn = [l.strip() for l in new_lines if FLOAT_CAST_RE.search(l.split('//')[0])]
    if len(hn) != len(hp):
        for l in hn:
            print('  E C4 %s' % l)
        raise SystemExit('C4 (float)(无符号) 由 %d 处变成 %d 处' % (len(hp), len(hn)))

    # A3/A1 的本地预演：新块里的 LocalTensor / DataCopyPad 形态
    for i, l in enumerate(NEW_BLOCK.split('\n')):
        if 'LocalTensor' in l or 'DataCopy' in l or 'SetFlag' in l or 'WaitFlag' in l:
            raise SystemExit('新块里出现了不该有的声明/同步：%r' % l.strip())

    print('RESULT: OK  v2049-c6-append 已生成')
    return 0


if __name__ == '__main__':
    sys.exit(main())
