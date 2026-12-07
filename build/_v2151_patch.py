# -*- coding: utf-8 -*-
"""build/_v2151_patch.py —— 从 v2147 的 kernel **生成** v2151 的 kernel（一次性、幂等：每次都从 v2147 重来）。

规则（AGENTS "远端交接硬性规则"）：
  * 只写 `ops/radius/v2151-c6-ub2d-safe/**`（新包）；**只读** `ops/radius/v2147-c6-ub2d/**`。
  * 输出一律 LF（本脚本用二进制写 + 断言 `'\r' not in text`）。
  * 三处改动全部落在 `RadiusC6Ub2DGrid` 函数体内（NOTES.md §3 给了行号）。

用法：python -B build/_v2151_patch.py
"""
import io
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SRC = os.path.join(ROOT, 'ops/radius/v2147-c6-ub2d/op_kernel/radius.cpp')
DST = os.path.join(ROOT, 'ops/radius/v2151-c6-ub2d-safe/op_kernel/radius.cpp')

NEW_HEADER = '''// ======== [v2151 · c6] `RadiusC6Ub2DGrid`：UB **行带索引**（0 SyncAll / 0 GM scratch）========
//   【血统】逐字继承 `ops/radius/v2147-c6-ub2d`（`op_kernel/radius.cpp` md5 `0BC212DAB7164920ED0F6E259F843B83`），
//   再往上 = 父包 `v2136-c2-thin-unlock` 的 c6 现行路 `RadiusUbDirect`（全点 UB 驻留 + **逐查询全扫**）。
//   本臂：查询之前先用「每核一次」的向量化**稳定分带**把点按 y 压成 `gy` 条带，查询只扫
//   `iy-1..iy+1` 这三条带（≈ `3/gy` 的点），再对三条带各自的前 `k` 个命中做 3 路归并。
//
//   定理 1（正确性）：若 `bandH > r`，任何命中都满足 `|y_j - y_i| <= r < bandH`，而带边界间距恰为
//     `bandH` ⇒ 区间 `(y_i - r, y_i + r)` 至多跨过 1 个边界 ⇒ 命中点必落在 `iy-1..iy+1`；
//     三条带内 j 各自升序（稳定压实的性质）⇒ 三路归并取前 `k` = 扫描序（j 升序）的 first-K，
//     与 `RadiusUbDirect` 逐槽同解。距离链与它**逐 op 相同**（`Adds/Mul/Add/CompareScalar(LE)`）。
//   定理 2（收益）：`RadiusUbDirect` 每查询要 `ceil(n/512)` 个 512-lane 块（n=8192 ⇒ 16 块 = 32768 lane）；
//     本臂每查询 3 个块、每块 ≈ `min(n/gy, SQ)` lane，代价是约 170 cycle/查询的 **固定**开销
//     （带定位 + 每查询 1 次 V→S + 3 路归并 + 2k 次标量存回）⇒ 只有 `n >= 2048` 才划算。
//
//   🔴 v2151 只改三处（逐行行号见 NOTES.md §3；`[UNVERIFIED]` = 本机无 NPU，只有语义门）：
//     (a) **`And<uint8_t>` → `ReinterpretCast<uint16_t>` + `And<uint16_t>`**：A2/A3 的 `And` 官方只保证
//         `int16_t`/`uint16_t`，`uint8_t` 有**编译不过**的风险（NOTES §7 有原文；`v2142-c4-break` 同形）。
//         位与与元素宽度无关 ⇒ 与旧式**逐字节等价**；calCount 由 `lim8 >> 3` 改成 `lim8 >> 4`（= 字节数 / 2）。
//     (b) **`gy` 不再写死 `GYM`**：旧版 `n = 4096` 被「最大带 <= 3 倍均值」健康闸整臂拒掉（NOTES §5.1，
//         `st=5`）；现在 `gy` 是初值，健康闸不过就**折半重算**（64→32→16→8，最多 3 折）。
//     (c) `n` 入口闸 3072 → 2048：判题 c6 是 `n < 8192`，2048 档要被矩阵覆盖到（NOTES §5.2 反证判据）。
//   闸门全部**在写 GM 之前**返回 ⇒ 任何不匹配的形状既不写错也不变慢（fail-closed）。
'''

