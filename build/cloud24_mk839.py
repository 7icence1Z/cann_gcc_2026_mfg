# -*- coding: utf-8 -*-
"""v839-clampbox：建候选的「点到盒距离」改用 clamp 形式，13 条向量算术 → 9 条（DD=2）。

推导（`RadiusCellGroup`，逐 slab、逐维）：
  旧：m = max(x-hi,0) + min(x-lo,0)   ⇒ Adds, Adds, Maxs, Mins, Add, Mul (+Add) = 6/7 条
  新：m = x - clamp(x,lo,hi)          ⇒ Maxs, Mins, Sub, Mul (+Add)          = 4/5 条
  ⇒ DD=2：13 → 9 条（−31%）；DD=3：20 → 14 条（−30%）

逐位等价（所以 `dist` 与候选集、顺序全不变）：
  · 盒内：旧 = 0+0 = 0；新 = x−x = 0（clamp 返回 x）
  · x<lo：旧 = 0 + (x−lo) = x−lo；新 = x−lo。`Adds(x,-lo)` 与 `Sub(x,lo)` 在 IEEE 下同值同舍入
  · x>hi：旧 = (x−hi) + 0 = x−hi；新 = x−hi
  · `Maxs/Mins` 由「对 0 或对 ±∞ 截断」变成「对 lo/hi 截断」，每一步都是精确浮点比较，无新舍入
屏障道数不变（每维 4 道 `PIPE_V`，d>0 再多 1 道），**唯一变量是向量指令条数**。

用法：python -X utf8 -B build/cloud24_mk839.py
"""
import hashlib
import pathlib
import shutil

BASE = "v810-rowdma2-nof2"
NAME = "v839-clampbox"

OLD = """        for (int d=0; d<DD; ++d) {
            auto v = d ? u.term : u.dist;
            Adds(v,u.plane(d),-hi[d],al);
            Adds(u.work,u.plane(d),-lo[d],al);
            PipeBarrier<PIPE_V>();
            Maxs(v,v,0.0f,al);
            Mins(u.work,u.work,0.0f,al);
            PipeBarrier<PIPE_V>();
            Add(v,v,u.work,al);
            PipeBarrier<PIPE_V>();
            Mul(v,v,v,al);
            PipeBarrier<PIPE_V>();
            if (d) { Add(u.dist,u.dist,v,al); PipeBarrier<PIPE_V>(); }
        }
"""

NEW = """        // ===== [v839 · 本包唯一机制变量] 点到盒距离改 clamp 形式：DD=2 由 13 条向量算术降到 9 条
        //   旧 m = max(x-hi,0)+min(x-lo,0)（Adds,Adds,Maxs,Mins,Add,Mul[+Add]）
        //   新 m = x - clamp(x,lo,hi)     （Maxs,Mins,Sub,Mul[+Add]）
        //   两者逐位同值（盒内均 0；盒外均 x-lo / x-hi，同一 IEEE 减法）⇒ 候选集与顺序不变。
        for (int d=0; d<DD; ++d) {
            auto v = d ? u.term : u.dist;
            Maxs(v,u.plane(d),lo[d],al);
            PipeBarrier<PIPE_V>();
            Mins(v,v,hi[d],al);
            PipeBarrier<PIPE_V>();
            Sub(u.work,u.plane(d),v,al);
            PipeBarrier<PIPE_V>();
            if (d) { Mul(v,u.work,u.work,al); PipeBarrier<PIPE_V>(); Add(u.dist,u.dist,v,al); }
            else   { Mul(u.dist,u.work,u.work,al); }
            PipeBarrier<PIPE_V>();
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
    assert raw.decode("utf-8").count("PipeBarrier<PIPE_V>()") == text.replace(OLD, NEW, 1).count("PipeBarrier<PIPE_V>()"), "barrier count must be identical"
    (dst / "NOTES.md").write_text(f"""# {NAME}

**建候选的每点算术：13 条 → 9 条（DD=2）/ 20 → 14 条（DD=3），逐位等价。**

## 血统与指纹

- 血统 `ops/radius/{BASE}`（内核 md5 `90E5445CA0792DA1BBB4E034989BDB11`，131 379 B，当前纪录）
- 本包内核 md5 `{md5}`，{len(out)} B（{len(out)-len(raw):+d} B，全是注释/换行，指令区**变短**）
- 生成 `build/cloud24_mk839.py`；**未发炮**

