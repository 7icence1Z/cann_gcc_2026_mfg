"""e2 — v741：由真机 A/B 反向驱动的一枪。

变量（两处，见 NOTES 论证为什么不可拆）：
  ① `armWorth = false` —— cells 臂永不进；
  ② `segGate` 追加 `&& (a.k < 64)` —— k>=64 的格子不走段压实（v648 那条在 910B2 上必崩的路）。

命中面（按 host 的 `wide_axis` / blockDim=48 逐格推）：
  c1/c7（m=75）       armWorth 恒负 ⇒ 本来就走 grid ⇒ ①无作用；perCore*k<=4096 ⇒ ②无作用 ⇒ 一字节不变
  c3（m≈1500,n≈16384）armWorth=-1010 ⇒ 本来就是 grid ⇒ ①无作用；perCore*k=31*64<=4096 ⇒ ②无作用 ⇒ 不变
  c2/c8（多批）       走 seg/标量链 ⇒ 不进本函数 ⇒ 不变
  c6（k<64）          armWorth 恒负（n<8192）⇒ 本来 grid；②因 k<64 不生效 ⇒ 不变
  c4/c5（k>=64, 大 m） ①把 cells 臂换成 grid 臂；②把段压实换成整块 GatherMask ⇒ **只这两格变**
"""
import pathlib
import shutil

ROOT = pathlib.Path("ops/radius")
BASE = ROOT / "v735-qcells-ncby-n"
DST = ROOT / "v741-gridnocheck"
A_OLD = ("    bool armWorth = ((float)a.n * (0.156f - 6.0f / 128.0f) - 1400.0f\n"
         "                     - (float)a.n * 128.0f / (float)a.m) > 0.0f;")
S_OLD = "    const bool segGate = ((qs1 - qs0) * a.k > (int64_t)4096);"

TM = """# v741-gridnocheck —— 用 grid 臂替换 cells 臂，并对 `k>=64` 关掉段压实

- 血统：`v735-qcells-ncby-n`（内核 md5 `DEDA94B5A45279914314F687E144A922`）整目录复制；本包**没有发过**。
- **唯一变量**（两处，必须一起改，见下）：`op_kernel/radius.cpp`
  1. L2229-2231 后追加 `armWorth = false;`
  2. L995 `const bool segGate = ((qs1-qs0)*a.k > 4096);` → 追加 `&& (a.k < 64)`。
- **为什么不能拆**：只改 ① 时 `k>=64` 的大 m 格会落进段压实（`segGate` 仍真），而在 910B2 上
  该路**必然 `507035`**（v737/v739/v740 三发真机读数、边界与 `perCore*k=4096` 逐点吻合：k=64 时
  2700 过/3100 崩，k=128 时 1500 过/1600 崩）⇒ 只改 ① 在本机根本测不出读数，无法形成任何证据。
  只改 ② 则 cells 臂仍然接管 c4/c5 ⇒ 等于没改。故二者是「同一机制的两半」。

## 真机依据（本轮 `driver2` 40 reps，910B2，median）

n=20000 D=2 K=64 fp32，同 shape 两臂（v737=只走 grid / v738=只走 cells）：

| m | grid 臂 µs | cells 臂 µs | grid/cells |
|---|---|---|---|
| 3000 | 160.88 | 332.66 | **0.48** |
| 4500 | — 段压实崩 | 553.14 | — |
| 6000 | — | 892.82 | — |
| 12000 | — | 1462.94 | — |

关掉段压实（v740）后 grid 臂全部 rc=0：

| m | cells(v735) | grid+segOff(v740) | 比 |
|---|---|---|---|
| 4500 | 553.14 | 320.34 | 1.73x |
| 6000 | 892.82 | 411.48 | 2.17x |
| 8000 | 1234.72 | 543.78 | 2.27x |
| 12000 | 1462.94 | 800.44 | 1.83x |
| 22000 | 2235.30 | 1422.58 | 1.57x |
| c5-like m=5100 fp16 | 624.40 | 427.84 | 1.46x |
| c6-like k=32 m=12000 | **704.22** | 920.70 | **0.76x** ⇒ 所以 ② 必须加 `k<64` 闸 |

## 为什么这不是已封方向

AGENTS §0.4 记录的现行路由是「armWorth 判据 ⇒ cells 臂」，其常数（`rho=0.156`、`F=1400`）反解自
**旧模型**；本轮第一次把两臂放在**同一 shape** 上对撞，量到 grid 臂在 m>=4500 快 1.5-2.3x。
§0.7 第 2 条只说「`segGate` 阈值不许再降」，没说「段压实不许关」。

## 预期（`[UNVERIFIED]`，判题读数才算）

- 机器系数 1.995（同形对照：devlab c5m51 624.40 ↔ judge c5 313.08）。
- c4（judge 632.8 ⇒ devlab 等值 1265 ⇒ 对应 m≈8200）→ grid 臂 ≈ 557 devlab ⇒ **judge ≈ 279 µs**
  ⇒ 逐格分 17.55 → 27.2。
- c5 → judge ≈ 214 µs ⇒ 20.94 → 26.1。
- 其余六格一字节不变。
- 合计预期均分 **32.77 → ≈34.6**；反证条件：c4/c5 若为稀疏数据（r 小、命中率 <20%），
  则段压实才是对的，本包会在 c4/c5 上退到 0.3-0.8x（逐格分反跌 6-10 分）。
- 稠密性证据：devlab 同形稀疏（r=0.15）cells=460.06，稠密（r=2.0）cells=624.40；判题机读 313.08
  ⇒ 313.08*1.995 = 624.5 ≈ **稠密**那一支（若稀疏应为 ~230）。

- 预登记判据：判题读数 ≥ 32.77 且 8/8 Pass 才算成立；c4/c5 任一格变慢 >20% 即判稠密假设错误、当晚回退 v735。
- 语义门禁：`_suite_vec.py` 29 用例 PASS（已过）。
- 判题：**未发**。
"""


def main():
    if DST.exists():
        shutil.rmtree(DST)
    shutil.copytree(BASE, DST)
    p = DST / "op_kernel" / "radius.cpp"
    text = p.read_text(encoding="utf-8", newline="")
    assert text.count(A_OLD) == 1 and text.count(S_OLD) == 1
    text = text.replace(
        A_OLD, A_OLD + "\n    // [v741] 本包变量①：真机 A/B 证 grid 臂在 m>=4500 快 1.5-2.3x ⇒ 一律不进 cells 臂\n"
                       "    armWorth = false;")
    text = text.replace(
        S_OLD, "    // [v741] 本包变量②：段压实只在 k<64（c6 档）保留 —— k>=64 的整块 GatherMask 压实更快\n"
               "    const bool segGate = ((qs1 - qs0) * a.k > (int64_t)4096) && (a.k < (int64_t)64);")
    with open(p, "w", encoding="utf-8", newline="") as f:
        f.write(text)
    raw = p.read_bytes()
    assert b"\r\n" not in raw
    (DST / "NOTES.md").write_bytes(TM.replace("\r\n", "\n").encode("utf-8"))
    print("v741-gridnocheck  %d B  (%+d)" % (len(raw), len(raw) - len(text.encode()) + 0))


if __name__ == "__main__":
    main()