MK_OLD = '''    LocalTensor<uint32_t> mkHiU = mkHi.template ReinterpretCast<uint32_t>();
'''
MK_NEW = '''    LocalTensor<uint32_t> mkHiU = mkHi.template ReinterpretCast<uint32_t>();
    //   🔴 [v2151 · 改 1] `And` 在 Atlas A2/A3 上**官方只保证 `int16_t` / `uint16_t`**（NOTES.md §7 逐字原文）：
    //     `And<uint8_t>` 属于"文档没保证"的用法 ⇒ 有编译不过的风险（NOTES §3 的 CANN 报错面）。
    //     这里拿**同一块 1024 B 掩码**的 uint16 视图做位与：位与与元素宽度无关 ⇒ 与旧式**逐字节等价**；
    //     calCount 由「字节数」变成「元素数 = 字节数 / 2」：`lim8 >> 3` ⇒ `lim8 >> 4`。
    //     `lim8` 恒为 512 的倍数（`alN % 512 == 0`、`lim = min(alN - done, 4096)`、`done += lim8`）
    //     ⇒ `lim8 / 16` 恒为 32 的倍数 ⇒ 满足「calCount 按 32 B 取整」；两侧基址 `uMK`(0) / `uMK+512`
    //     也都是 32 B 对齐。`mkHi`/`mkLo` 各 512 B = 256 个 uint16 ⇒ 视图不越界。
    LocalTensor<uint16_t> mkHi16 = mkHi.template ReinterpretCast<uint16_t>();
    LocalTensor<uint16_t> mkLo16 = mkLo.template ReinterpretCast<uint16_t>();
'''

N_OLD = '    if (n < 3072 || n > 8192) { return false; }   // 定理 2：n 小则每查询固定开销压不过全扫\n'
N_NEW = '    if (n < 2048 || n > 8192) { return false; }   // 定理 2：n 小则每查询固定开销压不过全扫\n'

BBOX_OLD = '''    //   ===== ③ y 的 bbox（33 次 UB 标量读，一次性）→ 带数 `gy` + 阈值表 =====
    float ylo = 0.0f;
    float yhi = 0.0f;
    {
        ylo = c1.GetValue(0u);
        yhi = ylo;
        for (int32_t t = 0; t < 32; ++t) {
            const int64_t idx = (n * (int64_t)t) / 32;
'''
BBOX_NEW = '''    //   ===== ③ y 的 bbox（65 次 UB 标量读，一次性）→ 带数 `gy` + 阈值表 =====
    //   🔴 [v2151 · 改 2 的配套] 采样 33 → 65 条：`UB 标量读 7.4 cycle` × 32 ≈ 237 cycle，**一次性/核**，
    //     判题 c6 量级 `nq ≈ 546` 时摊到 0.4 cycle/查询。采样越密 ⇒ 采样 bbox 越接近真 bbox ⇒
    //     两条**边带**吃到的「bbox 外溢出」越少 ⇒ 带更匀、健康闸更容易过（n=8192 的 `mx` 536 → 253）。
    //     正确性与采样数**无关**：采样 bbox ⊂ 真 bbox ⇒ `bandH` 只会偏小（定理 1 的余量只会更保守），
    //     而两条边带是无界区间 ⇒ 覆盖恒完整。采样只影响**均衡**，不影响语义。
    float ylo = 0.0f;
    float yhi = 0.0f;
    {
        ylo = c1.GetValue(0u);
        yhi = ylo;
        for (int32_t t = 0; t < 64; ++t) {
            const int64_t idx = (n * (int64_t)t) / 64;
'''

SEG_A = '    const float spanY = yhi - ylo;\n'
SEG_B = '    LocalTensor<int32_t> hitJ (TPosition::VECCALC, uHIT,  (uint32_t)(3 * SQ));\n'
I4 = '    //   ===== ④ 稳定分带'
I5 = '    //   ===== ⑤ 健康闸'

AND_OLD = '''                        And(mkHi, mkHi, mkLo, (int32_t)(lim8 >> 3));   // uint8 掩码按**字节**与
'''
AND_NEW = '''                        // uint8 掩码按**字节**与 ⇒ [v2151 · 改 1] 改走 uint16 视图按**元素**与
                        //   （calCount = 字节数/2 = lim8/16；上面已证它恒为 32 的倍数）
                        And(mkHi16, mkHi16, mkLo16, (int32_t)(lim8 >> 4));
'''

SENT_OLD = '''        const int32_t SENT = (int32_t)(alN * 4u);
'''
SENT_NEW = '''        const int32_t SENT = (int32_t)(alN * 4u);
        //   🔴 [v2151 · 改 1 的防线] `And<uint16_t>` 的 calCount 必须按 32 B 取整 ⇒ 要求 `alN`（从而每个
        //     `lim8`）是 512 的倍数。这是构造性成立的（`alN = ceil(n/512)*512`），留一行零开销的断言式
        //     闸，防止将来有人改 `alN` 的取整方式而悄悄破坏对齐（违反 ⇒ 真机 507035，本机全绿）。
        if ((alN & 511u) != 0u) { return false; }
'''

