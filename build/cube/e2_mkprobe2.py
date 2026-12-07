"""e2 — v739：`armWorth=false` **且**把 `RadiusBucketScan` 那条调用整段 #if 0 掉。

用途：v737（只关 armWorth）在 m>=4500 时 rc=507035。这条路径上有两个候选：
  ① `RadiusBucketScan`（v504 的 F2 一维桶臂）  ② `RadiusGridScan`（稠密网格臂）
v739 关掉 ① 后若仍然 507035 ⇒ 越界在 ②（grid 臂）；若 PASS ⇒ 越界在 ①，且 grid 臂在大 m 可用。
"""
import pathlib
import shutil

ROOT = pathlib.Path("ops/radius")
BASE = ROOT / "v737-probe-armoff"
DST = ROOT / "v739-probe-f2off"
OLD = """#ifndef V504_F2_OFF
        if (RadiusBucketScan<DD>(a, qs0, qs1, a0, b0, a1, b1)) { return; }
#endif"""

TM = """# v739-probe-f2off —— 定位 `armWorth=false` 路径上的 507035 越界（**只上真机，不进判题**）

- 血统：`v737-probe-armoff`（= v735 + `armWorth=false`），本包在它之上再改一处。
- **唯一变量**：`op_kernel/radius.cpp` 里把 `RadiusBucketScan` 的调用整段 `#ifndef V504_F2_OFF ... #endif`
  换成 `#if 0 ... #endif`（即 **F2 一维桶臂完全编掉**）。
- 与 v737 一起构成二分：v737 崩 / v739 不崩 ⇒ 越界在 `RadiusBucketScan`；两者都崩 ⇒ 在 `RadiusGridScan`。
- 判题：**未发**。
"""


def main():
    src = BASE / "op_kernel" / "radius.cpp"
    text = src.read_text(encoding="utf-8", newline="")
    assert text.count(OLD) == 1, "anchor"
    if DST.exists():
        shutil.rmtree(DST)
    shutil.copytree(BASE, DST)
    new = "#if 0   // [v739-probe-f2off] 真机二分：把 F2 桶臂整段编掉\n" \
          "        if (RadiusBucketScan<DD>(a, qs0, qs1, a0, b0, a1, b1)) { return; }\n" \
          "#endif"
    text2 = text.replace(OLD, new)
    p = DST / "op_kernel" / "radius.cpp"
    with open(p, "w", encoding="utf-8", newline="") as f:
        f.write(text2)
    raw = p.read_bytes()
    assert b"\r\n" not in raw
    (DST / "NOTES.md").write_bytes(TM.replace("\r\n", "\n").encode("utf-8"))
    print("v739-probe-f2off  %d B  (%+d)" % (len(raw), len(raw) - len(text.encode())))


if __name__ == "__main__":
    main()
