# -*- coding: utf-8 -*-
"""[v1977-cells-t2-d3] 从 v1971-cells-t2 的 kernel 文本精确改写 RadiusCellExactFast。

唯一变量：把 v1971 的「先铺 bp0/bp1/bpI + 逐维 Duplicate(qcB) + Sub」换成
「`Adds(dst[t*al], packed(d), -ys, al)` 直接铺 lane」，并因此
  ① 解掉 `canB` 的 `DD == 2` 硬编码（DD 通用 ⇒ c5 的 D=3 也能进）；
  ② 把 `tt` 上限从 2048 抬到 4096（`Tb = min(4, 4096/al)`）；
  ③ 删掉 4 个额外 alias（bp0/bp1/bpI/qcB），`iT1B` 从 `u.raw[2048]` 挪到 `u.plane(2)`。
UB 布局 / static_assert / 其余函数一字节不动。

用法：python -X utf8 -B build/v1977_c5/mk.py [--check]
"""
import io
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
KER = os.path.join(ROOT, 'ops', 'radius', 'v1977-cells-t2-d3', 'op_kernel', 'radius.cpp')

OLD_HDR = """    // ===== [v1971 · 本包唯一机制变量] T 查询批：把查询维铺满向量宽度 =====
    //   判据来自本仓两条**真机**反证：① `v1938` 把候选长度砍 61%~92%（`al` 大降）却慢 +9%/+12%
    //   ⇒ `RadiusCellExactFast` 的价不在 lane 吞吐上；② `v1961` 去掉逐查询 V→S 只换到 ~0
    //   ⇒ 也不在那条串行链上。剩下唯一与两条都相容的读法：**价 ∝ 每查询的"向量 op 发射轮数"**。
    //   于是把 Tb 条查询塞进一轮 `Tb*al <= 2048` lane 的 op：每查询轮数 ~19 -> ~19/Tb + 常数。
    //   `al >= 1024`（c5 的 1664）⇒ `Tb == 1` ⇒ `canB == false` ⇒ 整个函数退化成父包逐字原样。
    int Tb = 2048 / (al > 0 ? al : 1);
    if (Tb > 4) { Tb = 4; }
    if (Tb < 1) { Tb = 1; }
    const bool canB = (DD == 2) && (used > 0) && (al > 0) && (Tb >= 2) && (nq >= Tb);
    const int tt = Tb * al;                       // <= 2048
    // 批缓冲：全部落在 `DD == 2` 期间已死的区段，**UB 布局一字节不增**
    //   `packed(2)` = [72K,88K) —— 点号恒在 `packed(3)`、坐标只写 `packed(d<DD)` ⇒ DD==2 时从不被写
    //   `plane(2)`  = [32K,40K) —— 同理（`o0tie/o1tie` 在 plane(1) 的 [24K,32K) 死区，不碰这里）
    //   `u.dist`/`u.term`/`u.work` 本来就是这个函数的暂存，改成整批切片使用
    //   `u.raw[2048..)` = `u.dist` 的后半（[112K,120K)），Load 结束即死
    //   `u.term[2048..)` = `u.halves` 的前半（[128K,136K)），`halves` 只在 `RadiusCellLoad` 里用
    //   ⚠️ 自身剔除的暂存**不能**放 `u.work[0..)`：压实槽就在那里（`[0, qb*kk)`），
    //      第二对起会把第一对已压实的槽冲掉（2026-11-29 本地 `bn=40` 对拍抓到的真 bug）
    LocalTensor<float> bp0 = u.packed(2);
    LocalTensor<float> bp1 = u.packed(2)[2048];
    LocalTensor<float> bpI = u.plane(2);
    LocalTensor<float> qcB = u.work[2048];
    LocalTensor<float> wB = u.term[2048];
    LocalTensor<float> dB = u.dist;
    LocalTensor<float> tB = u.term;
    LocalTensor<float> iT1B = u.raw[2048];
    if (canB) {
        // 每组一次：把已压实的候选列表首尾铺 `Tb` 份（`Adds(...,0.0f)` 是逐位恒等拷贝）
        for (int t = 0; t < Tb; ++t) {
            Adds(bp0[t*al], u.packed(0), 0.0f, (uint32_t)used);
            Adds(bp1[t*al], u.packed(1), 0.0f, (uint32_t)used);
            Adds(bpI[t*al], u.packed(3), 0.0f, (uint32_t)used);
        }
        PipeBarrier<PIPE_V>();
    }"""