HEAD = '''    const float spanY = yhi - ylo;
    if (!(spanY > 0.0f)) { return false; }        // 全部点同一个 y ⇒ 分带无意义（父臂更合适）

    //   ===== ③a 初值 `gy`（🔴 [v2151 · 改 2] 不再写死 `GYM`）=====
    //   旧版把 `gy` 写死成 `GYM(=64)`，只在 `spanY/rSafe < 64` 时才收缩 ⇒ `n = 4096` 这类点更稀的形状
    //   在 ⑤ 的健康闸被**整臂拒掉**（NOTES §5.1 的 `st=5`）。现在 `gy` 只是**初值**：⑤ 不过就折半重算
    //   （64→32→16→8，最多 3 折），每折都重算阈值表 / 带宽 / 摊销闸 / 健康闸。
    const float rSafe = a.r * 1.02f;              // 定理 1 的余量：bandH 必须**严格** > r
    int32_t gy = GYM;
    {
        const float gs = spanY / rSafe;
        if (gs < (float)GYM) { gy = (int32_t)gs; }
        const int64_t capN = (n >> 7);            // 与 `n/128` 同值：4096 ⇒ 32、6144 ⇒ 48、8192 ⇒ 64
        if ((int64_t)gy > capN) { gy = (int32_t)capN; }
        if (gy > GYM) { gy = GYM; }
        if (gy < 8) { return false; }             // 点太少/太密（span < 8.16r）⇒ 剪枝没有意义
    }

    float   thrA[GYM];
    int32_t bsA[GYM];
    int32_t bcA[GYM];

    bool    armOK   = false;
    int64_t costAcc = 0;                          // 折半重算会**重复花**建表 lane ⇒ 摊销闸按累计记
    for (int32_t att = 0; att < 4; ++att) {
        if (gy < 8) { break; }
        const float bandH = spanY / (float)gy;
        if (!(bandH > rSafe)) { break; }          // 折半只会让 bandH 变大 ⇒ 这里是兜底，不参与剪枝

'''

GATE = '''        //   ===== ③b 摊销闸（**收尾新增**）：建表每带要扫全量 ⇒ 代价 `3 × gy × n` 条 lane，
        //   每查询只省 `n - 3·min(n/gy, SQ)` 条 lane ⇒ 只有每核查询数 `nq` 够大才划算。
        //   比值 4 ≈ `距离链 lane / 分带 lane` 的单价比（0.64 / 0.156，AGENTS §0.1）——`[UNVERIFIED]` 模型数，
        //   反证判据见 NOTES.md §5；闸只依赖 `(n, m, k, bn)`（各核同值）⇒ 不会造成核间分歧。
        //   🔴 [v2151 · 改 2] 折半重算会把建表 lane **再花一遍** ⇒ 这里按 `costAcc` 累计，不许只算单次。
        {
            const int64_t scan3 = 3 * (int64_t)((n / (int64_t)gy) < (int64_t)SQ ? (n / (int64_t)gy) : (int64_t)SQ);
            const int64_t saved = nq * (n - scan3) * 4;
            const int64_t cost  = (int64_t)gy * 3 * n;
            if (saved <= costAcc + cost) { break; }
            costAcc += cost;
        }

        //   阈值表**每次尝试都要重建**（`gy` 变了阈值就变了）；`bcA` 由 ④ 逐带覆盖写，这里先清零。
        //   `thrA[gy-1]` 不用（末带是 +inf 侧的无界区间），保持 0 与旧版逐字节同义。
        for (int32_t b = 0; b < gy; ++b) { thrA[b] = 0.0f; bsA[b] = 0; bcA[b] = 0; }
        for (int32_t b = 0; b + 1 < gy; ++b) { thrA[b] = ylo + bandH * (float)(b + 1); }

'''

