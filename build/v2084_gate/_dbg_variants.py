# -*- coding: utf-8 -*-
"""定位 v2084 的 A!=B 到底出在哪一项改动上（只在 build/ 内造临时内核副本）。

产出：
  build/v2084_gate/_dbg/k_none.cpp   —— 两处改动全回滚（应等同父包 v2072）
  build/v2084_gate/_dbg/k_c1.cpp     —— 只有变更 1（Stage-5 `nh` 批化）
  build/v2084_gate/_dbg/k_c2.cpp     —— 只有变更 2（`cid` 单平面）
  build/v2084_gate/_run_matrix_dbg.py —— 由 `_run_matrix.py` 派生，KERNEL 走环境变量 DBG_KER

用法：
  python -X utf8 -B build/v2084_gate/_dbg_variants.py
  $env:DBG_KER='...k_c1.cpp'; python -X utf8 -B build/v2084_gate/_run_matrix_dbg.py halo-c4-r012-d2
"""
import io
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
V2084 = ROOT / "ops" / "radius" / "v2084-c4c5-batch" / "op_kernel" / "radius.cpp"
PARENT = ROOT / "ops" / "radius" / "v2072-t11-combo" / "op_kernel" / "radius.cpp"
DBG = ROOT / "build" / "v2084_gate" / "_dbg"

# ---- 变更 2 的整块（新 / 旧）------------------------------------------------
C2_NEW = """        // ===== [v2084 · TOP-1c] `cid` 预算成**单平面**：3 条 `Muls/Adds` 换掉下面每点 DD 次平面读 =====
        //   cid = ((z*gy)+y)*gx + x = z*(gx*gy) + y*gx + x；|cid| <= 1024 < 2^24 ⇒ fp32 精确，
        //   再一条 `Cast`(CAST_ROUND) 落到 `u.ppz` 的 int32 视图（DD==2 时空闲；DD==3 时 z 平面已消费完）。
        //   浮点中转落 `u.ppj`：阶段 2 无消费者，阶段 3 的 `RadiusCsrPrefixVec` 自己重铺它。
        LocalTensor<int32_t> cidI = u.ppz.template ReinterpretCast<int32_t>();
        if (DD == 3) {
            Muls(u.ppj, cidPZ, (float)gxy, (uint32_t)len);         // z*(gx*gy)
            PipeBarrier<PIPE_V>();
            Muls(u.ppz, cidPY, (float)gx, (uint32_t)len);          // y*gx（覆盖已消费的 z 平面）
            PipeBarrier<PIPE_V>();
            Add(u.ppj, u.ppj, u.ppz, (uint32_t)len);
        } else {
            Muls(u.ppj, cidPY, (float)gx, (uint32_t)len);          // y*gx
        }
        PipeBarrier<PIPE_V>();
        Add(u.ppj, u.ppj, cidPX, (uint32_t)len);                   // + x  => float cid 单平面
        PipeBarrier<PIPE_V>();
        Cast(cidI, u.ppj, RoundMode::CAST_ROUND, (uint32_t)len);    // float cid -> int32 单平面
"""

C2_OLD = """        PipeBarrier<PIPE_ALL>();                    // V 写三平面 -> S 读（下面逐点标量累计）
"""
C2_TAIL_V2084 = """        PipeBarrier<PIPE_ALL>();                    // V 写 cid 平面 -> S 读（下面逐点标量累计）
"""

C2_LOOP_NEW = """            const int32_t cid = cidI.GetValue((uint32_t)t);        // [v2084] 1 次 UB 读（原 2/3 次）
"""
C2_LOOP_OLD = """            const int32_t cid = (int32_t)cidPX.GetValue((uint32_t)t)
                              + (int32_t)cidPY.GetValue((uint32_t)t) * gx
                              + ((DD == 3) ? (int32_t)cidPZ.GetValue((uint32_t)t) * gxy : 0);
"""

