# -*- coding: utf-8 -*-
# [arch-c6-newgrid] 生成 v2295-c6-qsmall：唯一变量 = CSR kW 档的「逐查询向量排序意向门」放宽。
# 目的：把 c6 从 O(nhx*kk) 标量插入排序切到已验证的 96-lane 向量排序臂。
import hashlib
import io
import os
import shutil

ROOT = r"D:\cann_gcc_2026_mfg"
PARENT = os.path.join(ROOT, "ops", "radius", "v2285-c3-c6-combo")
PKG = os.path.join(ROOT, "ops", "radius", "v2295-c6-qsmall")
FILES = [
    ("op_host/radius.cpp", "3a9117f4cbec71b55c9dc38203abcd38"),
    ("op_kernel/radius.cpp", "a21eed8a55453ac887c274c32addc31c"),
    ("op_kernel/radius_tiling.h", "1036a15004028cf2b3069319c56a7618"),
    ("op_kernel/tiling_key_radius.h", "afada4ae46bf3485043760dd0bd40bde"),
]

OLD = ("            const bool qsWant = (qn < 8) && (al64 >= 512) && (!a.ignSame) && (!useHalo);")
NEW = (
    "            // ===== [v2295 · 唯一变量] kW 档（= c6）也要能进逐查询 96-lane 向量排序臂 =====\n"
    "            //   [证据 1] 父包同函数 L5363-5365 自述：\"仅 kW 且 kk8 > kk 会读到真实命中 ... 而 kW 档\n"
    "            //     （c6：n <= 8192、C = 1024）的池 al64 < 512，qsArm 门恒不成立\" ⇒ c6 的每条查询都掉进\n"
    "            //     L5419 的 `for t < nhx` 标量插入排序（逐命中 `hits.GetValue` + `rw.GetValue/SetValue`，\n"
    "            //     单价 7.4 cycle，库内已测）。\n"
    "            //   [证据 2] 同函数 L4984/L4986：`spOK` 要 al64 <= spNmax(DD=2 实测 256)，`qsWant` 要\n"
    "            //     al64 >= 512 ⇒ c6 的池长必须落在 (256, 512) 才两门全空，与该注释逐字吻合。\n"
    "            //   [为什么是 kW] CSR 入口（L4208/L4220-4221）已把 kW 钉成 D=2 ∧ fp32 ∧ 9<=k<=31 ∧\n"
    "            //     4096<=n<=8192（host L104-112 逐条镜像）⇒ 在本函数体内 kW 就是 c6 这一类 shape，\n"
    "            //     不含任何格号/签名（AGENTS §5 第 7 条）。非 kW 档 al64>=512 的原行为逐字不变。\n"
    "            //   [为什么安全] 只扩\"意向门\"：真正决定走哪条排序路的是下面 L5316 的 `qsArm && nhx<=96`\n"
    "            //     与 L5371 的 `nhx<=256` 容量门；两条都是父包在判题机跑过的形态（v2051/v2112/v2281），\n"
    "            //     行内容语义逐字节等价（同一 erf 排序键 = -j ⇒ j 升序前 kk 个）。\n"
    "            const bool qsWant = (qn < 8) && ((al64 >= 512) || kW) && (!a.ignSame) && (!useHalo);"
)