## 唯一变量（`op_kernel/radius.cpp` · `RadiusCellGroup` 的逐 slab 逐维距离计算）

```cpp
// 旧（13 条 / DD=2）
Adds(v, plane(d), -hi[d]); Adds(work, plane(d), -lo[d]); Maxs(v,v,0); Mins(work,work,0);
Add(v,v,work); Mul(v,v,v);  if (d) Add(dist,dist,v);
// 新（9 条 / DD=2）
Maxs(v, plane(d), lo[d]); Mins(v, v, hi[d]); Sub(work, plane(d), v);
Mul(v, work, work);         if (d) Add(dist,dist,v);
```

**为什么逐位等价**：`m = x − clamp(x,lo,hi)` 与 `m = max(x−hi,0) + min(x−lo,0)`
在三个区间上分别是 `0 / x−lo / x−hi`，而 `Adds(x, −lo)` 与 `Sub(x, lo)` 是同一个 IEEE 运算
（同值、同舍入）⇒ `u.dist` 与旧版**逐位相同** ⇒ 候选集、候选顺序、`used`、`first-K` 全不变。
`Maxs/Mins` 的截断边界由 `±0` 改成 `lo/hi`，仍是精确浮点比较，不引入任何新舍入。

## 为什么值得发（这是今晚实测账的落点）

由 `nc=40/80` 两个**判题机**读数 + 今晚 `v835` 测出的「写回 ≈ 2%」联立：

| c4（659 µs） | 账 |
|---|---|
| **建候选**（每格重扫全部 `n` 点） | **≈385 µs（58%）** |
| 精确复核 | ≈252 µs（38%） |
| 查询→格分类 + 写回 + 尾填 | ≈20 µs（4%） |

建候选每 `slab` 每维要跑 6~7 条向量算术；DD=2 共 13 条，其中 **4 条纯属"用减法算减法"**（两个 `Adds` 造
`x−hi`/`x−lo`，再加 `Add` 拼起来）。clamp 形式把它们压成 3 条。

## 预期（预登记判据）

- `建候选 −31%` ⇒ c4 **659 → ~540 µs（−18%）**；c5 **310 → ~266 µs（−14%）**
- **���据：c4 ≤ 590 µs 才算兑现；c4 ≥ 640 µs 视为不兑现（此时说明建候选在 c4 里没有 58%）**
- c6 **不动**（`armWorth` 在 `n<8192` 为负 ⇒ c6 走 grid 臂，`RadiusCellGroup` 一行不执行）
- c1/c2/c7/c8 不动（走 `RadiusScanQuery`/`RadiusVecGateScan`，不进 cells 臂）——它们是窗口对照

## 风险

1. **`Sub` 在本仓从未被算子代码调用过**（`ops/radius/*` 里 `Sub(` 计数 0），但
   `docs/research/vector_api.md` 把它列为**逐页核实**的 API（`Sub(0036)`，A2 fp32 全绿），
   且在"推荐的 5 个已核实 API"清单里 ⇒ 风险判为低。最坏形态是编译错/RE（读数立刻可见，不会静默）。
2. 三个张量 `plane(d)` / `v` / `work` **两两不同址**，`Mul` 的两个源同为 `work` 但 `dst≠src` ⇒ 无就地别名。
3. 屏障道数**一个都没减少**，所以本包不依赖"屏障便宜"这个未定常数。

## 门禁

- `python -X utf8 -B build\\_suite_vec.py {NAME}` ⇒ 必须 `RESULT: PASS (0 / 29)`
- `python -X utf8 -B build\\_suite_cells.py {NAME}` ⇒ 必须 `RESULT: PASS (0 / 8)`
（`_suite_cells` 是本包的**关键门禁**：clamp 形式若与旧式有任何一位不同，8 个 cells 用例会立刻炸。）
- 两列对拍只证语义，不证性能/不证对齐。
""", encoding="utf-8", newline="\n")
    print(f"{NAME} kernel {len(out)} B ({len(out)-len(raw):+d}) md5 {md5}")
    print("PIPE_V count unchanged:", raw.decode('utf-8').count("PipeBarrier<PIPE_V>()"))


if __name__ == "__main__":
    main()
