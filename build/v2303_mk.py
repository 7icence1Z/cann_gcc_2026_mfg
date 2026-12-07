# -*- coding: utf-8 -*-
# [arch-c6-newgrid] v2303-c6-sp512-qs：c6（CSR kW 档）两条门放宽（都 gated on kW）。
#   ① spOK 的「点太少不值得整池排序」启发门 real >= 64 -> kW 档 16
#   ② qsWant 的「每格查询数少才逐查询排」意向门 qn < 8 -> kW 档不限
import hashlib
import io
import os
import shutil

ROOT = r"D:\cann_gcc_2026_mfg"
PARENT = os.path.join(ROOT, "ops", "radius", "v2285-c3-c6-combo")
PKG = os.path.join(ROOT, "ops", "radius", "v2303-c6-sp512-qs")
FILES = [
    ("op_host/radius.cpp", "3a9117f4cbec71b55c9dc38203abcd38"),
    ("op_kernel/radius.cpp", "a21eed8a55453ac887c274c32addc31c"),
    ("op_kernel/radius_tiling.h", "1036a15004028cf2b3069319c56a7618"),
    ("op_kernel/tiling_key_radius.h", "afada4ae46bf3485043760dd0bd40bde"),
]

OLD_SPOK = ("            bool spOK = useHalo ? true : ((qn >= 2) && (real >= 64) && "
            "(al64 <= (int32_t)RadiusCsrUB<DD>::nmax));")
NEW_SPOK = (
    "            // ===== [v2303 · 改动 ①] kW 档（= c6）放开\"点太少不值得整池排序\"启发门 =====\n"
    "            //   [实测] build/v2303_qn.py（bn=40，c6 真形状）逐格打印：c6 每格池长 `al64` 只有\n"
    "            //     {64, 128}（p50=128，max=128），而 `RadiusCsrUB<2>::nmax = 1024` ⇒ **`spNmax = 256`\n"
    "            //     根本不是瓶颈**（判题机 256 也 >= 128）。真正的门是 `real >= 64`：判题 n∈[4096,8192)、\n"
    "            //     C=1024 ⇒ 每格平均 4~8 点 ⇒ 3x3 窗口 `real ≈ 36~72`，**大量格卡在 64 以下**\n"
    "            //     ⇒ spOK 结构性关闭（n=4096 口径实测 spOK=0、12288 条查询全标量）。\n"
    "            //   [为什么安全] `al64 = roundup64(used)` 只决定排序长度（64/128，均可 32 粒度排）；\n"
    "            //     `qn >= 2` 门保留（单查询格走逐查询臂更省）。非 kW 档仍用 64，逐字不变。\n"
    "            bool spOK = useHalo ? true : ((qn >= 2) && (real >= (kW ? 16 : 64)) && "
    "(al64 <= (int32_t)RadiusCsrUB<DD>::nmax));")

OLD_QS = ("            const bool qsWant = (qn < 8) && (al64 >= 512) && (!a.ignSame) && (!useHalo);")
NEW_QS = (
    "            // ===== [v2303 · 改动 ②] kW 档放开逐查询 96-lane 排序的两道意向门 =====\n"
    "            //   [实测] 同一发逐格打印：c6 每格 `qn` = 1..29、**p50 = 11~15** ⇒ 原门 `qn < 8` 只在\n"
    "            //     ~6% 的查询上成立（n=4096 口径 766/12288；v2295 只帮到这部分，判题机上等于没改）；\n"
    "            //     另一半门 `al64 >= 512` 对 c6 永假（池只有 64/128）。\n"
    "            //   [为什么安全] 96-lane 臂是**逐查询**的（nhx<=96 容量门不变），与 qn 无关；两门原本只是\n"
    "            //     \"该用整池排序\"的启发式。非 kW 档沿用原表达式，逐字不变。\n"
    "            const bool qsWant = (kW || ((qn < 8) && (al64 >= 512))) && (!a.ignSame) && (!useHalo);")