NOTES = u"""# v2295-c6-qsmall —— c6（CSR kW 档）把逐查询标量插入排序换成 96-lane 向量排序

## 血统
父包 `v2285-c3-c6-combo`（本包之前最后一代 ms 四格基线）：
- `op_kernel/radius.cpp` 349 507 B md5 `a21eed8a55453ac887c274c32addc31c`
- `op_host/radius.cpp` 22 801 B md5 `3a9117f4cbec71b55c9dc38203abcd38`
- `op_kernel/radius_tiling.h` md5 `1036a15004028cf2b3069319c56a7618`
- `op_kernel/tiling_key_radius.h` md5 `afada4ae46bf3485043760dd0bd40bde`
（与 T99 `v2294-c6-fast` 同父。`v2294` 的 c6 窗口被判题证明**零效果**，因为它的第 2 条条件
`(a.k & 7) == 0` 与 c6 的硬事实 `k%8 != 0` 直接互斥，且 c6 根本不进 `RadiusRunRange`——见下文 §1。）

## 唯一变量（一处，1 个表达式）
`op_kernel/radius.cpp` `RadiusGlobalCSR` 内、原 L4986：

```cpp
- const bool qsWant = (qn < 8) && (al64 >= 512) && (!a.ignSame) && (!useHalo);
+ const bool qsWant = (qn < 8) && ((al64 >= 512) || kW) && (!a.ignSame) && (!useHalo);
```

其余字节（含 host / tiling h / tiling key）与父包逐字节相同。

## §1 c6 到底走哪条路（源码级，非推测）
- `FACTS.md §66`（host-only `tiling->spin` 尺子，8/8 Pass，`prec=1`，残差 < 4.8 µs）：
  **c6 = D=2 / f32 / `!seg` / `n∈[4096,8192)` / `m>=12288` / `k<=32 ∧ k%8!=0` / `ignSame=0`**。
- host `csr_shaped`（`op_host/radius.cpp` L104-112）含 kW 档：`dtype==FLOAT ∧ d==2 ∧ n<=8192 ∧ 9<=k<=31`
  ⇒ **`USE_CSR=1`**。kernel 入口在 `Process()` L5876-5884 先调 `RadiusGlobalCSR<2,false>`，
  成功即 `return` ⇒ **c6 = CSR kW 路径**，`RadiusTile4Scan` / `RadiusGridScan` / `RadiusQueryCells`
  在 c6 上**一次都不会执行**。
- 因此 `v2294-c6-fast` 的 c6 窗口是**双重死码**：① `(a.k & 7) == 0` 与 c6 互斥；
  ② 即便命中，c6 也早在 `Process` L5881 被 CSR 接走。这正是 T99 读数 `186.841 → 189.230` 不变的原因。

## §2 为什么改这一行（成本学）
`RadiusGlobalCSR` 第 5 阶段每处理一条查询，要把它自己的命中按 `j` 升序取前 `kk` 个。三条路：
1. 整池排序（`spOK`）——门 `al64 <= spNmax`；DD=2 平台实测 `spNmax = 256`。
2. 逐查询 96/256-lane 向量排序（`qsArm`）——门 `al64 >= 512`。
3. `L5419` 标量插入排序——兜底，**逐命中** `u.hits.GetValue` + `u.row32.GetValue/SetValue`（UB 标量 7.4 cycle）。
父包自己的注释（L5363-5365）写明 c6 的池 `al64 < 512` ⇒ 门 1、门 2 全灭 ⇒ c6 **每条查询**都走第 3 条。
按判题形状（m >= 12288、40 核 ⇒ 每核 >= 307 条查询、h≈37 命中/查询）折算，这是 c6 `186.8 µs` 里最大的一块串行税。
本包只把门 2 的「意向」对 kW 档打开；真正选路仍由既有的 `qsArm && nhx<=96` / `nhx<=256` 容量门决定。
`al64` 为 (256,512) 的其它形状目前一条都没有（host `csr_shaped` 的 kW 档就是 c6），故本改动的可达形状 = c6 一类。

## §3 预期与预登记判据（`[UNVERIFIED]`，本机无 NPU，一律未实测）
- 预期：c6 的排序账从「逐命中标量」换成「每条查询 4-8 个 <=128 lane 向量 op + 2 道屏障」
  ⇒ 只削排序这一项，**保守预期 c6 150~175 µs（1.07~1.25×）**，不承诺 < 80 µs（理由见 §5）。
- **成功**：c6 < 175 µs 且 8/8 Pass 且 `prec=1`。**显著成功**：c6 < 150 µs（>= +0.5 均分）。
- **作废**：c6 `>= 185 µs`（无收益）／c6 RE（507015/507035）／任何格 WA ／ `prec != 1`。
- 其余七格必须与 T99（`v2294-c6-fast`）逐格同量级：c1/c2/c7/c8 5~8 µs 带、c3 63.47、c4 415.8、c5 未测同族。
  本改动在 `!SMALL_US && USE_CSR` 的 TU 内、且被 `kW` 门夹住 ⇒ 对 µs 四格（`SMALL_US=1`）与
  c3/c4/c5（`kW=false`）指令序列不变；体积税 `+~1.6 KB`（0.005 µs/KB ⇒ ≈0.008 µs，噪声内）。

## §4 本地门禁读数
- `python -B build/v2202_suite/run_suite.py v2295-c6-qsmall`：见 NOTES 尾部「本地读数」段。
- **诚实边界**：本地驱动的入口是 `RadiusRunRange`（1 参版），`RadiusGlobalCSR` 由 `Process()` 调用，
  而 `Process()` 在 `[CORE-BEGIN]…[CORE-END]` **之外**、且它的 40 核 `DevSyncAll()` 语义无法在本机顺序模拟
  ⇒ **本包改动的那一行本地一次也不执行**，门禁只能证「编译通过 + 其它形状不回归」。
  这是本项目所有 CSR 改动（v2023/v2102/v2114/v2278/v2281…）共同的验证盲区，也是 v2122「507015 对齐越界」
  只能在判题机上暴露的原因。预登记判据里因此把 RE/WA 直接记为作废。

## §5 为什么这一发不承诺 < 80 µs
c6 每核 >= 307 条查询、`186.8 µs` ≈ 299 k cycle/核 ⇒ **≈ 973 cycle/查询**。本包只打掉排序那一项（估 300~450 cycle/查询）。
要进 80 µs（≈ 250 cycle/查询）必须把「查询」这一维铺进向量lane（一次处理 8~16 条查询），
而能批量查询的 `RadiusQueryCells` 在 c6 上结构性不可达：`k%8 != 0` ⇒ 行首 `i*8k` 非 64 B / 8 槽对齐
⇒ 8 槽行写回只能用 `RadiusCellExact` 的逐命中标量路（cells 的 2.05×/2.90× 全部建立在 8 槽组向量写回上）。
⇒ 那是「新算法族」量级的活（见报告 §下一步），不是一发能落地的。

## 本地读数
（生成脚本回填）
"""


