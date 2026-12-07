# -*- coding: utf-8 -*-
"""生成 v2490-arithfloor / v2491-extractfloor 两个仪器包。

血统：ops/radius/v2474-t4tab（整目录复制）。
范式：ops/radius/v2488-prepfloor（`constexpr PREP_CUT` + `if constexpr` 编译期裁段）。
本脚本把 v2488 的**三档**扩成**五档**，两个包只在 `constexpr int32_t PREP_CUT` 一行上不同。

铁律：算子源文件一律 newline='\n'；生成后自检 CRLF==0、控制字符==0、U+FFFD==0、四文件合计 < 390 000 B。
"""
import hashlib
import pathlib
import shutil

ROOT = pathlib.Path(r"D:\cann_gcc_2026_mfg")
SRC = ROOT / "ops" / "radius" / "v2488-prepfloor"       # 范式包（= v2474 + prep 三档）
PARENT = ROOT / "ops" / "radius" / "v2474-t4tab"        # 血统包
OUTS = {
    "v2490-arithfloor": 3,
    "v2491-extractfloor": 4,
}
OTHER_FILES = ["op_host/radius.cpp", "op_kernel/radius_tiling.h", "op_kernel/tiling_key_radius.h"]

HEADER_BLOCK = [
    "    //   ===== [v2490-arithfloor / v2491-extractfloor · 仪器包] 五档切点开关（靠 `if constexpr` 编译期只留一档）=====",
    "    //   本包**不跑查询**：跑到切点即 `PipeBarrier<PIPE_ALL>` → 读一个切点产物 → 写 `out[0]` → `return true`。",
    "    //   产物写回是**副作用** ⇒ 切点之前的每一段都有消费者，编译器无法当死码删除。",
    "    //     0 = a 档：prep 全跑完（造表 + 点 DMA + 解交错），return 在 prep 右边界（v2488 口径）；",
    "    //     1 = b 档：只做点 DMA（x/y 两数组），跳过造表与解交错；",
    "    //     2 = c 档：只做造表（SetValue/Duplicate/倍增），跳过点 DMA 与解交错；",
    "    //     3 = d 档 [v2490-arithfloor]：prep + **全部查询的扫描与向量算术 + CompareScalar**，",
    "    //         压实段（`-1` 预填 + `GatherMask` + 发布拷贝 / `segA` 的计数回读）**整段裁掉** ⇒ 等价于「GatherMask 之前」；",
    "    //     4 = e 档 [v2491-extractfloor]：prep + 算术 + 压实（含计数回读），",
    "    //         在**逐命中取出 + 定长写回**（魔数链 + `Cast` 加宽 + `DataCopyPad`）**之前** return。",
    "    //   ⇒ **五档只能发一种**；改档只改下面这一行常量（其余代码由 `if constexpr` 自动裁掉）。",
    "    constexpr int32_t PREP_CUT = {CUT};",
]

DEINT_GUARD = "    if constexpr (PREP_CUT == 0 || PREP_CUT >= 3) {   // [v2490/v2491] d/e 档需要解交错产物做算术源"

