"""e2 — v740：`armWorth=false` + `segGate=false`。

假设链（全部来自本轮真机读数）：
  * `armWorth=false`（v737）在 n=20000 上 m>=4500 崩 507035，m=3000 正常；
  * 关掉 F2 桶臂（v739）仍崩 ⇒ 越界在 `RadiusGridScan`；
  * 崩/不崩的边界与 `segGate = (perCore*k > 4096)` 逐点吻合
    （m=3000 与 c5 的 m=1275 不崩；m>=4500、c5 的 m=5100、c6 的 m=12000 崩）。
⇒ 本包把 `segGate` 钉成 false（回到 v648 之前的「整块 GatherMask 压实」），看是否不再崩。
"""
import pathlib
import shutil

ROOT = pathlib.Path("ops/radius")
BASE = ROOT / "v735-qcells-ncby-n"
DST = ROOT / "v740-probe-grid"
A_OLD = ("    bool armWorth = ((float)a.n * (0.156f - 6.0f / 128.0f) - 1400.0f\n"
         "                     - (float)a.n * 128.0f / (float)a.m) > 0.0f;")
S_OLD = "    const bool segGate = ((qs1 - qs0) * a.k > (int64_t)4096);"

TM = """# v740-probe-grid —— 解锁 `RadiusGridScan` 在大 m 上（**只上真机，不进判题**）

- 血统：`v735-qcells-ncby-n`（md5 `DEDA94B5A45279914314F687E144A922`）整目录复制。
- **两个唯一变量**（同一件事的两半，缺一不能单独测 —— 这是复合改动的理由）：
  1. `op_kernel/radius.cpp` L2229-2231 后追加 `armWorth = false;` ⇒ 永不走 cells 臂；
  2. L995 `const bool segGate = ((qs1-qs0)*a.k > 4096);` 改成 `const bool segGate = false;` ⇒
     回退到 v648 之前的整块 `GatherMask` 压实。
- 为什么能拆：拆开测没有意义 —— 只关 1（v737）在 m>=4500 崩 507035，只关 2 则 cells 臂仍然接管
  ⇒ 永远测不到 grid 臂的大 m 行为。
- 依据：v737/v739 真机读数（崩/不崩与 `segGate` 翻转点逐点吻合）；grid 臂在 m=3000/n=20000 上
  160.88 µs，而 cells 臂同 shape 332.66 µs（**2.07x**）。
- 预期（`[UNVERIFIED]`）：若崩因是段压实路径，则本包在 m>=4500 全部 rc=0，且比 cells 臂快 ~2x。
- 判题：**未发**。
"""


def main():
    if DST.exists():
        shutil.rmtree(DST)
    shutil.copytree(BASE, DST)
    p = DST / "op_kernel" / "radius.cpp"
    text = p.read_text(encoding="utf-8", newline="")
    assert text.count(A_OLD) == 1 and text.count(S_OLD) == 1
    text = text.replace(A_OLD, A_OLD + "\n    armWorth = false;   // [v740-probe-grid] 强制不走 cells 臂")
    text = text.replace(S_OLD, "    const bool segGate = false;   // [v740-probe-grid] 回退整块 GatherMask 压实")
    with open(p, "w", encoding="utf-8", newline="") as f:
        f.write(text)
    raw = p.read_bytes()
    assert b"\r\n" not in raw
    (DST / "NOTES.md").write_bytes(TM.replace("\r\n", "\n").encode("utf-8"))
    print("v740-probe-grid  %d B" % len(raw))


if __name__ == "__main__":
    main()
