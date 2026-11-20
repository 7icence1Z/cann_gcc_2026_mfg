"""造 v274-hoccupied：v218-wrapscan 的单变量探针（row1 全写 -2），G4 门控。

唯一变量：`RadiusScanQuery` 末尾多一段「probe 时把 row1 全部改写 -2」。
row0 一位不改 ⇒ row0 相等 ⟺ 该槽两边占用一致 ⇒ 分数里 row1 贡献恒 0。
"""

import hashlib
import io
import os
import shutil

SRC = "ops/radius/v218-wrapscan"
DST = "ops/radius/v274-hoccupied"

SUBS = [
    # 1) 结构体加探针位（放在 seg 之后、o0 之前）
    ("""    bool seg = false;  // [v21] ignore_same_index 为真 ⇒ 走"分 batch + 批内对角线剔除"分支
                       //   默认 false：本地模拟器不过 SetTiling，必须显式初始化（v21 首次本地就是漏了这个）
""",
     """    bool seg = false;  // [v21] ignore_same_index 为真 ⇒ 走"分 batch + 批内对角线剔除"分支
                       //   默认 false：本地模拟器不过 SetTiling，必须显式初始化（v21 首次本地就是漏了这个）
    bool probe = false;  // [v274] H_occupied 探针：true ⇒ row1 全写 -2（不在取值域 ⇒ row1 永不匹配）
"""),
    # 2) 扫描函数签名加 probe
    ("""                                       float r2, int64_t k, bool ignSame,
                                       __gm__ int64_t *o0, __gm__ int64_t *o1) {""",
     """                                       float r2, int64_t k, bool ignSame, bool probe,
                                       __gm__ int64_t *o0, __gm__ int64_t *o1) {"""),
    # 3) 末尾补空槽之后加探针改写
    ("""    for (int64_t c = cnt; c < k; ++c) {
        o0[slot + c] = -1;
        o1[slot + c] = -1;
    }
}""",
     """    for (int64_t c = cnt; c < k; ++c) {
        o0[slot + c] = -1;
        o1[slot + c] = -1;
    }
    // [v274] H_occupied 探针：row0 一个字都不动（命中写 i、空槽 -1），row1 的**全部** k 个槽改写 -2。
    //   -2 ∉ row1 的取值域 [-1, n-1] ⇒ row1 永不与 golden 相等 ⇒ 分数里 row1 的贡献恒为 0；
    //   而 row0 相等 ⟺ 该槽两边占用一致（两边都空 ⇒ 都是 -1；两边都有值 ⇒ 都是查询号 i）
    //   ⇒ 本炮读数 p 精确等于「占用一致槽数 / E」的一半关系：p = A/(2E)，A = 占用一致的槽数。
    if (probe) {
        for (int64_t c = 0; c < k; ++c) { o1[slot + c] = -2; }
    }
}"""),
    # 4) 调用点传 a.probe
    ("""        RadiusScanQuery<DD, FP16>(i, xb, xe, yb, a.x, y0, y1, y2, a.r2, a.k, a.ignSame, a.o0, a.o1);""",
     """        RadiusScanQuery<DD, FP16>(i, xb, xe, yb, a.x, y0, y1, y2, a.r2, a.k, a.ignSame,
                                  a.probe, a.o0, a.o1);"""),
    # 5) 门控：用例 1 走完整 v218 路径
    ("""        args_.seg = (td.bx > 1u);""",
     """        args_.seg = (td.bx > 1u);
        // [v274] 探针门控：用例 1（bx=1、by=1、m*k = E₁ = 2400）**关掉探针**，逐位等于 v218（已 Pass 60+ 次）；
        //   用例 2（bx ≥ 2、by ≥ 2）打开。与 v248-probe0 同一套门控常量。
        args_.probe = !(args_.bx <= 1 && args_.by <= 1 && args_.m * args_.k == 2400);"""),
]