MEASURE_BLOCK = [
    "",
    "    //   ===== [v2490/v2491 · 仪器包] 算术地板 / 压实地板 的切点（d 档 = 3，e 档 = 4）=====",
    "    //   位置：批次循环（`for (qcur …)` + `for (q0 …)`）**全部跑完之后**、整批魔数链（`Duplicate(qv)` /",
    "    //   `Cast(o1i,cS)` / 魔数链 5 条 / `Cast(o0i,ft)`）**之前**。于是：",
    "    //     d 档（3）：prep 全跑完 + **所有查询**的 y 取点 / `Adds`×2 / `Mul` / `MulAddDst`（D=3 再加两项）/",
    "    //               `ignSame` 投毒 / `CompareScalar` 全部跑到；压实段（`-1` 预填 + `GatherMask` + 发布拷贝；",
    "    //               `segA` 支的 `GatherMask` + `selv` 计数回读 + 标量发布）由 `if constexpr (PREP_CUT < 3)` 整段裁掉。",
    "    //     e 档（4）：同上 + 压实段（`GatherMask` + 计数回读 + 发布到 `cS`/`tmpf`），",
    "    //               但在**逐命中取出 + 定长写回**（魔数链 + `Cast` 加宽 + `DataCopyPad`）之前 return。",
    "    //   ① `PipeBarrier<PIPE_ALL>`：V/MTE2/MTE3/S 全排干 ⇒「跑到那里」而不是「指令发完就退」。",
    "    //   ② 读切点产物：d 档读 `CompareScalar` 的掩码字 `mk8U[0]` 与算术输出 `d2[0]`——两者都只可能由被测",
    "    //      算链条产生 ⇒ 算术链与比较链因此**不可被优化掉**；e 档读压实后的 `cS[0]` 与 `tmpf[0]`（同证）。",
    "    //   ③ 写 `a.o0[0]`（int64 标量 GM 存，8 B、8 B 对齐）：**不可消除的副作用**；",
    "    //      不走向量/`DataCopy` 的 32 B 落盘路径 ⇒ 不需要凑 32 B，也不会触发 `ACL error 507035`。",
    "    //   ⚠️ 仪器包：`out` 全是错的 ⇒ c1 必然 WA、c2–c8 必然 `Skipped`，这是设计目标。",
    "    if constexpr (PREP_CUT >= 3) {",
    "        PipeBarrier<PIPE_ALL>();",
    "        SetFlag<HardEvent::MTE2_S>(0);",
    "        WaitFlag<HardEvent::MTE2_S>(0);",
    "        int32_t cutWord = 0;",
    "        if constexpr (PREP_CUT == 3) {",
    "            cutWord = (int32_t)mk8U.GetValue(0) ^ d2.template ReinterpretCast<int32_t>().GetValue(0);",
    "        } else {",
    "            cutWord = cS.template ReinterpretCast<int32_t>().GetValue(0)",
    "                    ^ tmpf.template ReinterpretCast<int32_t>().GetValue(0);",
    "        }",
    "        a.o0[0] = (int64_t)cutWord;",
    "        return true;",
    "    }",
]


def indented(block, n=4):
    out = []
    for ln in block:
        out.append((" " * n + ln) if ln.strip() else ln)
    return out


