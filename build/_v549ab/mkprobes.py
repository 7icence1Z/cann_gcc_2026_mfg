# -*- coding: utf-8 -*-
"""生成 c1 五段递减链的 4 个「只删不增」探针内核（P1/P2/P3/P4）。

基线 = ops/radius/v592-bdknob/op_kernel/radius.cpp（内核 md5 578A5F72… = v574，
host 侧带 RADIUS_RDIM 旋钮 ⇒ 探针与 P0 用同一套 blockDim 控制）。
每个探针只在一处插入返回/跳过，源文件写到 build/_v549ab/probes/pN.cpp。
"""
import io
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")

BASE = "ops/radius/v592-bdknob/op_kernel/radius.cpp"
OUT = "build/_v549ab/probes"
src = io.open(BASE, encoding="utf-8").read()

A1 = (
    "                                      int64_t a0, int64_t b0, int64_t a1, int64_t b1) {\n"
    "    // ===== [v431"
)
A2 = (
    "    // 布局：`oIX` 槽位（NB*4 B）**保留不删**"
    "（基线 v355 的同一条理由：动布局会一次性改变所有槽地址）。\n"
    "\n"
    "    for (int64_t qbase = qs0;"
)
A3 = "        // ---- 空槽收尾：(-1,-1)（第 125 炮定案，v332 同口径）----"
A4 = "__aicore__ inline void KernelRadius<DT_X>::Process() {"

I1 = (
    "                                      int64_t a0, int64_t b0, int64_t a1, int64_t b1) {\n"
    "    // [P1 · 只删不增] 进 `RadiusGridScan` 立刻返回 true（= 认领本臂但什么都不做）。\n"
    "    //   P1 量的是「平台地板 + 框架唤醒 + GET_TILING_DATA 那次 GM->UB DMA + 进本函数」。\n"
    "    return true;\n"
    "    // ===== [v431"
)
I2 = (
    "    // 布局：`oIX` 槽位（NB*4 B）**保留不删**"
    "（基线 v355 的同一条理由：动布局会一次性改变所有槽地址）。\n"
    "    // [P2 · 只删不增] 造表完立刻返回 ⇒ P2 − P1 = 造表（每核 ntab 次标量 SetValue + 屏障）。\n"
    "    return true;\n"
    "\n"
    "    for (int64_t qbase = qs0;"
)
I3 = (
    "        // [P3 · 只删不增] 本 chunk 扫描完成、写回之前继续下一 chunk（`continue` 同时跳过\n"
    "        //   空槽 (-1,-1) 铺写与攒批 flush）⇒ P3 − P2 = 扫描（载入 + d2 + CompareScalar + 压实 + 取值写回）。\n"
    "        continue;\n"
    "        // ---- 空槽收尾：(-1,-1)（第 125 炮定案，v332 同口径）----"
)
I4 = (
    "__aicore__ inline void KernelRadius<DT_X>::Process() {\n"
    "    // [P4 · 只删不增] 空核：`Process()` 第一行返回（平台地板参考）。\n"
    "    return;"
)

JOBS = [("p1", A1, I1), ("p2", A2, I2), ("p3", A3, I3), ("p4", A4, I4)]

os.makedirs(OUT, exist_ok=True)
import hashlib

for name, anchor, repl in JOBS:
    c = src.count(anchor)
    if c != 1:
        print("FAIL %s anchor count=%d" % (name, c))
        sys.exit(1)
    out = src.replace(anchor, repl)
    p = os.path.join(OUT, name + ".cpp")
    io.open(p, "w", encoding="utf-8", newline="").write(out)
    print(
        "%s  %d -> %d B  md5=%s"
        % (
            name,
            len(src.encode("utf-8")),
            len(out.encode("utf-8")),
            hashlib.md5(out.encode("utf-8")).hexdigest().upper(),
        )
    )

# 逐点复核：每个探针与基线只差一个 hunk
import difflib

for name, _, _ in JOBS:
    b = io.open(os.path.join(OUT, name + ".cpp"), encoding="utf-8").read()
    d = [
        l
        for l in difflib.unified_diff(
            src.split("\n"), b.split("\n"), "base", name, n=0, lineterm=""
        )
        if l.startswith(("+", "-")) and not l.startswith(("+++", "---"))
    ]
    print("  %s diff: -%d line(s) +%d line(s)" % (name, len([x for x in d if x[0] == "-"]), len([x for x in d if x[0] == "+"])))
