# -*- coding: utf-8 -*-
"""v841-clamp-nodry：把 v839 的 clamp 建候选 + v838 的删干跑/全行 DMA 合成一个包。

两个机制各自**已单独发炮过**（v839 = `6b05bb6b…`，c4 −16.3 µs；v838 见台账），
作用点不相交：
  · v839 在 `RadiusCellGroup` 的逐 slab 距离算式（建候选，向量指令条数 13 → 9）
  · v838 在 `RadiusCellExact` 的逐行写回（删 `ids.GetValue` 干跑；哨兵毒化配套）
且都逐位等价 / fail-closed。合成包的正确性靠两道门禁 + 一条"复合改动逐条论证"。
"""
import hashlib
import pathlib
import shutil

SRC = "v838-nodry"
NAME = "v841-clamp-nodry"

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

NEW = """        // ===== [v841 · 机制 B，与 v839 同源] 点到盒距离 clamp 形式：DD=2 由 13 条向量算术降到 9 条
        //   旧 m = max(x-hi,0)+min(x-lo,0)（Adds,Adds,Maxs,Mins,Add,Mul[+Add]）
        //   新 m = x - clamp(x,lo,hi)     （Maxs,Mins,Sub,Mul[+Add]）⇒ 逐位同值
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
    src = pathlib.Path("ops/radius") / SRC
    dst = pathlib.Path("ops/radius") / NAME
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
    kp = dst / "op_kernel" / "radius.cpp"
    raw = kp.read_bytes()
    text = raw.decode("utf-8")
    n = text.count(OLD)
    assert n == 1, f"anchor count {n}"
    out = text.replace(OLD, NEW, 1).encode("utf-8")
    assert b"\r\n" not in out
    kp.write_bytes(out)
    # 不变量：屏障道数必须一字不变（本包两个机制都不减屏障）
    tb = text.count("PipeBarrier<PIPE_V>()")
    ta = out.decode("utf-8").count("PipeBarrier<PIPE_V>()")
    assert tb == ta, (tb, ta)
    md5 = hashlib.md5(out).hexdigest().upper()
    base = hashlib.md5(raw).hexdigest().upper()
    (dst / "NOTES.md").write_text(f"""# {NAME}

**复合机制包：clamp 建候选（v839）+ 删干跑/全行 DMA 写回（v838）。**

## 指纹

- 血统 `ops/radius/{SRC}`（内核 md5 `{base}`，{len(raw)} B）
- 本包内核 md5 `{md5}`，{len(out)} B（{len(out)-len(raw):+d} B）
- 生成 `build/cloud24_mk841.py`；**未发炮**

## 为什么允许两个机制装在一个包里

两条纪律要求"一个变体只改一件事"，例外条件是逐条论证不可拆。这里满足：

1. **作用点不相交**：机制 A（v838）只在 `RadiusCellExact` 的逐行写回段；机制 B（本包新加，同 v839）
   只在 `RadiusCellGroup` 的逐 slab 距离算式。两者之间没有共享变量、没有共享屏障、没有顺序依赖
   （`Exact` 在 `Group` 的 slab 循环内部被调用，但 B 只改 slab 循环里的向量算式）。
2. **各自已单独发炮并有读数**：v839（`6b05bb6b85ad43bbe0595257`）c4 −16.3 µs / c5 −11.8 µs；
   v838 见台账。合成包的预期 = 两者之和，可被逐条核对；若合成包偏离和值，说明两机制互相干扰，
   这本身就是要发它的理由。
3. **各自逐位等价 / fail-closed**：B 是 IEEE 恒等变换（`x−lo` 与 `x+(−lo)` 同值同舍入）；
   A 有 `!a.ignSame` 与 32 B 双基址守卫 + 哨兵 `3.4e38` 毒化。两者都不改输出字节。

## 唯一变量（相对血统 `{SRC}`，只有一处）

`RadiusCellGroup` 的逐 slab 逐维距离计算：

```cpp
Maxs(v, plane(d), lo[d]); Mins(v, v, hi[d]); Sub(work, plane(d), v);
Mul(v, work, work);       if (d) Add(dist, dist, v);
```
（DD=2 时 9 条向量算术；旧式 13 条。屏障道数一字不变，本包两个机制都不减屏障。）

## 预期与预登记判据

- c4 ≈ v838 的读数 − 16 µs，c5 ≈ v838 的读数 − 12 µs；c6 与四个 µs 格不动。
- **判据：c4 ≤ 590 µs 兑现；c4 ≥ 640 µs 作废**（并回头查两机制是否互相干扰）。
- 若 v838 本身没兑现，本包不发。

## 门禁

- `_suite_vec` 29/29、`_suite_cells` 8/8 必须全过。
- 破坏版要求"收窄"型（放宽盒不会被 cells 套件检出，已实测）。
""", encoding="utf-8", newline="\n")
    print(f"{NAME} kernel {len(out)} B ({len(out)-len(raw):+d}) md5 {md5} base {base}")


if __name__ == "__main__":
    main()
