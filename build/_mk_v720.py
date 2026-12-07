# -*- coding: utf-8 -*-
"""建 v720-nqruler：按「每核查询数 per = qs1-qs0」加一段**固定且与语义无关**的向量工作量。

用途 = 仪器（不是性能候选）：把 c3/c4/c6 的每核查询数一次性读出来。
梯子（R 次 4096-lane Duplicate，单次 ≈0.47 µs/核）：
    per <  8        -> R = 0   （+0）
    8  <= per < 32  -> R = 8   （+3.8 µs）
    32 <= per < 128 -> R = 24  （+11.3 µs）
    per >= 128      -> R = 64  （+30.1 µs）
自校：c5 已知每核 ≈128 ⇒ 必须落进 `per>=128` 档（清楚看到 +30 µs）；c1/c7 每核 3~4、c2/c8 每核 1 ⇒ 必须 +0。
"""
import io, os, shutil, hashlib

SRC = r"ops\radius\v648-finegate"
DST = r"ops\radius\v720-nqruler"

FUNC = '''
// ===== [v720 · 本包唯一新增] 每核查询数**尺子**（仪器，不改任何语义）=====
//   放在每个进臂出口之前：**全部查询算完、输出已落盘之后**才跑，因此不影响任何一个字节的输出。
//   代价 = R 次 4096-lane `Duplicate`（≈0.47 µs/次/核），R 由「每核查询数」分档决定。
//   UB 取偏移 0（此时各臂自己的 UB 已经全死，没有任何活数据）。
__aicore__ inline void RadiusNqLadder(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1) {
    const int64_t per = qs1 - qs0;
    uint32_t R = 0u;
    if (per >= 128)      { R = 64u; }
    else if (per >= 32)  { R = 24u; }
    else if (per >= 8)   { R = 8u;  }
    if (R == 0u) { return; }
    LocalTensor<float> sc(TPosition::VECCALC, (uint32_t)0, (uint32_t)4096);
    const float v = (float)a.r2;
    for (uint32_t t = 0; t < R; ++t) {
        Duplicate(sc, v, (uint32_t)4096);
    }
    PipeBarrier<PIPE_ALL>();
    const float g = sc.GetValue((uint32_t)0);
    if (g > v && g < v - 1.0f) {   // 恒假，只为阻止编译器整段删除（只碰 UB，不碰 GM）
        sc.SetValue((uint32_t)0, g);
    }
}

'''

ANCHOR_FUNC = "template <int DD, bool FP16>\n__aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,"

PAIRS = [
    ("        if (RadiusGridScan<DD, false>(a, qs0, qs1, a0, b0, a1, b1)) { return; }",
     "        if (RadiusGridScan<DD, false>(a, qs0, qs1, a0, b0, a1, b1)) {\n            RadiusNqLadder(a, qs0, qs1); return;\n        }"),
    ("        RadiusVecGateScan<DD>(a, qs0, qs1, a0, b0, a1, b1);\n        return;",
     "        RadiusVecGateScan<DD>(a, qs0, qs1, a0, b0, a1, b1);\n        RadiusNqLadder(a, qs0, qs1);\n        return;"),
    ("            if (RadiusGridScan<DD, true>(a, qs0, qs1, a0, b0, a1, b1)) { return; }",
     "            if (RadiusGridScan<DD, true>(a, qs0, qs1, a0, b0, a1, b1)) {\n                RadiusNqLadder(a, qs0, qs1); return;\n            }"),
    ("        RadiusVecGateScanHalf<DD>(a, qs0, qs1, a0, b0, a1, b1);\n        return;",
     "        RadiusVecGateScanHalf<DD>(a, qs0, qs1, a0, b0, a1, b1);\n        RadiusNqLadder(a, qs0, qs1);\n        return;"),
    ("        RadiusRunRangeBlocked<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1);\n        return;",
     "        RadiusRunRangeBlocked<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1);\n        RadiusNqLadder(a, qs0, qs1);\n        return;"),
]

files = ["op_kernel/radius.cpp", "op_kernel/radius_tiling.h", "op_kernel/tiling_key_radius.h", "op_host/radius.cpp"]
if os.path.isdir(DST):
    raise SystemExit("目标目录已存在，拒绝覆盖：" + DST)
os.makedirs(DST)
for f in files:
    d = os.path.join(DST, f)
    os.makedirs(os.path.dirname(d), exist_ok=True)
    shutil.copyfile(os.path.join(SRC, f), d)

p = os.path.join(DST, "op_kernel/radius.cpp")
txt = io.open(p, encoding="utf-8", newline="").read()
assert "\r\n" not in txt
assert txt.count(ANCHOR_FUNC) == 1
txt = txt.replace(ANCHOR_FUNC, FUNC.lstrip("\n") + ANCHOR_FUNC)
for old, new in PAIRS:
    c = txt.count(old)
    assert c == 1, "锚点命中 %d 次: %s" % (c, old.strip()[:60])
    txt = txt.replace(old, new)

io.open(p, "w", encoding="utf-8", newline="").write(txt)
b = io.open(p, "rb").read()
assert b"\r\n" not in b
assert txt.count("RadiusNqLadder") == 6, "梯子调用点 %d 个（应为 1 定义 + 5 调用）" % txt.count("RadiusNqLadder")
print("md5  =", hashlib.md5(b).hexdigest().upper())
print("字节 =", len(b), "(v648 = 145732, Δ=%+d)" % (len(b) - 145732))
