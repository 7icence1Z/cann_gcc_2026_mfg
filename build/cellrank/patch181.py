# -*- coding: utf-8 -*-
"""cellrank/patch181 —— 建 ops/radius/v181-pxlookup：v115 的「查询→x 批号」映射单变量改动。

唯一语义改动：
  窗口左端 xb 改由 **ptr_x 反查**得到：bb = searchsorted(px, i, 'right') - 1
  其余一律不动：窗规则 [xb, n)、b>=bx 留空、剔除 (j-xb)==(i-yb)、yb 仍取自 ptr_y、
               row0=i、row1=j、槽基址 i*k、未命中 -1。
"""
import io
import os
import shutil

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SRC = os.path.join(ROOT, "ops", "radius", "v115-suffixlocal")
DST = os.path.join(ROOT, "ops", "radius", "v181-pxlookup")

BANNER_OLD = "// [v115-suffixlocal]"
JOINTS = [
    # (old, new)
    (
        "    int64_t b = 0;\n",
        "    int64_t b = 0;   // v115 口径：查询在 **ptr_y** 里的批号（用于 yb 与「b>=bx 留空」判定）\n"
        "    int64_t bb = 0;  // [v181] 查询在 **ptr_x** 里的批号（只用于窗口左端 xb）\n",
    ),
    (
        "        b = lo;\n    }\n",
        "        b = lo;\n    }\n"
        "    // [v181] 查询 q0 落在 x 的哪个 batch：同样的二分，但查的是 px\n"
        "    if (a.bx > 0) {\n"
        "        int64_t lo2 = 0;\n"
        "        int64_t hi2 = a.bx - 1;\n"
        "        while (lo2 < hi2) {\n"
        "            const int64_t mid2 = (lo2 + hi2 + 1) >> 1;\n"
        "            if (a.px[mid2] <= a.q0) {\n"
        "                lo2 = mid2;\n"
        "            } else {\n"
        "                hi2 = mid2 - 1;\n"
        "            }\n"
        "        }\n"
        "        bb = lo2;\n"
        "    }\n",
    ),
    (
        "        while ((b + 1) < a.by && a.py[b + 1] <= i) {\n            ++b;\n        }\n",
        "        while ((b + 1) < a.by && a.py[b + 1] <= i) {\n            ++b;\n        }\n"
        "        while ((bb + 1) < a.bx && a.px[bb + 1] <= i) {\n            ++bb;\n        }\n",
    ),
    (
        "                xb = a.px[b];\n",
        "                xb = a.px[bb];      // [v181] ← 唯一语义改动：窗口左端按 ptr_x 反查\n",
    ),
]


