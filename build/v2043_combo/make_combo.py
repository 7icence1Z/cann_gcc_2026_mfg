# -*- coding: utf-8 -*-
"""v2043-combo-t3 可复现合并脚本（T3 = c6 UbXBand + c3 Tile4 批处理，基底 v2041-csr-v3）。

用法:  python -X utf8 -B build/v2043_combo/make_combo.py [--no-trim]

血统:
  基底   ops/radius/v2041-csr-v3          (v2032b 8/8 Pass + v2041 CSR v3，含 26/26 test_csr40)
  补丁 1 ops/radius/v2036-c6-ubxband      (RadiusC6UbXBand + 3 helper + RadiusRunRange 调度行)
  补丁 2 ops/radius/v2039-c3-fast         (RadiusTile4Scan: sel 扩 4*NB + 批量 GatherMask + 单次 V_S)

**不合入** `v2040-us4-slim` 的 `RadiusSmallDirectSeg`（T2 c2 `ACL error 507015` 的根因：`rbR*DD`
非 32 B 对齐 + `pL` 非 32 B 对齐）⇒ c2 留 `RadiusRunSegVec` 稳过，也**不合入** v2040 的 S3 除法瘦身
⇒ c1/c2/c7/c8 与 `v2032b` 逐字节一致。

体积纪律: 4 文件总量 <= 385,000 B（硬限 399,360）。超出只裁**整行注释**（保留每块首行标题、
`[CORE-BEGIN]/[CORE-END]` 与测试注入锚点），**一个可执行字符都不动**。
"""
import hashlib
import pathlib
import shutil
import sys

ROOT = pathlib.Path(r"D:\cann_gcc_2026_mfg")
BASE = ROOT / "ops/radius/v2041-csr-v3"
V2036 = ROOT / "ops/radius/v2036-c6-ubxband"
V2039 = ROOT / "ops/radius/v2039-c3-fast"
DST = ROOT / "ops/radius/v2043-combo-t3"

TOTAL_LIMIT = 385_000          # 本包自定上限（判题硬限 399,360 = 390 KB）
KEEP_LIMIT = 361_000           # COMBO_KERNEL_A = 支撑 TOTAL_LIMIT 的内核上限（4 文件 − 23,563 B）
SAVE_HEADROOM = 1_500          # 裁到 KEEP_LIMIT − headroom，留给后续手工改动

# 整行注释裁剪的**保护名单**（测试/门禁逐字依赖这些行，删了门禁会假红）
WHITELIST = (
    "[CORE-BEGIN]",
    "[CORE-END]",
    "三路归并",             # build/v2036_c6_ubxband/test_ubxband40.py 的注入锚点
    "[v2043-arch]",         # 批容量 4096-lane 封顶的说明（本包唯一新增语义，注释必须留）
)

files4 = ["op_kernel/radius_tiling.h", "op_kernel/tiling_key_radius.h",
          "op_host/radius.cpp", "op_kernel/radius.cpp"]


