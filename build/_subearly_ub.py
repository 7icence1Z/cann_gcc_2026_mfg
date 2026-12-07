# -*- coding: utf-8 -*-
"""_subearly_ub.py —— RadiusUballScan / RadiusGridScan 的 UB 静态账（纯算术，零真机）

唯一用途：把 `op_kernel/radius.cpp` 里那段
    uint32_t cur = 0u; ... const uint32_t ubEnd = cur;
逐行翻译成 Python，算 **任意 (NB, DD, FP16, QM, 砍槽组合)** 下的 ubEnd，
并与代码里的闸 `188 * 1024 = 192512 B` 对比。

读法约定（与 kernel 逐字对应）：
    cur = ((cur + size + 63) & ~63)      # 每个槽起 64 B 对齐
    ubEnd = cur                          # 最后一个槽结束后不再对齐

用法： python -X utf8 -B build\\_subearly_ub.py
"""

GRID_QMAX = 512          # v373 L893
GATE_UB = 188 * 1024     # v392 L1283: if (ubEnd > (188u * 1024u)) return false;


def al64(x):
    return (x + 63) & ~63


def ledger(NB, DD, FP16, QM=GRID_QMAX, gm_plane=0, drop=()):
    """返回 [(槽名, 起始偏移, 字节数)] 与 ubEnd。drop 里的槽按 0 字节计（用于"砍槽"实验）。"""
    cur = 0
    rows = []

    def take(name, size):
        nonlocal cur
        if name in drop:
            size = 0
        rows.append((name, cur, size))
        cur = al64(cur + size)

    lv_mk = (((NB // 8) + 32) + 31) // 32 * 32
    take("mk8 ", lv_mk)
    take("c0  ", NB * 4)
    take("c1  ", NB * 4)
    take("c2  ", (NB if DD == 3 else 1) * 4)
    take("d2  ", NB * 4)
    take("tt  ", NB * 4)
    take("ixs ", NB * 4)
    take("ix  ", 0 if gm_plane else NB * 4)
    take("raw ", 0 if gm_plane else NB * DD * 4)
    take("rawH", (NB * DD * 2) if (FP16 and not gm_plane) else 0)
    take("qy0 ", QM * 4)
    take("qy1 ", QM * 4)
    take("qy2 ", (QM if DD == 3 else 1) * 4)
    take("qct ", QM * 4)
    take("qfl ", QM * 4)
    return rows, cur


def show(title, NB, DD, FP16, **kw):
    rows, end = ledger(NB, DD, FP16, **kw)
    print("=" * 78)
    print("%s   NB=%d DD=%d FP16=%d" % (title, NB, DD, FP16))
    for name, off, size in rows:
        print("   %s off=%7d  size=%6d  (end %7d)" % (name, off, size, off + size))
    print("   ubEnd = %d B = %.2f KB   闸 = %d B (188 KB)   %s  (余量 %d B)"
          % (end, end / 1024.0, GATE_UB, "过" if end <= GATE_UB else "**拒**", GATE_UB - end))
    return end


if __name__ == "__main__":
    # ---- 1. 四个 dtype/维 组合（NB=2048，现行代码） ----
    for DD, FP16, tag in ((2, 0, "c4 = fp32 D=2 K>=64 单批"),
                          (2, 1, "c3 = fp16 D=2 K>=64 单批"),
                          (3, 0, "fp32 D=3（判题里没有这格）"),
                          (3, 1, "c5 = fp16 D=3 K>=64 单批")):
        show(tag, 2048, DD, FP16)

    # ---- 2. 候选 A（抬 NB）：先看 UB 会不会炸 ----
    for NB in (3072, 4096):
        for DD, FP16, tag in ((2, 0, "c4"), (3, 1, "c5")):
            show("候选A %s NB=%d" % (tag, NB), NB, DD, FP16)

    # ---- 3. 砍槽能不能把 NB=4096 拉回闸内 ----
    for NB in (4096,):
        for DD, FP16, tag in ((2, 0, "c4"), (3, 1, "c5")):
            show("砍 raw/rawH + QM=128 %s NB=%d" % (tag, NB), NB, DD, FP16,
                 QM=128, drop=("raw ", "rawH"))
            show("砍 raw/rawH + QM=256 %s NB=%d" % (tag, NB), NB, DD, FP16,
                 QM=256, drop=("raw ", "rawH"))

    # ---- 4. 参照：GM 平面直取（NRC_GM_PLANE=1）在 NB=2048 下的账 ----
    for DD, FP16, tag in ((2, 0, "c4"), (3, 1, "c5")):
        show("GM_PLANE=1 %s NB=2048" % tag, 2048, DD, FP16, gm_plane=1)