NEW_HDR = """    // ===== [v1977 · 本包唯一机制变量] 零拷贝 T 查询批：`DD` 通用（c4 的 D=2 ＋ c5 的 D=3）=====
    //   [v1971] 已证 `RadiusCellExactFast` 的价 ∝ **每查询的向量 op 发射轮数**（两条真机反证：
    //   `v1938` 砍 `al` 反而慢、`v1961` 去掉逐查询 V→S 只换到 ~0），并把 `Tb` 条查询铺进同一轮 op
    //   拿到 c4 的 1.54×。但三条实现细节把它锁死在 c4：
    //     ① `canB` 硬编码 `DD == 2`（`bp0/bp1` 借用了 `DD==2` 时死的 `packed(2)`）；
    //     ② `tt <= 2048`（`Tb = 2048/al`）⇒ c5 的 `al = 1664..2048` 直接 `Tb == 1`、`canB == false`；
    //     ③ 「同一轮 op 的 lane 要连续」逼它先把 `packed(0/1/3)` 各铺 `Tb` 份到 `bp0/bp1/bpI`
    //        （每组 `3*Tb` 条 `Adds` 恒等拷贝），再逐维 `Duplicate(qcB) + Sub`。
    //   本包把「铺 lane」这一步整个删掉：`Adds(dst[t*al], u.packed(d), -ys_d, al)` **直接**算 `x_d - y_d`
    //   写进批缓冲的第 `t` 个切片 —— `Sub` 与 `qcB` 一起消失（`Adds` 就是 `Sub` 的标量形态）：
    //     旧：每批 `DD*(Tb + 2) + 1` 条（`Tb` 条 `Duplicate` + 1 条 `Sub` 每维）+ 每组 `3*Tb` 条拷贝
    //     新：每批 `DD*Tb + 2*DD - 1` 条 + 0 条拷贝
    //   ⇒ UB 需求只剩 **2 块 4096-float**（`dist` 作 `dB`、`term` 作 `tB`；`tt = Tb*al <= 4096`），
    //   `Tb = min(4, 4096/al)`：c5 的 `al = 1664..2048` 稳稳 `Tb = 2`，c4 的 `al <= 1024` 也从
    //   `Tb = 2` 升到 `Tb = 4`。**UB 布局一字节未增**（`static_assert` 一个字都没动）。
    //   逐段核过的死区（`RadiusCellExactFast` 全程无人写，见 §UB 表）：
    //     `u.dist` [104K,120K) 4096 float —— 本函数原来的 `d2` 暂存，改成整批切片
    //     `u.term` [120K,128K) 4096 float —— 同上（后半 [128K,136K) 是 `u.halves`，`Load` 结束即死）
    //     `u.plane(2)` [32K,40K) 8192 B —— `iT1B` 的新家（`plane(d)` 只在 `RadiusCellLoad` 与候选建表
    //       循环里写，收尾调用 `ExactFast` 时全部结束；`o0tie/o1tie` 在 `plane(1)`、`i32/o0row/o1row`
    //       在 `plane(0)`，都不碰这里）。`iT1B` 只要 `qb*kk <= 512` lane，8 KiB 绰绰有余。
    //   ⚠️ 压实槽仍在 `u.work[0, qb*kk) <= 512`（`GatherMask` 的逐查询预填防护不变），
    //      ⚠️ 自身剔除的暂存**不能**放 `u.work[0..)`（那会冲掉第一对已压实的槽）。
    int Tb = 4096 / (al > 0 ? al : 1);
    if (Tb > 4) { Tb = 4; }
    if (Tb < 1) { Tb = 1; }
    const bool canB = (used > 0) && (al > 0) && (Tb >= 2) && (nq >= Tb);
    const int tt = Tb * al;                       // <= 4096
    LocalTensor<float> dB = u.dist;
    LocalTensor<float> tB = u.term;
    LocalTensor<float> iT1B = u.plane(2);"""

OLD_D = """                for (int d = 0; d < 2; ++d) {
                    for (int t = 0; t < Tb; ++t) {
                        Duplicate(qcB[t * al], u.ys.GetValue(d * 512 + qa + t), (uint32_t)al);
                    }
                    PipeBarrier<PIPE_V>();
                    auto tgt = d ? tB : dB;
                    Sub(tgt, d ? bp1 : bp0, qcB, (uint32_t)tt);
                    PipeBarrier<PIPE_V>();
                    Mul(tgt, tgt, tgt, (uint32_t)tt);
                    PipeBarrier<PIPE_V>();
                }
                Add(dB, dB, tB, (uint32_t)tt);
                PipeBarrier<PIPE_V>();
                // 自身剔除（`ignSame == 1`）：与父包同一串 `Adds/Mul/Mins/Adds/Muls/Add`，
                //   只是 `Tb` 条查询共用一轮；`(j-i)^2` 的逐位精确性论证与父包逐字相同。
                if (a.ignSame) {
                    for (int t = 0; t < Tb; ++t) {
                        Duplicate(qcB[t * al], -(float)(int32_t)(rowI[qq + t]), (uint32_t)al);
                    }
                    PipeBarrier<PIPE_V>();
                    Add(wB, bpI, qcB, (uint32_t)tt);
                    PipeBarrier<PIPE_V>();
                    Mul(wB, wB, wB, (uint32_t)tt);
                    PipeBarrier<PIPE_V>();
                    Mins(wB, wB, 1.0f, (uint32_t)tt);
                    PipeBarrier<PIPE_V>();
                    Adds(wB, wB, -1.0f, (uint32_t)tt);
                    PipeBarrier<PIPE_V>();
                    Muls(wB, wB, -1.0e30f, (uint32_t)tt);
                    PipeBarrier<PIPE_V>();
                    Add(dB, dB, wB, (uint32_t)tt);
                    PipeBarrier<PIPE_V>();
                }"""

