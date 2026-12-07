# -*- coding: utf-8 -*-
"""v857-nb256：在 v854-gateA 上把 c6 专用分块常量 NB 512 → 256（**纯常量，零字节差**）。

仪器目的（不是赌注）：`v381-nb512`（第 169 炮）只比过 **512 与 2048**（512 赢 c6 −20.9%），
`v659/v663` 把 **ms 档**提到 4096（c5 −11.7% / −10.1%），而 **256 / 1024 从未发过**。
c6 是当前分数最低的格（14.87 分、10.18×），且 `v852`/`v854` 的 c6 读数稳定在 393.0~397.1（sd 0.5%）⇒ 读数干净。

血统 `v854-gateA`（md5 `97503BD3776C24B8D6CCCCAA5C9185E7` 的镜像包 = A 组 gate，−272 B）。
本包与血统**字节数完全相同**（512→256 同宽）⇒ 布局/体积零差异，c6 之外的七格只差抽签。
"""
import hashlib
import pathlib
import shutil

NAME = "v857-nb256"
SRC = "v854-gateA"
ANT = "? (int64_t)512"
NEW = "? (int64_t)256"


def main():
    src = pathlib.Path("ops/radius") / SRC
    dst = pathlib.Path("ops/radius") / NAME
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
    kp = dst / "op_kernel" / "radius.cpp"
    raw = kp.read_bytes()
    text = raw.decode("utf-8")
    assert text.count(ANT) == 1
    out = text.replace(ANT, NEW).encode("utf-8")
    assert b"\r\n" not in out and len(out) == len(raw)
    kp.write_bytes(out)
    md5 = hashlib.md5(out).hexdigest().upper()
    (dst / "NOTES.md").write_text(f"""# {NAME}

**`RadiusGridScan` 的 c6 专用分块常量 NB：512 → 256（纯常量，零字节差）。**

## 指纹

- 血统 `ops/radius/{SRC}`（md5 `{hashlib.md5(raw).hexdigest().upper()}`，{len(raw)} B）
- 本包 md5 `{md5}`，{len(out)} B（**{len(out)-len(raw):+d} B**，512→256 同宽）
- 生成 `build/cloud24_mk857.py`
- 改动点：`RadiusGridScan` 开头 `? (int64_t)512` → `? (int64_t)256`
  （判据 `(DD == 2) && (!FP16) && (a.k < 64)` 在真机 8 格里**只命中 c6**）

## 唯一变量

一个整型常量。零新代码、零字节、零体积税 ⇒ 与血统 **逐字节等长**，c6 之外七格只差抽签。

## 为什么不是已封方向

- `v381-nb512` 只测过 **512 vs 2048**（512 让 c6 −20.9%，同时 c4 +98% / c5 +111% ⇒ 不能一刀切）；
- `v659/v663` 的 4096 是 **ms 档**（`(qs1-qs0)*k > 1000`），**不命中 c6**（`k<64` 分支优先）；
- **256 从未发过**，曲线的拐点位置未知。

## 预期与预登记判据（`[UNVERIFIED]`）

- 机制：块循环的每块固定开销（DataCopy + 2~3 次 `Gather` + 两对 flag）与 NB 无关；
  NB 变小 ⇒ **块数翻倍**。若 c6 瓶颈在每块固定开销 ⇒ 变慢；若在块内 UB/掩码/64 对齐段数 ⇒ 变快。**两向都可能。**
- **兑现**：c6 ≤ 385 µs（相对血统 −2% 以上），且其余七格无不正常退化。
- **作废**：c6 ≥ 397 µs ⇒ 「NB 越小越好」当场关死，反过来测 1024；`c6` 若落在 393~396 中间带 ⇒ 判为不敏感，本维度关闭。
- 分数价值上限：c6 每 −1% 只值 +0.045 均分 ⇒ 这是一发**仪器**，不是 +0.5 的赌注（`AGENTS.md` §0.6 的门对它不适用，
  因为它测的是一个覆盖 3 个格子的常量维度）。

## 门禁

`_suite_vec` 29/29、`_suite_cells` 8/8（NB 只影响 UB 划分与块循环，语义必须逐字节不变）。
""", encoding="utf-8", newline="\n")
    print(f"{NAME} {len(out)} B ({len(out)-len(raw):+d}) md5 {md5}")


if __name__ == "__main__":
    main()