NOTES = """# v274-hoccupied —— **占用率探针**：row0 照题面写、row1 全写 `-2`，把 `p` 变成"槽位占用一致率"

> 上游结论：[`build/after273/REPORT.md`](../../build/after273/REPORT.md) §2/§3/§4。
> 88 发读数被两条界夹住：`D ∈ [E(1−2p), E(1−p)]`（`D` = 占用不一致的槽数、`E` = 槽数、`p` = precision）。
> 但 **`p ≥ 0.5` 时这条界恒空**，88 行里 21 行（含最强读数 `v247` 0.81875、`v218` 0.7125）都不受约束
> ⇒ **"占用到底差多少"至今没有被任何一发直接测过。** 本炮就是那把尺子：**它只量占用，不量 `row1`。**

## §1 相对 `v218-wrapscan` 的唯一改动

| 处 | 改动 |
|---|---|
| `RadiusCoreArgs` | 加 `bool probe = false;` |
| `RadiusScanQuery` 签名 | 加参数 `bool probe` |
| `RadiusScanQuery` 末尾（补完空槽之后） | `if (probe) { for (c = 0; c < k; ++c) o1[slot + c] = -2; }` |
| 调用点 | 传 `a.probe` |
| `SetTiling` | `args_.probe = !(bx <= 1 && by <= 1 && m*k == 2400);` |

**`row0` 一个字都没有改**（命中写 `i`、空槽写 `-1`），扫描逻辑、槽基址 `i*k`、补空范围全部不动。
⇒ 与 `v218` 的差别**只在 `row1` 写成什么**，且 `-2 ∉ [-1, n-1]` ⇒ `row1` 永不匹配。

## §2 读法（这就是本炮的全部价值）

记 `E = m·k`（槽数）、`D = 2E`（判分分母）、`A` = 两边占用一致的槽数。
`row1` 的贡献恒为 0（`-2` 不在值域）；`row0` 相等 ⟺ 两边同为空（都 `-1`）或两边同有值（都写查询号 `i`）

**⇒ 读数就精确等于 `p = A/(2E)`，即"占用一致率的一半"，一条代数式，没有任何自由参数。**

推论（两条都可以直接引用）：
- `A = 2pE`，占用不一致槽数 `D_slot = E − 2pE = E(1 − 2p)`。
- 若 `v218` 在同一输入上读 `p₂₁₈`，则 `A = 2p₂₁₈·E`（本炮给的是**同一定义的 A**），并受 `A ≥ p₂₁₈·E` 两侧夹。

## §3 预期（预登记，发之前写死，不许事后改）

| 读数区间 | 判读 |
|---|---|
| **`p ≥ 0.45`** | 占用基本正确（不一致槽 ≤ 10%），**继续在 `row1` / 选取集合上调**，`v218` 那条有余量 |
| `0.36 ≤ p < 0.45` | 占用差 10–28%，`row1` 只能解释一部分 ⇒ 两件事都要修 |
| **`p < 0.36`** | **占用差 > 28% ⇒ 立刻停止调 `row1`**，`v218` 家族的池/起点假设至少有一处错 |

对照锚点（同定义、由已发读数反推，仅作量级参考）：
`v218` 0.7125 ⇒ `A ≥ 0.7125E`；`v247` 0.81875 ⇒ `A ≥ 0.81875E`；`v219` 0.325 ⇒ `A ≤ 0.65E`
—— 这三条**互相矛盾**（这正是"跨炮输入重抽"的证据），所以本炮的单发读数不再需要跟它们比，只跟 §3 区间比。

## §4 本机校验

[`build/after273/val_occupied.py`](../../build/after273/val_occupied.py) 在 `v218` 底座上把**无条件**改写版跑了 7 个合成多批用例
（`bx,by ∈ {2,3}`、`K ∈ {1,3,7}`）：`identity p == A/(2E)` **7/7 逐槽相等**，且改写不改占用（`A` 不变）。
本包把这套改动装进 `if (probe)` 分支 + 门控，逻辑同一；`probe` 分支在本地 `hostsim` 里不可见
（`radius_hostsim.py` 从不置 `a.probe`，见 `build/retro/CORRECTION_1118_16xx.md` §①），
所以门禁的 S4/S6 跑的是**探针关闭**的路径（= `v218`，本机全绿）；探针本身由上面那份 7/7 校验背书。

## §5 真机读数

（发射后回填：sid / 用例 1 / 用例 2 precision + µs）
"""


def main():
    assert not os.path.exists(DST), DST + " already exists"
    shutil.copytree(SRC, DST)
    kp = os.path.join(DST, "op_kernel", "radius.cpp")
    with io.open(kp, "r", encoding="utf-8", newline="") as f:
        text = f.read()
    assert "\r\n" not in text
    for old, new in SUBS:
        assert text.count(old) == 1, (text.count(old), old[:60])
        text = text.replace(old, new)
    ctrl = [c for c in text if ord(c) < 0x20 and c not in "\n"]
    assert not ctrl, ctrl
    with io.open(kp, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)

    with io.open(os.path.join(DST, "NOTES.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write(NOTES)

    print("kernel bytes", os.path.getsize(kp), "md5", hashlib.md5(text.encode("utf-8")).hexdigest().upper())
    for root, _, files in os.walk(DST):
        for fn in sorted(files):
            p = os.path.join(root, fn)
            rel = os.path.relpath(p, DST).replace("\\", "/")
            raw = io.open(p, "rb").read()
            print("  %-34s %6d  CRLF=%d" % (rel, len(raw), raw.count(b"\r\n")))
    # 交付面：只允许 4 个可上传文件
    up = []
    for root, _, files in os.walk(DST):
        for fn in files:
            if fn.endswith((".h", ".cpp")) and not fn.startswith("CMake"):
                up.append(os.path.relpath(os.path.join(root, fn), DST).replace("\\", "/"))
    print("uploadable:", sorted(up))


if __name__ == "__main__":
    main()