G5 = '''        //   ===== ⑤ 健康闸（**在写 GM 之前**，fail-closed）=====
        //   🔴 [v2151 · 改 2] 旧版只有一条 `mx * gy > 3n ⇒ return false`：它在 `n = 4096` 上**必拒**
        //     （`326 × 64 = 20864 > 12288`，NOTES §5.1 记的 `st=5`）。现在拆成两条：
        //     (i) 压缩闸 —— 最坏一条查询要扫的 lane `w3`（`iy-1..iy+1` 三条带之和，每带按 `SQ` 截断）
        //         必须 `5 · w3 <= n`，即**任何一条查询都至少省 80%**（用户判据）。折半只会让带更胖
        //         ⇒ 它**不参与折半**，直接放弃（fail-closed 回父臂）。
        //     (ii) 分布闸 —— 最大带 <= 3 倍均值（旧判据**原样保留**，一个字没改）⇒ 不过就**折半重算**，
        //         这才是"修 2"的正体：`gy` 越小 RHS `3n/gy` 越大、而 `mx` 增长更慢 ⇒ 折下去必过。
        {
            int32_t mx = 0;
            int32_t w3 = 0;
            for (int32_t b = 0; b < gy; ++b) {
                int32_t w = (bcA[b] < SQ) ? bcA[b] : SQ;
                if (b > 0) { w += ((bcA[b - 1] < SQ) ? bcA[b - 1] : SQ); }
                if (b + 1 < gy) { w += ((bcA[b + 1] < SQ) ? bcA[b + 1] : SQ); }
                if (w > w3) { w3 = w; }
                if (bcA[b] > mx) { mx = bcA[b]; }
            }
            if ((int64_t)w3 * 5 > (int64_t)n) { break; }
            if ((int64_t)mx * (int64_t)gy > (int64_t)3 * n) {
                if (gy <= 8) { break; }
                gy = (gy > 16) ? (gy >> 1) : 8;
                continue;
            }
            armOK = true;
            break;
        }
    }
    if (!armOK) { return false; }

'''

TAIL_NOTE = '''
'''


def rep1(s, old, new, tag):
    c = s.count(old)
    if c != 1:
        raise SystemExit('锚点 %s 出现 %d 次（要求 1）' % (tag, c))
    return s.replace(old, new)


def main():
    src = io.open(SRC, 'rb').read()
    if src.count(b'\r'):
        raise SystemExit('v2147 源里居然有 CR，先查')
    t = src.decode('utf-8')
    md5_old = __import__('hashlib').md5(src).hexdigest().upper()
    print('src   %s\n      %d B  md5 %s' % (SRC, len(src), md5_old))
    if md5_old != '0BC212DAB7164920ED0F6E259F843B83':
        raise SystemExit('v2147 kernel md5 与 NOTES 记的不一致：%s' % md5_old)

    # ---- 改 1 的声明（在 UB 布局之后、① 之前）----
    t = rep1(t, MK_OLD, MK_NEW, 'mkHiU 声明')

    # ---- 改 3：n 入口闸 ----
    t = rep1(t, N_OLD, N_NEW, 'n 入口闸')

    # ---- 改 2 的配套：bbox 采样 33 → 65 ----
    t = rep1(t, BBOX_OLD, BBOX_NEW, 'bbox 采样')

    # ---- 函数头注释 ----
    ih = t.index('// ======== [v2147 · c6 唯一变量]')
    it = t.index('template <int DD, bool FP16>\n__aicore__ inline bool RadiusC6Ub2DGrid')
    t = t[:ih] + NEW_HEADER + t[it:]

    # ---- 改 1 + 改 2 的主体：③a / ③b / ④ / ⑤ ----
    a = t.index(SEG_A)
    b = t.index(SEG_B)
    region = t[a:b]
    if region.count(I4) != 1 or region.count(I5) != 1:
        raise SystemExit('④/⑤ 段锚点不唯一')
    i4 = region.index(I4)
    i5 = region.index(I5)
    chunk = region[i4:i5]
    if 'And(mkHi, mkHi, mkLo' not in chunk:
        raise SystemExit('④ 段里没找到 And 行')
    chunk = rep1(chunk, AND_OLD, AND_NEW, 'And 行')
    chunk = rep1(chunk, SENT_OLD, SENT_NEW, 'SENT 行')
    # ④ 整段缩进 4 格（搬进 for 循环体内），其余字节逐字不动
    chunk_ind = ''.join(('    ' + ln if ln.strip() else ln) for ln in
                        [x + '\n' for x in chunk.split('\n')[:-1]])
    if not chunk_ind.rstrip().endswith('}'):
        raise SystemExit('④ 段缩进后收尾不是 }')
    new_region = HEAD + GATE + chunk_ind + G5
    t = t[:a] + new_region + t[b:]

    if '\r' in t:
        raise SystemExit('output 里出现 CR')
    out = t.encode('utf-8')
    io.open(DST, 'wb').write(out)
    print('dst   %s\n      %d B  (+%d)  CRLF=%d' % (DST, len(out), len(out) - len(src), out.count(b'\r\n')))
    print('OK')


if __name__ == '__main__':
    main()