def md5(p):
    h = hashlib.md5()
    with open(p, "rb") as f:
        h.update(f.read())
    return h.hexdigest()


def main():
    # 1) 父包指纹
    for rel, want in FILES:
        got = md5(os.path.join(PARENT, rel))
        assert got == want, "%s md5 %s != %s" % (rel, got, want)
    # 2) kernel 文本替换
    kp = os.path.join(PARENT, "op_kernel", "radius.cpp")
    txt = io.open(kp, encoding="utf-8", newline="").read()
    assert txt.count(OLD) == 1, "anchor count %d" % txt.count(OLD)
    txt2 = txt.replace(OLD, NEW)
    # 3) 落盘
    if not os.path.isdir(PKG):
        os.makedirs(PKG)
    for rel, _ in FILES:
        src = os.path.join(PARENT, rel)
        dst = os.path.join(PKG, rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        if rel == "op_kernel/radius.cpp":
            with io.open(dst, "w", encoding="utf-8", newline="\n") as f:
                f.write(txt2)
        else:
            if os.path.exists(dst):
                os.remove(dst)
            shutil.copy2(src, dst)
    with io.open(os.path.join(PKG, "NOTES.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write(NOTES)
    # 4) 自检
    tot = 0
    for rel, _ in FILES:
        p = os.path.join(PKG, rel)
        b = open(p, "rb").read()
        tot += len(b)
        assert b"\r\n" not in b, rel + " CRLF"
        assert not b.startswith(b"\xef\xbb\xbf"), rel + " BOM"
        print("%-32s %7d B  md5 %s" % (rel, len(b), hashlib.md5(b).hexdigest()))
    print("TOTAL %d B (ceiling 386000)" % tot)
    assert tot <= 386000
    kt = io.open(os.path.join(PKG, "op_kernel", "radius.cpp"), encoding="utf-8").read()
    assert kt.count("(al64 >= 512) || kW") == 1
    assert kt.count(NEW.split("\n")[-1].strip()) == 1
    print("lines kernel =", len(kt.split("\n")))
    print("OK v2295-c6-qsmall")


main()
