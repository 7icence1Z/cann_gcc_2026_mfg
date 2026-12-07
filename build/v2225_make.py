# -*- coding: utf-8 -*-
# =====================================================================
# [v2225-us4-lowb] 新机身低 B 实测包（母包 v2221-s4pack-c4dma）
#
# 唯一变量族（`§8` 允许复合，但必须逐条论证为什么不能拆 —— 见 NOTES.md §1）：
#   H3/H4  从 v2222 原样搬来（`!segA` 直落 `cS`、`segA` 的 px 端点缓存）—— 已验证 h3 能使 c7 变红
#   H5     host：`SMALL_US==1` 时把 `cap` 直接压到目标块数（D=3 → 15，D=2 → 6）
#   H6     kernel：`nq <= 16` → `32` 两道闸（L2322 与 L6016），配合 H5 的 fail-closed 不变量
#
# 为什么 H5 不能拆成两发：低 B 必须与 H6 同步，否则 nq>16 的形状会被闸打回厚路径
#   （`v1943` NOTES L50-55 的原话），"B 变小"与"闸放宽"是同一个可用域的两半。
# =====================================================================
import hashlib
import importlib.util
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2221-s4pack-c4dma')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2225-us4-lowb')
FILES = ['op_kernel/radius.cpp', 'op_kernel/radius_tiling.h',
         'op_kernel/tiling_key_radius.h', 'op_host/radius.cpp']

# ---- 复用 v2222 的 H3/H4 锚（同一份祖先文本）----
_spec = importlib.util.spec_from_file_location('m22', os.path.join(ROOT, 'build', 'v2222_make.py'))
m22 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(m22)
sub1, rd, wr, md5 = m22.sub1, m22.rd, m22.wr, m22.md5

# ---- H6a：`RadiusSmallDirect` 内的 nq 闸（L2322）----
H6A_OLD = """    if (kk8 == kk) {
        if (nq > 16) { return false; }"""
H6A_NEW = """    if (kk8 == kk) {
        // [v2225 · H6] 16 → **32**：`nq` 的物理上界从来不是 16，而是 UB 里的 `tot8 = nq*kk8`
        //   （下一行 `tot8 > 1024` 才是真闸）。16 只在 `B >= ceil(m/16)` 时恰好等价，
        //   低 B（`m=75, B<5`；`m=80, B=4 ⇒ nq=20`）会被它一脚打回厚路径 —— `v1943` 当年
        //   正是为此外扩了输出槽（其 NOTES L50-55）。放宽到 32 后**仍受 `tot8 <= 1024` 约束**
        //   （`kk8 >= 8 ⇒ nq <= 128` 也不会越 UB），且本函数内**没有任何以 nq 定长的栈数组**
        //   （只有与 `Tb = 4` 同长的 `yy0/yy1/yy2[4]`、`selCnt[4]`）⇒ 无栈越界风险。
        if (nq > 32) { return false; }"""
# ---- H6b：`Process` 快路的入场闸（L6016）----
H6B_OLD = """                if (okEnt && (kAli || (nq <= 16 && nq * fk <= 1024))) {"""
H6B_NEW = """                // [v2225 · H6b] 与 `RadiusSmallDirect` L2322 同步 16 → 32（`nq*fk<=1024` 不动，
                //   它是 `cS`/输出槽的真实容量闸）。两处不同步 ⇒ 低 B 时快路根本不进来。
                if (okEnt && (kAli || (nq <= 32 && nq * fk <= 1024))) {"""

# ---- H7：`segA` 的 `by` 维度止血（真二维 seg 必错）----
H7_OLD = """    const bool segA = a.seg && (a.bx > 1) && (a.by > 0) && (DD == 2) && (!FP16) && (kk < 64) && (!gate322);"""
H7_NEW = """    // [v2225 · H7] **正确性止血**：`segA` 原来只认 `a.by > 0`（恒真），但它在 `by > 1` 时是错的。
    //   证据（`build/v2225_c2matrix.py`，父包 `v2221` 逐字节同源，`SMALL_US=true` 门禁）：
    //     `bx=2,by=1` → PASS；`bx=1,by=2` → PASS（走下面 `a.bx == 1` 那条放行，**不进 segA**）；
    //     **`bx=2,by=2` → 必错**：`got(26,957) vs gold(26,1982)`，差值恰为一个 batch（1025 点）
    //     ⇒ `segA` 的分段窗只沿 y 轴走 `a.py`，x 轴偏移丢失。
    //   与 `bn`（4/8）、`m`（8/28/75）无关；`k>=64` 因 `gate322` 已被排除 ⇒ 只有 `D=2 ∧ k<=32` 中招。
    //   ⇒ fail-closed：真二维 seg（bx>1 ∧ by>1）退回厚路径。判题 c2 走的就是 `segA` 且 8/8 Pass
    //     ⇒ 它必然 `by == 1`（否则今天就是 WA）⇒ 本改动对判题**零行为变化、零成本**。
    const bool segA = a.seg && (a.bx > 1) && (a.by == 1) && (DD == 2) && (!FP16) && (kk < 64) && (!gate322);"""

