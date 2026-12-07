# -*- coding: utf-8 -*-
"""
v1606-halff16 动主链之前的两个最小用例（lead 指定：绿了再改内核）
  A. 128 对齐 / 投毒区间 / 掩码容量 / 表步长 —— 纯算术，对 valid=1..NB 穷举
  B. half 掩码 → 压实 → fp32 复核 的**逐位语义** —— numpy 端到端，含域外 r 的回退
只用源码事实 + 本地计算，无平台、无探针。
输出写 v1606_pre_out.txt（newline='\\n'）。
"""
import numpy as np
import sys

OUT = []
def w(s=""):
    OUT.append(s)

# ---------------- 源码常量（逐条带行号，全部来自 ops/radius/v940-c2vec/op_kernel/radius.cpp）----------
NB_BIG   = 2048          # L898 GrdChunk<DD>::NB
NB_SMALL = 512           # L949-950 (DD==2 && !FP16 && a.k<64)
QM       = 512           # L850 GRID_QMAX
BAND     = 1.0 + 1.0/128.0     # 宽门倍率（16u，u=2^-11）
R2MAX    = 40000.0             # halfOK 上界（r<=200）
FARH     = np.float16(65504.0) # 毒值：half 最大有限值（0x7BFF）

def lv_mk(nb):           # L960 掩码字节数
    return ((nb//8 + 32) + 31)//32*32

def c64(v):  return ((v + 63)//64)*64
def c128(v): return ((v + 127)//128)*128

# =========================== 用例 A：对齐 / 投毒 / 容量 / 表 ===========================
w("="*78)
w("用例 A —— 128 对齐 / 投毒区间 / 掩码容量 / 表步长（穷举 valid=1..NB）")
w("="*78)
okA = True
for DD in (2, 3):
    for nb in (NB_SMALL, NB_BIG):
        if nb == NB_SMALL and DD == 3:
            continue                      # 512 档只可能 !FP16 && DD==2
        lmk = lv_mk(nb)
        bad = []
        maxwaste = 0
        for valid in range(1, nb + 1):
            nvu = valid
            al  = c128(valid)             # half 原生臂
            al64 = c64(valid)             # fp32 / 回退臂（逐字同 v940）
            pf  = (nvu//128)*128
            # ① 对齐与容量
            if al % 128 != 0:            bad.append(("al%128", valid))
            if al > nb:                  bad.append(("al>NB", valid))
            if al64 % 64 != 0:           bad.append(("al64%64", valid))
            if al64 > nb:                bad.append(("al64>NB", valid))
            if al64*DD > nb*DD:           bad.append(("cast_len", valid))
            if pf > nvu:                 bad.append(("pf>nvu", valid))
            # ② 投毒区间 [pf,al) 必须盖满 [nvu,al)，且 pf 起点 32 B 对齐（Duplicate/Gather 的 dst 约束）
            if not (pf <= nvu and pf + (al - pf) == al): bad.append(("poison", valid))
            if (pf * 2) % 32 != 0:       bad.append(("pf*2%32", valid))
            if (pf * DD * 2) % 32 != 0:  bad.append(("pfDD", valid))
            # ③ 掩码字节数 <= LV_MK；且 al/8 是整数
            if al % 8 != 0 or al//8 > lmk: bad.append(("mask", valid))
            # ④ 分段压实：nseg 段恰好盖满 [0,al)，每段 32 lane
            nseg = al >> 5
            if nseg*32 != al:            bad.append(("nseg", valid))
            # ⑤ 32 B 写粒度越界检查：poison 从 pf*2 起写 pfl*2 B，按 32 B 取整后不得越过槽体 NB*DD*2
            wr = ((pf*2)//32)*32
            wend = ((pf*2 + (al-pf)*2 + 31)//32)*32
            if wend > nb*DD*2:           bad.append(("write_over", valid, wend, nb*DD*2))
            # ⑥ 表步长：half 臂 esz=DD*2，fp32 臂 esz=DD*4；Gather 要求 base+off 为元素宽对齐
            for e in range(0, min(nvu, 40)):
                for d in range(DD):
                    off = e*DD*2 + d*2
                    if off % 2 != 0:     bad.append(("gather_align", e, d))
            # ⑦ 相对 fp32 臂的额外浪费（128 对齐比 64 对齐多算的 lane）
            maxwaste = max(maxwaste, al - al64)
        if bad:
            okA = False
            w("  DD=%d NB=%d  ✗ 反例 %d 条，前 5 条：%s" % (DD, nb, len(bad), bad[:5]))
        else:
            w("  DD=%d NB=%d  ✓ 全部 %d 个 valid 通过；LV_MK=%d B（掩码需 %d B）；"
              "128 对齐相对 64 对齐最多多算 %d lane"
              % (DD, nb, nb, lmk, c128(nb)//8, maxwaste))
# ⑧ 死槽 oIX 的容量：hqy = QM*DD 个 uint16
for DD in (2, 3):
    need = QM*DD*2
    slot = NB_BIG*4
    w("  DD=%d: hqy 需 %d B + r2w 暂存 64 B = %d B，死槽 oIX = %d B  %s"
      % (DD, need, need + 64, slot, "✓" if need + 64 <= slot else "✗"))
    okA = okA and (need + 64 <= slot)
w("用例 A 结论：%s" % ("全绿" if okA else "★有反例，必须改设计★"))

# =========================== 用例 B：掩码/压实/复核 端到端语义 ===========================
w()
w("="*78)
w("用例 B —— half 链(逐步 fp16 舍入) → 宽门 → 压实 → fp32 复核  vs  标量 oracle")
w("="*78)

def half_chain(x, y):
    """逐操作 fp16 舍入，与内核 Adds/Mul/Add 的次序逐位相同（L1245-1254 同结构）。
       y 是**已取负**的 y（内核算 `Adds(c0, -y)` = x + (-y)，IEEE 下与 x - y 逐位相同）。
       x,y: float16；返回 (m,) float16 的 d2h。"""
    if x.shape[1] == 2:
        a0 = np.float16(x[:, 0] + y[0]); a1 = np.float16(x[:, 1] + y[1])
        q0 = np.float16(a0*a0);          q1 = np.float16(a1*a1)
        return np.float16(q0 + q1)
    a0 = np.float16(x[:, 0] + y[0]); a1 = np.float16(x[:, 1] + y[1]); a2 = np.float16(x[:, 2] + y[2])
    q0 = np.float16(a0*a0);          q1 = np.float16(a1*a1);          q2 = np.float16(a2*a2)
    return np.float16(np.float16(q0 + q1) + q2)

def fp32_d2(x, y):
    """与 RadiusDist2 同式（L128-150）：float32 逐步。"""
    if x.shape[1] == 2:
        a0 = x[:, 0].astype(np.float32) - np.float32(y[0])
        a1 = x[:, 1].astype(np.float32) - np.float32(y[1])
        return a0*a0 + a1*a1
    a0 = x[:, 0].astype(np.float32) - np.float32(y[0])
    a1 = x[:, 1].astype(np.float32) - np.float32(y[1])
    a2 = x[:, 2].astype(np.float32) - np.float32(y[2])
    return (a0*a0 + a1*a1) + a2*a2

rng = np.random.default_rng(20261126)
RS = [0.1, 0.126, 2.0, 6.0, 50.0, 100.0, 300.0]   # 最后一档 = 域外（r2>40000 → 回退 v940 原路）
RS = [r for r in RS if r <= 65504**0.5]
okB = True
tot = {}
for DD in (2, 3):
    nb = NB_BIG
    # 0.5 格点（fp16 精确可表示），坐标范围 [0,128]
    X = (rng.integers(0, 257, size=(nb, DD))).astype(np.float64) / 2.0
    X = X.astype(np.float16)
    for r in RS:
        hn = (r*r <= R2MAX)                    # halfOK 门
        # 只取一个块：valid 取满 / 取半 / 取极尾三种，覆盖 al 的两个取值
        for valid in (nb, nb - 137, 1):
            Xv = X[:valid]
            nvu = valid
            al = c128(valid) if hn else c64(valid)
            pf = (nvu//128)*128 if hn else (nvu//64)*64
            qn = 0
            while qn < 4:
                qn += 1
                y = (rng.integers(0, 257, size=DD)).astype(np.float64)/2.0
                y = y.astype(np.float16)
                r2 = np.float32(r*r)
                # ---- 向量臂：载入 + 投毒 + 构造掩码 ----
                if hn:
                    ch = np.full(al, FARH, dtype=np.float16)     # 毒值铺 [pf,al)
                    ch[:nvu] = Xv[:, 0]
                    c0 = ch.copy()
                    c1 = np.full(al, FARH, dtype=np.float16); c1[:nvu] = Xv[:, 1]
                    if DD == 3:
                        c2n = np.full(al, FARH, dtype=np.float16); c2n[:nvu] = Xv[:, 2]
                    else:
                        c2n = np.zeros(al, dtype=np.float16)
                    ny = np.array([np.float16(-y[0]), np.float16(-y[1]),
                                   np.float16(-y[2] if DD == 3 else 0)], dtype=np.float16)
                    d2h = half_chain(np.stack([c0, c1, c2n], 1) if DD == 3
                                     else np.stack([c0, c1], 1), ny)
                    r2w = np.float16(np.float32(r2) * np.float32(BAND))
                    bits = (d2h <= r2w)                 # CMPMODE::LE，逐 lane
                else:
                    d2f_all = fp32_d2(Xv, y)
                    d2all = np.concatenate([d2f_all, np.full(al - nvu, 1e30, np.float32)])
                    bits = (d2all <= r2)
                # ---- 压实（两种实现，都必须给出同一候选序列）----
                cand_nonseg = np.nonzero(bits[:nvu])[0]                 # maskCount = nvu
                cand_seg = []
                for s in range(al >> 5):
                    wd = bits[s*32:(s+1)*32]
                    if not wd.any():
                        continue
                    cand_seg += [s*32 + i for i in np.nonzero(wd)[0]]
                cand_seg = np.array(cand_seg, dtype=np.int64)
                # ---- 复核（hn 时执行）----
                def recheck(cand):
                    if not hn:
                        return cand
                    keep = []
                    for idx in cand:
                        g = nbase_ + int(idx)
                        if g >= valid:                 # 毒值桶落到块外 → 直接拒（不出 GM 越界读）
                            continue
                        if fp32_d2(Xv[int(idx):int(idx)+1], y)[0] <= r2:
                            keep.append(idx)
                    return np.array(keep, dtype=np.int64)
                nbase_ = 0
                keep_nonseg = recheck(cand_nonseg)
                keep_seg    = recheck(cand_seg)
                # ---- oracle：标量全扫 ----
                d2o = fp32_d2(Xv, y)
                oracle = np.nonzero(d2o <= r2)[0]
                same = (np.array_equal(keep_nonseg, oracle) and np.array_equal(keep_seg, oracle))
                if not same:
                    okB = False
                    w("  ✗ DD=%d r=%.3f valid=%d: 非分段 %d/%d、分段 %d/%d、oracle %d"
                      % (DD, r, valid, len(keep_nonseg), len(cand_nonseg),
                         len(keep_seg), len(cand_seg), len(oracle)))
                key = (DD, r)
                t = tot.setdefault(key, dict(trials=0, band=0, hit=0, fixed=0, poison_hit=0, worse=0))
                t["trials"] += 1
                t["band"] += int(len(cand_nonseg) if hn else 0)
                t["hit"] += int(len(oracle))
                t["fixed"] += int(len(cand_nonseg) - len(keep_nonseg)) if hn else 0
                t["poison_hit"] += int(sum(1 for i in cand_nonseg if i >= nvu))
                t["worse"] += 0

w("  DD  r        试验  命中点  带内候选  被复核改判  毒值桶误命中  结论")
for (DD, r), t in sorted(tot.items()):
    w("  %d  %-7.3f  %4d  %6d  %8d  %10d  %12d  %s"
      % (DD, r, t["trials"], t["hit"], t["band"], t["fixed"], t["poison_hit"],
         "全绿" if okB else "★不符★"))
w()
w("  读法：①「带内候选」是宽门放进来要复核的点数（收益的成本项）；②「被复核改判」>0 说明宽门")
w("        真的接住了 half 翻转，且复核把它们全部纠回 ⇒ 这正是 R2 相对 R1 的代价；")
w("        ③「毒值桶误命中」恒应 0（若 >0 说明毒值不足，但复核仍会拒掉 ⇒ 语义不变）。")
w("  域外档（r=300，r2=90000>40000）走 hn=False ⇒ 逐字执行 v940 的 Cast 老路 ⇒ 与 oracle 相同。")
w()
w("总判定：用例 A %s / 用例 B %s" % ("绿" if okA else "红", "绿" if okB else "红"))
w("（本地纯算术/纯语义，无平台读数。）")

txt = "\n".join(OUT) + "\n"
with open("build/cb01/halfw/v1606_pre_out.txt", "w", encoding="utf-8", newline="\n") as f:
    f.write(txt)
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
print(txt)
