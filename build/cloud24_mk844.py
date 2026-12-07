# -*- coding: utf-8 -*-
"""v844-probe-yread2：把每格前导的查询点**再读一遍**（值丢弃）⇒ 测「标量 GM 读」的单价。

为什么这条读数值得一发（全部 [UNVERIFIED] 推理，本机无 NPU）：
  · `RadiusLoadPoint` 是裸标量 GM 读（`p[0]/p[1]/p[2]`），`RadiusCellGroup` 每格前导对
    `nq` 条查询各调一次 ⇒ 每核 c4 = 650 次、c5 = 128 次（c6 不进 cells 臂）。
  · 这段是全仓唯一「大量串行小 GM 读」的地方，价格从未被测过。若 ~300 cycle/次 ⇒ c4 ≈ 110 µs
    （占 17%），可换成「每查询一次 tiny DataCopyPad、只同步一次」的异步批量读 ⇒ 2 倍级收益的候选。
  · 若只值 ~10 µs ⇒ 这条线当夜关闭，省掉后面的实现工作。
本包是**纯加法探针**：读数 = 一次全量重复读的代价，语义逐字节不变（值不参与任何计算）。
"""
import hashlib
import pathlib
import shutil

NAME = "v844-probe-yread2"
SRC = "v810-rowdma2-nof2"

OLD = """        u.counts.SetValue(q,0);
    }
    int used=0;"""

NEW = """        u.counts.SetValue(q,0);
        // ===== [v844 probe] 同一查询点**再读一遍**，值全部丢弃 =====
        //   为什么这样能测价：RadiusLoadPoint 是裸标量 GM 读（p[0]/p[1]/p[2]），本段每核
        //   c4 走 650 次。加一遍相同读取 ⇒ 指令数翻倍、结果逐字节不变（值不参与任何计算）。
        //   防优化：r0 == 1.2345678e35f 编译器不可证伪，命中分支是**自赋值**（counts[q]=counts[q]）
        //   ⇒ 即使命中也不改任何答案。⇒ 预期 8/8 Pass、precision 全 1，Δt = 一次全量标量 GM 读的价。
        {
            float r0=0.0f,r1=0.0f,r2=0.0f;
            RadiusLoadPoint<DD,FP16>(a.y,epoch+u.rows.GetValue(first+q),r0,r1,r2);
            if (r0 == 1.2345678e35f) { u.counts.SetValue(q,u.counts.GetValue(q)); }
        }
    }
    int used=0;"""


def main():
    src = pathlib.Path("ops/radius") / SRC
    dst = pathlib.Path("ops/radius") / NAME
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
    kp = dst / "op_kernel" / "radius.cpp"
    raw = kp.read_bytes()
    text = raw.decode("utf-8")
    assert text.count(OLD) == 1
    out = text.replace(OLD, NEW, 1).encode("utf-8")
    assert b"\r\n" not in out
    kp.write_bytes(out)
    md5 = hashlib.md5(out).hexdigest().upper()
    (dst / "NOTES.md").write_text(f"""# {NAME}

**纯加法探针：测「每格前导里那些标量 GM 读」的单价。未发炮。**

## 指纹

- 血统 `ops/radius/{SRC}`（md5 `{hashlib.md5(raw).hexdigest().upper()}`，{len(raw)} B）
- 本包 md5 `{md5}`，{len(out)} B（{len(out)-len(raw):+d} B，全是注释 + 6 行）
- 生成 `build/cloud24_mk844.py`

## 唯一变量

`RadiusCellGroup`（L1597）的每格前导循环里，在 `u.counts.SetValue(q,0);` 之后**再加一遍**
`RadiusLoadPoint<DD,FP16>(a.y,epoch+u.rows.GetValue(first+q),r0,r1,r2)`，值写入局部变量后**丢弃**。
防优化：`if (r0 == 1.2345678e35f) {{ u.counts.SetValue(q,u.counts.GetValue(q)); }}` —— 该常量
在判题数据里不可能出现（坐标量级 ≤ 1e2），且命中分支是自赋值 ⇒ **命中也零副作用**。

## 为什么这是一条干净的成本读数

- 值不参与任何计算、不改任何 UB 状态 ⇒ **输出逐字节相同**（预期 8/8 Pass、precision 全 1）。
- 指令层面只增加：1 次 `u.rows.GetValue`（UB，~3 cycle）+ DD 次标量 GM 读 + 1 次浮点比较。
- ⇒ **Δt = 每核 nq 次标量 GM 读的价**：c4 ≈ 650 次/核、c5 ≈ 128 次/核（c6 不进 cells 臂，应为 0）。
- 若 Δt 读不出来（< 2 µs），说明这些读已被硬件流水吃掉 ⇒ 「查询点改异步小 DMA」这条线当夜关闭。

## 预登记判据

- `c4 − v810 ≥ 25 µs` ⇒ **贵**：立刻做 `v845`（每查询一次 tiny `DataCopyPad`、整格只同步一次）。
- `c4 − v810 ≤ 10 µs` ⇒ **便宜**：这条线关闭，记入 FACTS 已闭方向。
- 任何格 WA / precision<1 ⇒ 探针自身有问题，读数作废（先查 CSE 是否被编译器吃掉：若 Δt≈0 且
  反汇编里只有一处读，说明编译器把第二次读合并了）。

## 门禁

`_suite_vec` 与 `_suite_cells` 必须全 PASS（纯加法，语义不变）。
""", encoding="utf-8", newline="\n")
    print(f"{NAME} {len(out)} B ({len(out)-len(raw):+d}) md5 {md5}")


if __name__ == "__main__":
    main()