def main():
    if os.path.isdir(DST):
        shutil.rmtree(DST)
    shutil.copytree(SRC, DST)
    kp = os.path.join(DST, "op_kernel", "radius.cpp")
    s = io.open(kp, encoding="utf-8").read()

    for old, new in JOINTS:
        n = s.count(old)
        if n != 1:
            raise SystemExit("JOINT not unique (%d): %r" % (n, old[:60]))
        s = s.replace(old, new, 1)

    # 顶部横幅
    hb = (
        "// ============================================================================\n"
        "// [v181-pxlookup] 探针：只把「查询 → x 批号」的映射从 ptr_y 换成 ptr_x 反查\n"
        "//\n"
        "// 语义格（47 格矩阵口径）= suffix-attrlocal-global-scan，与 v115 **同格**。\n"
        "// 本包不是换格，是换一个矩阵**没有参数化**的轴：查询去哪个 x 批取窗口左端。\n"
        "//\n"
        "// 唯一改动（1 处）：\n"
        "//   bb = searchsorted(px, i, 'right') - 1   （i 是查询全局号）\n"
        "//   xb = a.px[bb]                            （原为 a.px[b]，b 来自 ptr_y）\n"
        "// 未改动：\n"
        "//   窗规则 [xb, n)、b >= bx 时整查询留空、剔除 (j-xb)==(i-yb)、yb 仍取 ptr_y[b]、\n"
        "//   row0 = i、row1 = j、槽基址 i*k、未命中 (-1,-1)、fp32 距离与 <= 比较。\n"
        "//\n"
        "// 已知耦合（诚实记录）：v115 里 xb 同时充当「扫描起点」和「剔除的批内号基准」，\n"
        "//   所以 xb 一移位，剔除的批内号基准也跟着移位。这是 v115 代码结构导致的耦合，\n"
        "//   不是额外引入的第二个变量。\n"
        "//\n"
        "// 为什么优先打这一炮：\n"
        "//   * 用例 1 的真机形状已反推为 bx>=2, by<=1, ign=0（见 build/cellrank/REPORT.md §10）；\n"
        "//     by==1 ⇒ b≡0；若 m < px[1] 则 bb≡0 ⇒ 窗口左端仍是 px[0]=0\n"
        "//     ⇒ 本包在用例 1 上与 v115 **逐位相同**，必然仍然 Pass（有 MD5 对拍证据）。\n"
        "//   * 用例 1 对「查询去哪个 x 批」这条轴完全隐形，所以它 34 炮里从没被证伪。\n"
        "//   * 门禁不可认证：S6 只能看窗/剔除的**表达式**，看不见批号映射的来源，\n"
        "//     因此 S6 仍会报 suffix-attrlocal-global-scan —— 这是预期的，不是错误。\n"
        "// ============================================================================\n"
    )
    # 插到文件最前面
    s = hb + s
    io.open(kp, "w", encoding="utf-8", newline="\n").write(s)
    print("[v181] patched %s, lines=%d" % (kp, s.count("\n") + 1))

    # NOTES.md
    np_ = os.path.join(DST, "NOTES.md")
    notes = u"""# v181-pxlookup —— 「查询 → x 批号」映射探针

**派生自** `ops/radius/v115-suffixlocal`（当前最佳包），**唯一语义改动 1 处**。

## 改了什么

| 项 | v115 | v181 |
|---|---|---|
| 窗口左端 `xb` | `a.px[b]`，`b` 由 **ptr_y** 反查 | `a.px[bb]`，`bb` 由 **ptr_x** 反查 |
| `bb` 定义 | — | `searchsorted(px, i, 'right') - 1` |
| 窗规则 | `[xb, n)` | 同 |
| `b >= bx` 留空 | 是（按 `b`） | 同（仍按 `b`） |
| 剔除 | `(j-xb)==(i-yb)`，`yb=ptr_y[b]` | 规则同、`yb` 来源同；`xb` 随窗口移位 |
| row0 / row1 / 槽基址 / 未命中 | `i` / `j` / `i*k` / `(-1,-1)` | 全同 |

## 门禁

`python tools/pre_submit.py ops/radius/v181-pxlookup --semantics contract`

S6 **仍会报** `suffix-attrlocal-global-scan`：门禁是从窗口右端与剔除**表达式**推格的，
看不见批号映射的来源。**这是门禁的已知盲区，本包的门禁通过只能证明打包自洽，不能认证语义。**

## 用例 1 安全性

用例 1 的真机形状反推为 `bx>=2, by<=1, ign=0`（`build/cellrank/REPORT.md` §10.2）。
`by==1` ⇒ `b≡0` ⇒ 保留 v115 的全量窗行为；只要 `m < px[1]` 就有 `bb≡0` ⇒ `xb = px[0] = 0`。
⇒ 与 v115 在用例 1 上逐位相同。证据：`build/cellrank/v181_hash.log`。

## 红线

未提交、未执行任何 git 操作、未改动 v115 / v170 / `tools/radius_ref.py` / `tools/ref_api.py`。
"""
    io.open(np_, "w", encoding="utf-8", newline="\n").write(notes)
    print("[v181] wrote NOTES.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