# ---- 变更 1 的整块（新 / 旧）------------------------------------------------
C1_NEW = """                    // ===== [v2084 · c4/c5 Stage 5] `nh` 批化：批内 T 条查询的 `GatherMask` 先全发完，
                    //   再**一次** V→S 统一取计数，取代基线"每条查询一次 `PIPE_ALL`"。
                    //   落点分段 `u.hits[tq*as]`：`as` 是 256 float（1 KB）对齐 ⇒ 32 B 落盘不串段；
                    //   容量 `nb <= TbB = pcap/as` ⇒ `nb*as <= pcap`（`pcap = 4096 / 2048`）。
                    uint64_t nhv[4] = {0u, 0u, 0u, 0u};
                    for (int32_t tq = 0; tq < nb; ++tq) {
                        GatherMask(u.hits[(uint32_t)(tq * as)], u.ppj.template ReinterpretCast<int32_t>(),
                                   u.msk.template ReinterpretCast<uint32_t>()[(uint32_t)((tq * as) / 32)],
                                   true, al, {1, 1, 0, 0}, nhv[tq]);
                        PipeBarrier<PIPE_V>();     // 相邻 UB 写（落点分段，同 pipe 相邻）
                    }
                    // 一次 PIPE_ALL 同时盖住：① 批内各查询的计数读出 ② `hits` 载荷被标量读 ③ 上面 `Duplicate(-1)` 落盘
                    //   （基线是**每条查询一次** PIPE_ALL；这里降到每批一次，见 NOTES.md §2 变更 1）
                    PipeBarrier<PIPE_ALL>();
                    for (int32_t tq = 0; tq < nb; ++tq) {
                        const int64_t qi = (int64_t)(int32_t)u.qif.GetValue((uint32_t)(q + tq));
                    LocalTensor<int32_t> rw = u.row32[(uint32_t)(tq * kk8)];
                    LocalTensor<int32_t> hq = u.hits[(uint32_t)(tq * as)];
                    const int32_t nhx = (int32_t)nhv[tq];
"""

C1_OLD = """                    for (int32_t tq = 0; tq < nb; ++tq) {
                        const int64_t qi = (int64_t)(int32_t)u.qif.GetValue((uint32_t)(q + tq));
                    uint64_t nh = 0;
                    GatherMask(u.hits, u.ppj.template ReinterpretCast<int32_t>(),
                               u.msk.template ReinterpretCast<uint32_t>()[(uint32_t)((tq * as) / 32)],
                               true, al, {1, 1, 0, 0}, nh);
                    PipeBarrier<PIPE_ALL>();
                    LocalTensor<int32_t> rw = u.row32[(uint32_t)(tq * kk8)];
                    const int32_t nhx = (int32_t)nh;
"""

C1_HQ_TO_HITS = [
    ("Cast(rw, hq.template ReinterpretCast<float>()", "Cast(rw, u.hits.template ReinterpretCast<float>()"),
    ("Muls(qkf, hq.template ReinterpretCast<float>()", "Muls(qkf, u.hits.template ReinterpretCast<float>()"),
    ("Cast(qpl, hq.template ReinterpretCast<float>()", "Cast(qpl, u.hits.template ReinterpretCast<float>()"),
    ("(uint32_t)hq.GetValue((uint32_t)t)", "(uint32_t)u.hits.GetValue((uint32_t)t)"),
]

PROBE = """#ifdef RADIUS_PROBE
                    RadiusProbeHook(12, (int32_t)(nb - 1));   // [v2084] 批化触发：每批省掉的 drain 数
#endif
"""


def revert_c2(t):
    assert C2_NEW in t
    t = t.replace(C2_NEW, "", 1)
    assert C2_TAIL_V2084 in t
    t = t.replace(C2_TAIL_V2084, C2_OLD, 1)
    assert C2_LOOP_NEW in t
    t = t.replace(C2_LOOP_NEW, C2_LOOP_OLD, 1)
    return t


def revert_c1(t):
    assert C1_NEW in t
    t = t.replace(C1_NEW, C1_OLD, 1)
    for a, b in C1_HQ_TO_HITS:
        assert a in t, a
        t = t.replace(a, b, 1)
    return t


def main():
    DBG.mkdir(parents=True, exist_ok=True)
    t = io.open(str(V2084), encoding="utf-8", newline="").read()
    out = {
        "k_none.cpp": revert_c2(revert_c1(t)),
        "k_c1.cpp": revert_c2(t),
        "k_c2.cpp": revert_c1(t),
    }
    for name, body in out.items():
        with io.open(str(DBG / name), "w", encoding="utf-8", newline="\n") as f:
            f.write(body)
        print("%-12s %7d B" % (name, len(body)))
    # k_none 应与父包逐字节相同（除了探针 12 那一行）
    par = io.open(str(PARENT), encoding="utf-8", newline="").read()
    nn = out["k_none.cpp"].replace(PROBE, "")
    print("k_none == parent（去掉探针 12）:", nn == par)
    # 派生一个 KERNEL 走环境变量的驱动
    src = (ROOT / "build/v2084_gate/_run_matrix.py").read_text(encoding="utf-8")
    old = "KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')"
    new = ("KERNEL = (os.environ.get('DBG_KER') or "
           "os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp'))")
    assert old in src
    src = src.replace(old, new, 1)
    p = ROOT / "build/v2084_gate/_run_matrix_dbg.py"
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write(src)
    print("derived:", p.name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