NOTES = u"""# v2303-c6-sp512-qs —— c6（CSR kW 档）两条意向门放宽：小池也整池排、多查询也逐查询排

> 包名沿用 lead 指定的 `sp512-qs`，但**没有**抬 `spNmax`（见 §0：实测证明它不是瓶颈，抬它反而会用
> 一个从未验证过的排序长度）。真正动的是两道**启发式门**。

## 血统
父包 `v2285-c3-c6-combo`：
- `op_kernel/radius.cpp` 349 507 B md5 `a21eed8a55453ac887c274c32addc31c`
- `op_host/radius.cpp` md5 `3a9117f4cbec71b55c9dc38203abcd38`（未动）
- `op_kernel/radius_tiling.h` md5 `1036a15004028cf2b3069319c56a7618`（未动）
- `op_kernel/tiling_key_radius.h` md5 `afada4ae46bf3485043760dd0bd40bde`（未动）

## §0 先纠正一条账：`spNmax` 不是 c6 的瓶颈
`RadiusSortCalib`（L3859-3902）只测三档：256（校准）→ 96（`ok96`）→ **1024**；
1024 失败就 `return 256`（L3899），**512 从未被测**。判题机 DD=2 落在 `spNmax = 256`。
但 `build/v2303_qn.py` 逐格实测（bn=40、c6 真形状）：**c6 每格池长 `al64` 只有 {64, 128}（p50=128，max=128）**
⇒ `256` 也远远够 ⇒ **`spNmax` 不是门**，抬到 512/1024 只会让某些格用上"1024 腿已被判失败"的同类长度，
风险大于收益，本包不动它。
真正的两道门是 `real >= 64`（点太少不排池）与 `qn < 8`（查询太多不逐查询排）。

## §1 唯一变量（两处，都在 `RadiusGlobalCSR` 内，都被 `kW` 夹住）
`kW = ((a.k & 7) != 0)`（L4208）；入口 L4208/L4220-4221 已把 kW 钉成
`D=2 ∧ fp32 ∧ 9<=k<=31 ∧ 4096<=n<=8192`，host `csr_shaped`（L104-112）逐条镜像 ⇒ **kW ⟺ c6 这一类 shape**。

```cpp
// ① spOK（整池排序）的启发门：点太少就不值得排
- bool spOK = useHalo ? true : ((qn >= 2) && (real >= 64) && (al64 <= nmax));
+ bool spOK = useHalo ? true : ((qn >= 2) && (real >= (kW ? 16 : 64)) && (al64 <= nmax));

// ② qsWant（逐查询 96-lane 排序）的两道意向门
- const bool qsWant = (qn < 8) && (al64 >= 512) && (!a.ignSame) && (!useHalo);
+ const bool qsWant = (kW || ((qn < 8) && (al64 >= 512))) && (!a.ignSame) && (!useHalo);
```

## §2 为什么这两条是真肉（逐格实测，bn=40，父包）
| 用例 | 格数 | Σqn | `qn<8` 的查询 | `qn>=8` 的查询 | 父 spOK 覆盖 | 父 qsArm | **父必走标量** |
|---|---|---|---|---|---|---|---|
| k12 n4096 m12288 | 1059 | 12288 | 766 | 11522 | 0 | 0 | **12288（100%）** |
| k12 n8192 m12288 | 1060 | 12288 | 725 | 11563 | 9095 | 0 | **3193（26%）** |
| k17 n6000 m12288 | 1061 | 12288 | 775 | 11513 | 755 | 0 | **11533（94%）** |
| k30 n8192 m16128 | 1060 | 16128 | 198 | 15930 | 12029 | 0 | **4099（25%）** |
- `qn` 分布：min 1、**p50 = 11~15**、max 24~29 ⇒ 原门 `qn < 8` 只覆盖 ~6% 的查询（**`v2295` 就只帮到这部分**）。
- `al64` 分布：{64, 128} ⇒ 原门 `al64 >= 512` 对 c6 永假。
- `real` 分布（3x3 窗口点数和）：判题 `C=1024`、`n∈[4096,8192)` ⇒ 平均每格 4~8 点 ⇒ `real≈36~72`
  ⇒ 大量格卡在 `>= 64` 门下 ⇒ spOK 关闭 ⇒ 逐查询标量插入排序（每命中 ≥2 次 UB 标量读 = 7.4 cycle/次，`OPLAW §2`）。
- 两处改动合起来的目标：**c6 的标量插入排序查询数 12288 → ≈0**（§4 实测）。

## §3 本地门禁
- `python -B build/v2202_suite/run_suite.py v2303-c6-sp512-qs` ⇒ 见「本地读数」段（34 用例）。
- `python -B build/v2303_qn.py`（逐格 qn/al64/spOK/qsArm + `scal_q`）⇒ 见「本地读数」段。
- `python -B build/v2295_probe.py A`（51 格 c6 真形状 × gold 对拍）⇒ 见「本地读数」段。

## §4 预登记判据（`[UNVERIFIED]`，本机无 NPU）
- 机制判据（本地可验）：`scal_q`（既非 spOK 也非 qsArm 的查询数）在 c6 矩阵上 **≈0**，且 51 格 `gold` 逐字节 diff=0。
- 平台判据：c6 **< 150 µs 才算显著成功**（`>= +0.5` 均分）；`110~140 µs` 为符合预期；
  `>=170 µs` 视为无效；c6 RE/WA 或 `prec != 1` 视为作废。
- 其余七格必须与 `v2285` 同量级：改动被 `kW` 夹在 `!SMALL_US && USE_CSR` 的 TU 内
  ⇒ µs 四格（`SMALL_US=1`）与 c3/c4/c5（`kW=false`）指令序列不变。

## §5 与 `v2295-c6-qsmall` 的关系
`v2295` 只放开了 `qsWant` 的 `al64` 门（`(al64>=512) || kW`），实测只覆盖 ~6% 的查询
（`qn>=8` 的 94% 仍被挡）⇒ 平台读数大概率无感。本包是它的**替代版**（若两者并发审核，**以本包为准**）。

## 本地读数
（生成后回填）
"""