def build():
    notes = None
    np = DST / "NOTES.md"                      # 本包自己的 NOTES 不是从基底复制的 ⇒ 重建时保留
    if np.is_file():
        notes = np.read_bytes()
    if DST.exists():
        shutil.rmtree(DST)
    shutil.copytree(BASE, DST)
    if notes is not None:
        np.write_bytes(notes)

    k = (BASE / "op_kernel/radius.cpp").read_text(encoding="utf-8")

    # ---------------- 补丁 2：v2039-c3-fast（RadiusTile4Scan 4×NB 批量 GatherMask） -------------
    old_2039_1 = """        //   d2b 32768 | ttb 32768 | sel 8192 | mk4 1088 | qy0/qy1/qct/qfl 各 128 |
        //   ⇒ ubEnd = 125 504；w0/w1 各 2048*8 = 16 384 ⇒ wEnd = 158 272 <= 188*1024"""
    new_2039_1 = """        //   d2b 32768 | ttb 32768 | sel 32768 | mk4 1088 | qy0/qy1/qct/qfl 各 128 |
        //   ⇒ ubEnd = 150 080；w0/w1 各 2048*8 = 16 384 ⇒ wEnd = 182 848 <= 188*1024"""
    old_2039_2 = "        const uint32_t oSEL  = cur; cur = ((cur + NBu * 4u + 63u) & ~63u);"
    new_2039_2 = "        const uint32_t oSEL  = cur; cur = ((cur + 4u * NBu * 4u + 63u) & ~63u);"
    old_2039_3 = "        LocalTensor<int32_t>  sel  (TPosition::VECCALC, oSEL, NBu);"
    new_2039_3 = """        //   [v2039] `sel` 槽区按 `4*NB` 预留（见下 `oSEL`），每批第 t 条查询用第 t 个槽，
        //   槽句柄在抽取处按需构造（`selt` / `sel2`），此处不再整体声明。"""
    old_2039_4 = """#ifdef V2007_C3AN_PROBE
                    ++g_v2007_batches;
#endif
                    for (uint32_t t = 0; t < na; ++t) {
                        const int64_t qq = (int64_t)qi4[t];
                        const int64_t qi = cqs0 + qq;          // [v2007] 段内局部号 -> 全局查询号
                        const int64_t qrow = qi * kk;
                        uint32_t cntq0 = qct.GetValue((uint32_t)qq);
                        uint64_t selv = 0;
                        LocalTensor<uint32_t> mkt(TPosition::VECCALC,
                            (uint32_t)(oMK4 + (uint32_t)((t * al) >> 3)), 1u);
                        GatherMask(sel, ix.ReinterpretCast<int32_t>(), mkt, true, nvu,
                                   {1, 1, 0, 0}, selv);
                        PipeBarrier<PIPE_ALL>();
                        int64_t nh = (int64_t)selv;
                        if (nh > NB) { nh = NB; }
                        int64_t cntq = (int64_t)cntq0;
                        auto sel2 = sel.ReinterpretCast<int64_t>();"""
    new_2039_4 = """#ifdef V2007_C3AN_PROBE
                    ++g_v2007_batches;
#endif
                    // ---- [v2039] 批次化抽取：na<=4 条独立 GatherMask + 1 道 V_S ----
                    uint64_t selv4[4];
                    for (uint32_t t0 = 0; t0 < 4u; ++t0) { selv4[t0] = 0ull; }
                    for (uint32_t t = 0; t < na; ++t) {
                        LocalTensor<uint32_t> mkt(TPosition::VECCALC,
                            (uint32_t)(oMK4 + (uint32_t)((t * al) >> 3)), 1u);
                        LocalTensor<int32_t> selt(TPosition::VECCALC,
                            (uint32_t)(oSEL + t * NBu * 4u), NBu);
                        GatherMask(selt, ix.ReinterpretCast<int32_t>(), mkt, true, nvu,
                                   {1, 1, 0, 0}, selv4[t]);
                        PipeBarrier<PIPE_V>();
                    }
                    SetFlag<HardEvent::V_S>(0);
                    WaitFlag<HardEvent::V_S>(0);
                    for (uint32_t t = 0; t < na; ++t) {
                        const int64_t qq = (int64_t)qi4[t];
                        const int64_t qi = cqs0 + qq;          // [v2007] 段内局部号 -> 全局查询号
                        const int64_t qrow = qi * kk;
                        uint32_t cntq0 = qct.GetValue((uint32_t)qq);
                        int64_t nh = (int64_t)selv4[t];
                        if (nh > NB) { nh = NB; }
                        int64_t cntq = (int64_t)cntq0;
                        LocalTensor<int64_t> sel2(TPosition::VECCALC,
                            (uint32_t)(oSEL + t * NBu * 4u), (uint32_t)(NBu >> 1));"""
    for i, (o, n) in enumerate([(old_2039_1, new_2039_1), (old_2039_2, new_2039_2),
                                (old_2039_3, new_2039_3), (old_2039_4, new_2039_4)], 1):
        assert k.count(o) == 1, "c3 hunk %d 命中 %d 次" % (i, k.count(o))
        k = k.replace(o, n, 1)

    # ---- 补丁 2b：[v2043-arch] 批容量按 4096-lane 甜点区封顶（lead 2026-11-30 架构诊断） ----
    #   旧 Tile4 在 c3 慢 +3.6 µs 的口径：`al = 2048` 时 `na = 4` ⇒ `tl = 8192` lane 越过
    #   4096-lane 高效区 ⇒ 改成 `tbMax = min(4, 4096/al)`（`al = 2048 ⇒ 2`；并保证 >= 1，
    #   否则 `while` 永不进批、死循环）。UB 槽区仍是 `4*NB`，`tbMax <= 4` ⇒ 容量不变。
    old_2039_5 = """                // ---- 查询批：每批 <= 4 条活查询，一次合并向量扫描 ----
                for (int64_t q = 0; q < cnq; ) {
                    int32_t qi4[4];
                    float y0v[4];
                    float y1v[4];
                    uint32_t na = 0u;
                    while (q < cnq && na < 4u) {"""
    new_2039_5 = """                // ---- 查询批：每批 <= tbMax 条活查询（`tl <= 4096` lane），一次合并向量扫描 ----
                // [v2043-arch] 批容量按 4096-lane 甜点区封顶（`tl = na*al <= 4096`）：
                //   `al = 2048 ⇒ tbMax = 2`；`>= 1` 是硬约束（否则 `while` 永不进批）。
                const uint32_t tbc = (uint32_t)(4096u / al);
                const uint32_t tbMax = (tbc < 1u) ? 1u : ((tbc < 4u) ? tbc : 4u);
                for (int64_t q = 0; q < cnq; ) {
                    int32_t qi4[4];
                    float y0v[4];
                    float y1v[4];
                    uint32_t na = 0u;
                    while (q < cnq && na < tbMax) {"""
    assert k.count(old_2039_5) == 1, "c3 hunk 5 命中 %d 次" % k.count(old_2039_5)
    k = k.replace(old_2039_5, new_2039_5, 1)

    # ---------------- 补丁 1：v2036-c6-ubxband（函数块 + 调度行） ----------------
    k36_lines = (V2036 / "op_kernel/radius.cpp").read_text(encoding="utf-8").splitlines()
    try:
        s6 = next(i for i, l in enumerate(k36_lines) if "v2036 · 唯一变量" in l)
        e6 = next(i for i, l in enumerate(k36_lines) if "v1982 · 模块 M3" in l)
        d6 = next(i for i, l in enumerate(k36_lines) if "RadiusC6UbXBand<DD, FP16>" in l)
    except StopIteration:
        raise SystemExit("v2036 锚点缺失（冻结包被改过？）")
    c6_block = "\n".join(k36_lines[s6:e6]) + "\n"
    assert c6_block.count("RadiusC6UbXBand") >= 2 and c6_block.rstrip().endswith("}"), c6_block[-200:]
    assert k.count(c6_block) == 0, "c6 块已存在？"

    base_lines = (BASE / "op_kernel/radius.cpp").read_text(encoding="utf-8").splitlines()
    anchor_c6 = "\n".join(base_lines[[i for i, l in enumerate(base_lines)
                                      if "v1982 · 模块 M3" in l][0]:][:4])
    assert k.count(anchor_c6) == 1, "c6 插入锚点命中 %d 次" % k.count(anchor_c6)
    k = k.replace(anchor_c6, c6_block + anchor_c6, 1)

    disp = "\n".join(k36_lines[d6 - 3:d6 + 1]) + "\n"
    assert "RadiusC6UbXBand" in disp and disp.count("\n") == 4, repr(disp)
    anchor_disp = "\n".join(base_lines[[i for i, l in enumerate(base_lines)
                                        if "if (RadiusUbDirect<DD, FP16>" in l][0]:][:4])
    assert k.count(anchor_disp) == 1, "调度锚点命中 %d 次" % k.count(anchor_disp)
    k = k.replace(anchor_disp, disp + anchor_disp, 1)

    return k


