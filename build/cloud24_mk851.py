# -*- coding: utf-8 -*-
"""v851-taildup：`RadiusVecGateScan` / `RadiusVecGateScanHalf` 的每块 `Duplicate(c0/c1[/c2], VEC_FAR)`
只在**尾块**执行。

依据（逐字读源码，不是模型）：
  · fp32 版 L606-609 的注释："平面先整段填 VEC_FAR：Gather 只覆盖 [0,nG) ⇒ 未覆盖通道 d2=inf ⇒ 指示=0 ⇒ 门必关"
  · fp16 版 L791-794 同一注释 + "Gather 的 src 分组粒度是 8 个元素 ⇒ 取整到 8"
  ⇒ 这几条 `Duplicate` 存在的**唯一理由**是：尾块的 `valid < VEC_CH`，`Gather` 只写 `[0, round(valid))`，
    剩下的通道必须被 poison 成 `VEC_FAR`（inf），否则会漏命中（WA）。
  ⇒ **满块（`valid == VEC_CH`）时 `Gather` 写满全部 `VEC_CH` 通道，这几条 `Duplicate` 是纯死代码**，
    而循环里 99% 以上的块都是满块（`nIter = fullEnd/VEC_CH + hasTail`）。

成本：每块 2 条（DD=2）/ 3 条（DD=3）向量 op × `VEC_CH` lanes；按 `0.25 cycle/lane` 计
（`FACTS.md` §12.11 实测单价），`VEC_CH=1024` 时是 512~768 cycle/块。
c3/c7/c8 走 fp16 版、c1/c2 走 fp32 版 ⇒ 一次改五格。

血统 `v848-clamp-gridpair`（今晚最好的包），本包只加这一处机制（两个变体同一处理，属同一机制）。
"""
import hashlib
import pathlib
import shutil

NAME = "v851-taildup"
SRC = "v848-clamp-gridpair"


def main():
    src = pathlib.Path("ops/radius") / SRC
    dst = pathlib.Path("ops/radius") / NAME
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
    kp = dst / "op_kernel" / "radius.cpp"
    raw = kp.read_bytes()
    lines = raw.decode("utf-8").split("\n")
    hits = [i for i, l in enumerate(lines) if l.strip().startswith("Duplicate(c0, VEC_FAR")]
    assert len(hits) == 2, hits
    for i in reversed(hits):
        ind = lines[i][:len(lines[i]) - len(lines[i].lstrip())]
        a, b, c = lines[i], lines[i + 1], lines[i + 2]
        assert a.strip().startswith("Duplicate(c0, VEC_FAR")
        assert b.strip().startswith("Duplicate(c1, VEC_FAR")
        assert c.strip().startswith("if (DD == 3) { Duplicate(c2, VEC_FAR")
        new = [ind + "// [v851] 只有尾块需要 poison：满块 Gather 写满全部 VEC_CH 通道 ⇒ 这几条是死代码",
               ind + "if ((int64_t)valid < (int64_t)VEC_CH) {",
               "    " + a, "    " + b, "    " + c,
               ind + "}"]
        lines[i:i + 3] = new
    out = "\n".join(lines).encode("utf-8")
    assert b"\r\n" not in out
    kp.write_bytes(out)
    md5 = hashlib.md5(out).hexdigest().upper()
    (dst / "NOTES.md").write_text(f"""# {NAME}

**`RadiusVecGateScan` / `RadiusVecGateScanHalf` 里的每块 `Duplicate(VEC_FAR)` 只在尾块执行 —— 删掉满块的死代码。**

## 指纹

- 血统 `ops/radius/{SRC}`（md5 `{hashlib.md5(raw).hexdigest().upper()}`，{len(raw)} B）
- 本包 md5 `{md5}`，{len(out)} B（{len(out)-len(raw):+d} B）
- 生成 `build/cloud24_mk851.py`

## 唯一变量

两处（同一机制、同一处理）：
`Duplicate(c0/c1[/c2], VEC_FAR, VEC_CH)` 这三行无条件执行 → 包进 `if ((int64_t)valid < (int64_t)VEC_CH)`。

## 为什么它们只在尾块有用（逐字依据）

源码自己的注释：
- fp32 版（`RadiusVecGateScan`，v848 L606）：「平面先整段填 VEC_FAR：`Gather` 只覆盖 `[0,nG)` ⇒ 未覆盖通道
  `d2=inf` ⇒ 指示=0 ⇒ 门必关」
- fp16 版（`RadiusVecGateScanHalf`，v848 L791）：同一注释，并补充「`Gather` 的 src 分组粒度是 8 个元素 ⇒
  取整到 8：否则尾块最后几点会**静默**少取（少取 ⇒ c 停留在 VEC_FAR ⇒ 门被关 ⇒ 漏命中 ⇒ WA）」

⇒ poison 的唯一职责是**尾块**里 `Gather` 没写到的那段通道。
`nIter = (n/VEC_CH) + hasTail`，`valid = min(n - base, VEC_CH)` ⇒ **只有最后一个（尾）块的 `valid < VEC_CH`**，
其余块 `Gather` 写满 `VEC_CH` ⇒ 这几条 `Duplicate` 的结果**全部被覆盖**，是死代码。

## 为什么不是已封方向

1. 不是「造表向量化」（那 4 个 RE 包是 `int32` 向量算术，`v365/v370/v371/v640`）。本包**不动造表**，
   `idx.SetValue` 的标量循环一字未改。
2. 不是「屏障」：一条 `PipeBarrier` 都没删（`Duplicate` 之后、`Gather` 之前的 `PipeBarrier<PIPE_V>` 原样保留）。
3. 不是「写端」：输出路径一字未改。
4. **纯删除已执行指令**（`AGENTS.md` §5.4 唯一认可的那类改动）：满块里每块少 2~3 条 `VEC_CH` 宽向量 op。

## 预期与预登记判据（`[UNVERIFIED]`）

- 每块少 2（DD=2）/ 3（DD=3）条 `VEC_CH`-lane 向量 op；按 `0.25 cycle/lane` 合 **512~768 cycle/块**。
- 走这两条路径的格子：**c1/c2（fp32）与 c3/c7/c8（fp16）**，c4/c5/c6 走 cells/grid 臂、不受影响。
- 预期：**c3 −3%~−10%**（它的块数最多、向量工作量最不可能被 DMA 掩盖）；c1/c2/c7/c8
  可能 ≈0（`v637-gmfloor` 已实测 µs 四格的向量算术几乎被掩盖，但那是**读数里含 `CompareScalar` 的整体**，
  与「每块固定 2~3 条 poison」不是同一项，故仍按中性预设）。
- **兑现**：`c3 ≤ v848 − 2 µs` ∧ 其余七格不变差（`± 3 µs` 视为窗口）∧ 8/8 Pass、prec 全 1。
- **作废**：c3 ≥ v848 + 2 µs，或 `_suite_*` 任一 FAIL。
- 预期均分增益 **+0.1~+0.4**（若 c3 −5% 则 +0.16；若 c1/c2/c7/c8 也各 −2% 则合计 +0.4）。

## 门禁

`_suite_vec` 29/29、`_suite_cells` 8/8 必须全 PASS（`n` 不是 `VEC_CH` 整数倍时走尾块路径，两个矩阵都覆盖）。
""", encoding="utf-8", newline="\n")
    print(f"{NAME} {len(out)} B ({len(out)-len(raw):+d}) md5 {md5}")


if __name__ == "__main__":
    main()
