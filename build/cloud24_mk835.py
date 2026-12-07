# -*- coding: utf-8 -*-
"""P0 探针：只删 `RadiusCellExact` 里那两行标量 GM 存，其余一字不动。

目的：**给「命中落盘」这一段在判题机上定价**。
  - 若 c4 掉到 ~280 µs（−56%）⇒ `2_roxy/qianyucloud/DECOMP_1124.md` 的「标量写回 56%」成立。
  - 若 c4 基本不动（~630~660）⇒ 写回段在判题机上不值钱，DECOMP 的 56% 是千域云 40 reps 的局部口径。

为什么必须做这一发：`v819` 删的是 `v817` 的 `count==0 && nh>=k` **前缀 DMA 分支**，
而 c4 平均命中 ~37 < k=64 ⇒ 那条分支**很可能一次都没进**（AGENTS §8.5 的"分支到底跑没跑"陷阱）。
⇒ v819 的 −2.3% **不能**用来推翻 56%。

保留：`ids.GetValue(j)` 标量读（因为 `id<0` 判据要吃它的值 ⇒ 编译器不能删）、`++count` 控制流、
`counts.SetValue`、返回值。删：`a.o0[...] = i` 与 `a.o1[...] = id` 两行。
⇒ 本包**必然 WA**（输出全是脏值），平台会在 c4 之后把 c5-c8 全 `Skipped`；我们只要 c4 的 µs。

用法：python -X utf8 -B build/cloud24_mk835.py
"""
import hashlib
import pathlib
import shutil

BASE = "v810-rowdma2-nof2"
NAME = "v835-probe-nostore"

OLD = """        for (int j=0; j<(int)nh && count<a.k; ++j) {
            int id = (int)ids.GetValue(j);
            if (id<0 || (a.ignSame && id==i)) { continue; }
            a.o0[i*a.k+count] = i;
            a.o1[i*a.k+count] = id;
            ++count;
        }
"""
NEW = """        for (int j=0; j<(int)nh && count<a.k; ++j) {
            int id = (int)ids.GetValue(j);
            if (id<0 || (a.ignSame && id==i)) { continue; }
            // ===== [v835 probe] 两行标量 GM 存整段删掉（故意 WA，买"写回段实价"）=====
            //   标量读保留：`id<0` 判据要吃 `ids.GetValue(j)` 的值 ⇒ 编译器不能把它删掉。
            (void)id;
            ++count;
        }
"""


def main():
    src = pathlib.Path(f"ops/radius/{BASE}")
    dst = pathlib.Path(f"ops/radius/{NAME}")
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
    kp = dst / "op_kernel" / "radius.cpp"
    raw = kp.read_bytes()
    text = raw.decode("utf-8")
    assert text.count(OLD) == 1, text.count(OLD)
    out = text.replace(OLD, NEW, 1).encode("utf-8")
    assert b"\r\n" not in out
    kp.write_bytes(out)
    md5 = hashlib.md5(out).hexdigest().upper()
    (dst / "NOTES.md").write_text(f"""# {NAME}

**仪器探针，故意 WA**：要的是 c4 的逐格 µs，不是 Pass。

## 唯一变量（`op_kernel/radius.cpp`，`RadiusCellExact` 的逐命中标量循环）

删掉两行标量 GM 存：
```
a.o0[i*a.k+count] = i;
a.o1[i*a.k+count] = id;
```
其余（`ids.GetValue(j)` 标量读、`id<0`/`ignSame` 过滤、`++count`、`counts.SetValue`、返回值）**一字未改**。

## 为什么（v819 的读数不可用）

`v819` 删的是 `v817` 的 `count==0 && nh>=k` **前缀 DMA 分支**，而 c4 平均命中约 37 < `k=64`
⇒ 那条分支很可能**一次都没进** ⇒ `v819` 的 −2.3% 是"没删到热路径"，**不能**用来推翻
`DECOMP_1124.md` 的「标量写回 56%」。

## 判读

| 若 c4 = | 结论 |
|---|---|
| ~280 µs（−56%） | DECOMP 口径成立 ⇒ 写回段是 c4 的主项，需要重开"整段向量预填 + 批量 DMA"，而不是改精确复核内层 |
| ~630~660 µs（噪声内） | 写回在判题机上不值钱 ⇒ DECOMP 的 56% 是千域云 40 reps 的局部口径，主攻 `RadiusCellExact` 的每行结构开销 |
| 中间（−15%~−35%） | 按比例拆账 |

## 指纹

- 血统：`{BASE}`（内核 md5 `90E5445CA0792DA1BBB4E034989BDB11`，131 379 B）
- 本包内核 md5 `{md5}`，{len(out)} B（{len(out)-len(raw):+d} B）
- 生成：`build/cloud24_mk835.py`；**未发**。
- 基准：同窗口 `v810` c4 = 659.090 µs。
""", encoding="utf-8", newline="\n")
    print(f"{NAME} kernel {len(out)} B ({len(out)-len(raw):+d}) md5 {md5}")


if __name__ == "__main__":
    main()