def build(kernel_text, cut):
    lines = kernel_text.split("\n")

    def L(n):
        return lines[n - 1]

    # ---- 锚点自检（任何一条不符就停，绝不猜测） ----
    assert L(2442).startswith("    //   ===== [v2488-prepfloor"), L(2442)[:40]
    assert L(2449) == "    constexpr int32_t PREP_CUT = 0;", L(2449)
    assert L(2545).startswith("    if constexpr (PREP_CUT == 0) {"), L(2545)
    assert L(2616) == "    PipeBarrier<PIPE_ALL>();", L(2616)
    assert L(2619) == "    int32_t prepWord = 0;", L(2619)
    assert L(2631).startswith("    a.o0[0] = (int64_t)prepWord;"), L(2631)
    assert L(2632).startswith("    return true;"), L(2632)
    assert L(2732) == "        for (int32_t t = 0; t < rem; ++t) {", L(2732)
    assert L(2737) == "            }", L(2737)
    assert L(2738) == "            if (!segA) {", L(2738)
    assert L(2743) == "            }", L(2743)
    assert L(2744) == "        }", L(2744)
    assert L(2745) == "        if (!segA) {", L(2745)
    assert L(2759).startswith("        PipeBarrier<PIPE_V>();"), L(2759)
    assert L(2760) == "        } else {", L(2760)
    assert L(2851).startswith("        WaitFlag<HardEvent::S_V>(0);"), L(2851)
    assert L(2852) == "        }", L(2852)
    assert L(2858) == "    }", L(2858)
    assert L(2859).startswith("    }   // end `for (qcur"), L(2859)
    assert L(2861).startswith("    //   ===== [v1998]"), L(2861)

    # ---- F：在批次循环之后插入切点测量块（先做，行号最高） ----
    lines[2859:2859] = list(MEASURE_BLOCK)

    # ---- E：把 `if (!segA) { … } else { … }` 整段压实块包进 `if constexpr (PREP_CUT < 3)` ----
    body = lines[2745 - 1:2852]          # 1-based 2745..2852
    newE = ["        if constexpr (PREP_CUT < 3) {    // [v2490] d 档：GatherMask 压实整段不跑（切点 = 算术 + CompareScalar）"]
    newE += indented(body)
    newE += ["        }   // [v2490] 压实段结束（d 档在此被整段裁掉）"]
    lines[2745 - 1:2852] = newE

    # ---- D：把 `-1` 预填（两分支的 Duplicate）也包进压实段的开关 ----
    bodyD = lines[2738 - 1:2743]         # 1-based 2738..2743
    newD = ["            if constexpr (PREP_CUT < 3) {    // [v2490] d 档：`-1` 预填属于压实段，同样裁掉"]
    newD += indented(bodyD)
    newD += ["            }"]
    lines[2738 - 1:2743] = newD

    # ---- C：把 prep 右边界的老测量块变成「只在 0/1/2 档生效」 ----
    bodyC = lines[2616 - 1:2632]         # 1-based 2616..2632
    newC = ["    if constexpr (PREP_CUT <= 2) {      // [v2490/v2491] d/e 档不在 prep 边界 return，继续跑查询"]
    newC += indented(bodyC)
    newC += ["    }"]
    lines[2616 - 1:2632] = newC

    # ---- B：解交错对 d/e 档要保留 ----
    lines[2545 - 1] = DEINT_GUARD

    # ---- A：三档注释/常量 → 五档 ----
    lines[2442 - 1:2449] = [s.format(CUT=cut) for s in HEADER_BLOCK]

    return "\n".join(lines)


def md5(b):
    return hashlib.md5(b).hexdigest()


def main():
    src_text = (SRC / "op_kernel" / "radius.cpp").read_text(encoding="utf-8", newline="")
    assert "\r\n" not in src_text
    assert "\ufffd" not in src_text

    report = []
    for name, cut in OUTS.items():
        dst = ROOT / "ops" / "radius" / name
        if dst.exists():
            raise SystemExit(f"目标已存在，拒绝覆盖：{dst}")
        dst.mkdir(parents=True)
        for sub in ("op_host", "op_kernel"):
            (dst / sub).mkdir(parents=True, exist_ok=True)
        # 另三文件：从血统包整目录复制（与范式包逐字节同，已验证）
        for rel in OTHER_FILES:
            shutil.copyfile(PARENT / rel, dst / rel)
        # kernel：范式包 + 五档扩展
        ktext = build(src_text, cut)
        assert "\r\n" not in ktext
        assert "\ufffd" not in ktext
        bad = [c for c in ktext if ord(c) < 0x20 and c not in "\n\t"]
        assert not bad, bad
        (dst / "op_kernel" / "radius.cpp").write_text(ktext, encoding="utf-8", newline="\n")
        # 自检
        raw = (dst / "op_kernel" / "radius.cpp").read_bytes()
        assert raw.count(b"\r\n") == 0, "CRLF != 0"
        assert b"\r" not in raw, "lone CR"
        total = 0
        for rel in ["op_kernel/radius.cpp"] + OTHER_FILES:
            total += (dst / rel).stat().st_size
        report.append((name, cut, len(raw), md5(raw), total))

    for name, cut, n, h, total in report:
        print(f"{name}: PREP_CUT={cut} kernel={n} B md5={h} 4files={total} B (<390000: {total < 390000})")


if __name__ == "__main__":
    main()