NEW_D = """                // ---- 距离链：`Adds` 直接铺 lane（0 次 `Duplicate`/`Sub`、0 个 `bp*`/`qcB`）----
                //   每维的 `Tb` 条 `Adds` **互相独立**（切片互不重叠、只读 `u.packed(d)`）⇒ 中间不插屏障；
                //   链上只有 `Mul(tgt,tgt,tgt,tt)`（每维）与 `Add(dB,dB,tB,tt)`（d>0）。
                //   lane 数一律 `al`/`tt`（都是 64 的倍数 ⇒ 32 B 对齐，与父包同口径）；
                //   `[used, al)` 的尾 lane 是候选表的填充哨兵/残留，平方后留在批缓冲尾部，
                //   `GatherMask` 只读前 `used` lane ⇒ 不参与压实（与 v1971 的 `used` 拷贝同口径）。
                for (int d = 0; d < DD; ++d) {
                    auto tgt = d ? tB : dB;
                    for (int t = 0; t < Tb; ++t) {
                        Adds(tgt[t * al], u.packed(d), -u.ys.GetValue(d * 512 + qa + t), (uint32_t)al);
                    }
                    PipeBarrier<PIPE_V>();
                    Mul(tgt, tgt, tgt, (uint32_t)tt);
                    PipeBarrier<PIPE_V>();
                    if (d) { Add(dB, dB, tgt, (uint32_t)tt); PipeBarrier<PIPE_V>(); }
                }
                // 自身剔除（`ignSame == 1`）：与父包同一串 `Adds/Mul/Mins/Adds/Muls/Add`，
                //   只是 `Tb` 条查询共用一轮；`(j-i)^2` 的逐位精确性论证与父包逐字相同。
                //   暂存直接借 `tB`：`d` 循环的最后一个 `Add` 之后它就死了（`DD == 1` 时全程没被用过）。
                if (a.ignSame) {
                    for (int t = 0; t < Tb; ++t) {
                        Adds(tB[t * al], u.packed(3), -(float)(int32_t)(rowI[qq + t]), (uint32_t)al);
                    }
                    PipeBarrier<PIPE_V>();
                    Mul(tB, tB, tB, (uint32_t)tt);
                    PipeBarrier<PIPE_V>();
                    Mins(tB, tB, 1.0f, (uint32_t)tt);
                    PipeBarrier<PIPE_V>();
                    Adds(tB, tB, -1.0f, (uint32_t)tt);
                    PipeBarrier<PIPE_V>();
                    Muls(tB, tB, -1.0e30f, (uint32_t)tt);
                    PipeBarrier<PIPE_V>();
                    Add(dB, dB, tB, (uint32_t)tt);
                    PipeBarrier<PIPE_V>();
                }"""


def main():
    check = '--check' in sys.argv[1:]
    with io.open(KER, encoding='utf-8', newline='') as f:
        t = f.read()
    if check:
        for nm, s in (('OLD_HDR', OLD_HDR), ('NEW_HDR', NEW_HDR), ('OLD_D', OLD_D), ('NEW_D', NEW_D)):
            print('%-8s 出现 %d 次' % (nm, t.count(s)))
        return 0
    assert t.count(OLD_HDR) == 1, 'OLD_HDR 命中 %d 次' % t.count(OLD_HDR)
    assert t.count(OLD_D) == 1, 'OLD_D 命中 %d 次' % t.count(OLD_D)
    t = t.replace(OLD_HDR, NEW_HDR).replace(OLD_D, NEW_D)
    assert '\r' not in t
    with io.open(KER, 'w', encoding='utf-8', newline='\n') as f:
        f.write(t)
    print('写入 %s：%d B / %d 行' % (KER, len(t.encode('utf-8')), t.count('\n') + 1))
    return 0


sys.exit(main())
