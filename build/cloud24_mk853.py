# -*- coding: utf-8 -*-
"""v853-nb256-c6：`RadiusGridScan` 的 c6 专用分块常量 NB 512 → 256（**纯常量，一行**）。

真源与依据（逐字读源码 + 台账，不是模型）：
  · v852 L998-999：`const int64_t NB = ((DD == 2) && (!FP16) && (a.k < 64)) ? 512 : GrdChunk<DD>::NB;`
    注释写明这个形状判据在真机 8 格里**只命中 c6**（c8 是 fp16、c3 是 fp16∧k>=64、c2 是 bx>1 走 seg 不进本函数）。
  · v381-nb512（第 169 炮）：NB 一刀切 512 ⇒ **c6 −20.9%（592.768 → 469.0 µs）**，同一发让 c4 +98% / c5 +111%
    ⇒ 512 只对「DD=2 ∧ 小 K」划算。**但那发只比了 512 与 2048，256 / 1024 从未发过。**
  · `AGENTS.md` §0.7 第 5 条：「候选只许『纯常量』或『纯删除』」。本包正是纯常量，且只动一行、零新代码、零体积税。

为什么小 NB 可能继续划算（机制，不是拟合）：c6 是 `k<64` 的小 K 格 ⇒ 每查询只占 k 个槽，`nslot = nq·k` 小，
攒批臂的 `Duplicate` 铺底量 ∝ nslot；而块循环里的**每块固定开销**（DataCopy + 2~3 次 `Gather` + 两对 flag）
与 NB 无关。若 c6 的瓶颈是「块内点数 × 每块开销」这一项之外的部分（例如 UB 占用/掩码长度/`CompareScalar` 的 64 对齐段数），
则 NB 越小越省；若瓶颈是每块固定开销，则 NB 越小越亏。**哪一个成立只能靠读数**——所以这是一发仪器，不是一个赌注。

血统 `v852-composite4`（md5 `8D8799FCA510D98009D9C77443C62004`），本包只改 `512` → `256`。
"""
import hashlib
import pathlib
import shutil

NAME = "v853-nb256-c6"
SRC = "v852-composite4"
# 精确定位那一行，避免误伤别的 512
ANCHOR = 'const int64_t NB  = ((DD == 2) && (!FP16) && (a.k < 64)) ? (int64_t)512'
NEWFN = ANCHOR.replace('? (int64_t)512', '? (int64_t)256')


def main():
    src = pathlib.Path("ops/radius") / SRC
    dst = pathlib.Path("ops/radius") / NAME
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
    kp = dst / "op_kernel" / "radius.cpp"
    raw = kp.read_bytes()
    text = raw.decode("utf-8")
    i = text.index(ANCHOR)
    out = (text[:i] + NEWFN + text[i + len(ANCHOR):]).encode("utf-8")
    assert out.count(b"(int64_t)256") == 1 and b"(int64_t)512" not in out
    assert b"\r\n" not in out
    kp.write_bytes(out)
    md5 = hashlib.md5(out).hexdigest().upper()
    (dst / "NOTES.md").write_text(f"""# {NAME}

**`RadiusGridScan` 的 c6 专用分块常量 NB：512 → 256（纯常量，一行）。**

## 指纹

- 血统 `ops/radius/{SRC}`（md5 `{hashlib.md5(raw).hexdigest().upper()}`，{len(raw)} B）
- 本包 md5 `{md5}`，{len(out)} B（{len(out)-len(raw):+d} B）
- 生成 `build/cloud24_mk853.py`
- 改动点：`RadiusGridScan` 开头
  `const int64_t NB = ((DD == 2) && (!FP16) && (a.k < 64)) ? 512 : GrdChunk<DD>::NB;` → `? 256`

## 唯一变量

只把那一行的 `512` 换成 `256`。**新代码 0 行、删代码 0 行、体积 −0 B（同宽数字）** ⇒ 无体积税（`AGENTS.md` §0.7 第 5 条）。

## 为什么这是「没测过」而不是「已封」

- `v381-nb512`（第 169 炮）只比了 **512 与 2048**：c6 `592.768 → 469.0 µs（−20.9%）`，同时 c4 +98% / c5 +111%
  ⇒ 结论是「512 只对 DD=2 小 K 划算，不能一刀切」。
- `v659/v663` 把 **ms 档**（`(qs1-qs0)*a.k > 1000`）从 2048 提到 **4096**，c5 −11.7% / −10.1% 双发复现
  ⇒ 那是**反方向**的常数，且**不命中 c6**（c6 的 `k<64` 分支优先）。
- **256 / 1024 从未发过**；`v381` 的单调方向（512 优于 2048）说明曲线在 c6 上朝小的方向走，但**拐点未知**。

## 预期与预登记判据（`[UNVERIFIED]`）

- 机制：块循环里的每块固定开销（DataCopy + 2~3 `Gather` + 两对 flag）与 NB 无关；而 NB 变小 ⇒ **块数翻倍**
  ⇒ 若 c6 的瓶颈在「每块固定开销」上，本包会**变慢**；若瓶颈在块内的 UB 占用/掩码/64 对齐段数上，会**变快**。
  **两种可能都真实存在，这一发的首要目的是读方向**（曲线的符号），其次才是分数。
- 兑现：**c6 ≤ 385 µs**（相对 v852 的 393.001，−2% 以上）且其余七格不变差（±3 µs，c3 走 NB=4096 档、不受影响）。
- 作废：c6 ≥ 397 µs ⇒ 「NB 越小越好」这条方向当场关死，回头测 1024（反方向）。
- 预期均分增益：c6 每 −1% 值 +0.045 均分 ⇒ −8% 才 +0.36。**单发不够 +0.5 的门**，但它是唯一还在动的常数维度，
  且方向一旦读出来就能同时指导 c3（199~ 档）与 ms 档。

## 门禁

`_suite_vec` 29/29、`_suite_cells` 8/8（NB 只影响 UB 划分与块循环，语义必须逐字节不变）。
""", encoding="utf-8", newline="\n")
    print(f"{NAME} {len(out)} B ({len(out)-len(raw):+d}) md5 {md5}")


if __name__ == "__main__":
    main()