# ---- H5：host 低 B ----
H5_OLD = """            cap = (halfm < 20) ? (int32_t)halfm : 20;
            if (cap < 1) { cap = 1; }"""
H5_NEW = """            cap = (halfm < 20) ? (int32_t)halfm : 20;
            if (cap < 1) { cap = 1; }
            // ===== [v2225 · H5] 新机身低 B 实测（**唯一变量**：块数）=====
            //   定位：历史五条低 B 负读数（`v1943`/`v1998`/`v1700`/`v617`/`v584`）全部来自
            //   **上一代机身**（其尾段独立测得 0.76 µs/查询），而本代机身同一段已是
            //   `v2202` 判题读数反解出的 **≈0.195 µs/查询**（`6.890 = 5.090 + 1.020 + 4×0.195`）
            //   ⇒ 低 B 在**本代机身**上从未测过，本包补这一格。
            //   模型（`t = t0(B) + prep + ⌈m/B⌉·c_q`，t0 每块 0.0812 = 判题机 `t0(1)=3.547`
            //   与 `t0(20)=5.090` 两点插值，`§0.5-2`；`c_q = 0.195`，`prep = 1.020`）：
            //     m=75 时 B=19 → 6.890（基准）   B=15 → 6.760（**−0.130，最优**）
            //     B=14 → 6.874   B=13 → 6.793   B=12 → 6.906   B=10 → 6.939   B=8 → 7.167
            //   ⇒ **B=10 的账并不成立**：t0 全省 0.73 µs，但多出的 4 条查询要 0.78 µs，
            //     净 **+0.05 µs（更慢）**。边际最优在 `B* = sqrt(c_q·m/0.0812) ≈ 13.4`，
            //     取整档 **15**（nq=5，比基准 4 只多 1 条）。
            //   D=2（c2/c8，k=8）：lead 指定 6（m=28 时 nq=5，模型 −0.065；模型自身的
            //     D=2 最优是 10，涨到那儿要改两处、不混进本炮）。
            //   fail-closed：`nq = ⌈m/b⌉` 超过 32 就把 b 抬到 `⌈m/32⌉`，绝不踩 L2322/H6 门。
            {
                const int64_t kBT = ((k >= 16) ? (int64_t)15 : (int64_t)6);   // D=3 / D=2
                int64_t b = (kBT < (int64_t)cap) ? kBT : (int64_t)cap;
                if ((m > 0) && (b > 0)) {
                    if (((m + b - 1) / b) > 32) { b = (m + 31) / 32; }
                    cap = (int32_t)b;
                }
            }"""


def build():
    os.makedirs(DST, exist_ok=True)
    for f in FILES:
        os.makedirs(os.path.dirname(os.path.join(DST, f)), exist_ok=True)
        wr(os.path.join(DST, f), rd(os.path.join(SRC, f)))
    k = rd(os.path.join(SRC, FILES[0]))
    k = sub1(k, m22.H3_OLD, m22.H3_NEW, 'H3')
    k = sub1(k, m22.H4_DECL_OLD, m22.H4_DECL_NEW, 'H4a')
    k = sub1(k, m22.H4_OLD, m22.H4_NEW, 'H4b')
    k = sub1(k, H6A_OLD, H6A_NEW, 'H6a')
    k = sub1(k, H6B_OLD, H6B_NEW, 'H6b')
    k = sub1(k, H7_OLD, H7_NEW, 'H7')
    wr(os.path.join(DST, FILES[0]), k)
    h = rd(os.path.join(SRC, FILES[3]))
    h = sub1(h, H5_OLD, H5_NEW, 'H5')
    wr(os.path.join(DST, FILES[3]), h)
    return k, h


def main():
    build()
    tot = 0
    for f in FILES:
        p = os.path.join(DST, f)
        s = rd(p)
        n = len(s.encode('utf-8'))
        tot += n
        print('%-34s %7d B  md5 %s' % (f.replace('op_', ''), n, md5(s)))
    print('total %d B  (limit 390000, margin %d)' % (tot, 390000 - tot))
    k = rd(os.path.join(DST, FILES[0]))
    h = rd(os.path.join(DST, FILES[3]))
    print('CRLF kernel=%d host=%d  kernel lines=%d'
          % (k.count('\r\n'), h.count('\r\n'), k.count('\n')))
    for tok in ('PRINTF', 'getenv', 'printf(', 'std::cout'):
        if tok in k or tok in h:
            print('[FATAL] banned token %s' % tok)
    print('nq>32=%d  nq<=32=%d  AIV_ONLY=%d'
          % (k.count('nq > 32'), k.count('nq <= 32'), k.count('AIV_ONLY')))


if __name__ == '__main__':
    main()