def md5(p):
    h = hashlib.md5()
    with open(p, "rb") as f:
        h.update(f.read())
    return h.hexdigest()


def main():
    for rel, want in FILES:
        got = md5(os.path.join(PARENT, rel))
        assert got == want, "%s md5 %s" % (rel, got)
    kp = os.path.join(PARENT, "op_kernel", "radius.cpp")
    txt = io.open(kp, encoding="utf-8", newline="").read()
    for old, new in ((OLD_SPOK, NEW_SPOK), (OLD_QS, NEW_QS)):
        assert txt.count(old) == 1, "anchor %d: %s" % (txt.count(old), old[:50])
        txt = txt.replace(old, new)
    if not os.path.isdir(PKG):
        os.makedirs(PKG)
    for rel, _ in FILES:
        src = os.path.join(PARENT, rel)
        dst = os.path.join(PKG, rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        if rel == "op_kernel/radius.cpp":
            with io.open(dst, "w", encoding="utf-8", newline="\n") as f:
                f.write(txt)
        else:
            if os.path.exists(dst):
                os.remove(dst)
            shutil.copy2(src, dst)
    with io.open(os.path.join(PKG, "NOTES.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write(NOTES)
    tot = 0
    for rel, _ in FILES:
        b = open(os.path.join(PKG, rel), "rb").read()
        tot += len(b)
        assert b"\r\n" not in b and not b.startswith(b"\xef\xbb\xbf"), rel
        print("%-32s %7d B md5 %s" % (rel, len(b), hashlib.md5(b).hexdigest()))
    print("TOTAL %d B (<=386000)" % tot)
    assert tot <= 386000
    print("OK v2303-c6-sp512-qs")


main()