def trim_comments(k, target_bytes):
    """只删**整行**注释：按注释块从长到短截尾（每块保留首行标题），保护名单逐行豁免。

    语义为零风险：被删的行 strip 后以 `//` 开头、不含反斜杠续行、不是 `#` 预处理行。
    """
    lines = k.split("\n")
    if len(k.encode()) <= target_bytes:
        return k, 0
    need = len(k.encode()) - target_bytes

    def is_com(l):
        s = l.strip()
        return s.startswith("//") and "\\" not in s and not any(w in l for w in WHITELIST)

    runs, cur, prev = [], [], None
    for i, l in enumerate(lines):
        if is_com(l):
            if prev is not None and i == prev + 1:
                cur.append(i)
            else:
                if cur:
                    runs.append(cur)
                cur = [i]
            prev = i
        else:
            if cur:
                runs.append(cur)
                cur = []
            prev = None
    if cur:
        runs.append(cur)

    # 每块保留首行；从**字节数最大**的块开始，把块尾的行逐行删掉
    runs.sort(key=lambda r: -sum(len(lines[i].encode()) + 1 for i in r))
    saved = 0
    for r in runs:                      # 第一轮：只删块尾（保留首行 + 第 2 行）
        for i in reversed(r[2:]):
            if saved >= need:
                break
            saved += len(lines[i].encode()) + 1
            lines[i] = None
        if saved >= need:
            break
    if saved < need:
        for r in runs:                  # 第二轮：允许块只剩首行
            for i in reversed(r[1:]):
                if lines[i] is None:
                    continue
                if saved >= need:
                    break
                saved += len(lines[i].encode()) + 1
                lines[i] = None
            if saved >= need:
                break
    assert saved >= need, "注释不足以裁到目标（还差 %d B）⇒ 只能动逻辑，拒绝" % (need - saved)
    out = "\n".join(l for l in lines if l is not None)
    return out, saved


def main():
    trim = "--no-trim" not in sys.argv
    k = build()

    if trim:
        k, saved = trim_comments(k, KEEP_LIMIT)
        print("comment trim saved %d B" % saved)
    else:
        print("[--no-trim] skip comment trim")

    assert "\\r" not in k
    (DST / "op_kernel/radius.cpp").write_text(k, encoding="utf-8", newline="\n")

    total = 0
    print("\n%-34s %9s %6s %s" % ("file", "bytes", "CRLF", "md5"))
    for f in files4:
        b = (DST / f).read_bytes()
        total += len(b)
        assert b.count(b"\r\n") == 0, f
        print("%-34s %9d %6d %s" % (f, len(b), b.count(b"\r\n"), hashlib.md5(b).hexdigest()))
    print("\nTOTAL = %d B (limit %d, margin %d)" % (total, TOTAL_LIMIT, TOTAL_LIMIT - total))
    print("kernel only = %d B" % len((DST / "op_kernel/radius.cpp").read_bytes()))
    if trim:
        assert total <= TOTAL_LIMIT, "超出自定上限 %d B" % TOTAL_LIMIT
    assert total < 399_360, "超出判题硬限 390 KB"


if __name__ == "__main__":
    main()
