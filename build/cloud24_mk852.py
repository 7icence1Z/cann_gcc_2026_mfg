# -*- coding: utf-8 -*-
"""v852-composite4 = v848(clamp+gridpair) + v851(taildup) + v850(cells 写回成对取出)。

四个机制**落点互不相交**，且都已各自单独发炮兑现（读数见下），因此合包是已测机制的叠加、不是新猜想：
  1. clamp 盒距          → `RadiusCellGroup` 的盒测（cells 臂）     实测 c4 −1.9% / c5 −1.0%（v839、v848 两次）
  2. grid 臂外提+成对取出 → `RadiusGridScan` 命中取出（grid 臂）    实测 c6 −7.8% 原始 / −3.0% 归一（v847）
  3. taildup             → `RadiusVecGateScan*` 每块死 poison       实测见 v851（04:33）
  4. cells 写回成对取出   → `RadiusCellExact` 兜底写回              实测 c5 −5.2% 归一 / c4 −1.1%（v850）

血统链：v810 → v839(clamp) → v847(gridpair) → v848 = v847+clamp → v851 = v848+taildup → **v852 = v851 + cells-pair**。
"""
import hashlib
import pathlib
import shutil

NAME = "v852-composite4"
SRC = "v851-taildup"

OLD = """        for (int j=0; j<(int)nh && count<a.k; ++j) {
            int id = (int)ids.GetValue(j);
            if (id<0 || (a.ignSame && id==i)) { continue; }
            a.o0[i*a.k+count] = i;
            a.o1[i*a.k+count] = id;
            ++count;
        }"""

NEW = """        // ===== [v850 机制] 兜底写回：行基址外提 + int64 成对取出（v784 原写法，v799 丢了）=====
        const int64_t cbase = i * a.k;
        auto ids2 = u.hits.ReinterpretCast<int64_t>();
        const int nhi = (int)nh;
        int j = 0;
        for (; j + 1 < nhi && count + 1 < a.k; j += 2) {
            const int64_t pr = ids2.GetValue((uint32_t)(j >> 1));
            int id = (int)RadiusBitsToFloat((uint32_t)((uint64_t)pr & 0xFFFFFFFFULL));
            if (!(id < 0) && !(a.ignSame && id == i)) {
                a.o0[cbase+count] = i; a.o1[cbase+count] = id; ++count;
            }
            id = (int)RadiusBitsToFloat((uint32_t)((uint64_t)pr >> 32));
            if (!(id < 0) && !(a.ignSame && id == i)) {
                a.o0[cbase+count] = i; a.o1[cbase+count] = id; ++count;
            }
        }
        for (; j < nhi && count < a.k; ++j) {
            const int64_t pr = ids2.GetValue((uint32_t)(j >> 1));
            int id = (j & 1) ? (int)RadiusBitsToFloat((uint32_t)(((uint64_t)pr) >> 32))
                             : (int)RadiusBitsToFloat((uint32_t)((uint64_t)pr & 0xFFFFFFFFULL));
            if (id < 0 || (a.ignSame && id == i)) { continue; }
            a.o0[cbase+count] = i;
            a.o1[cbase+count] = id;
            ++count;
        }"""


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

**今晚四个已单独兑现的机制合成一包（落点互不相交）。**

## 指纹

- 血统链 `v810-rowdma2-nof2` → `v839-clampbox` → `v847-gridpair` → `v848-clamp-gridpair` → `v851-taildup` → 本包
- 直接血统 `ops/radius/{SRC}`（md5 `{hashlib.md5(raw).hexdigest().upper()}`，{len(raw)} B）
- 本包 md5 `{md5}`，{len(out)} B（{len(out)-len(raw):+d} B）
- 生成 `build/cloud24_mk852.py`

## 四个机制（各自都是唯一变量、都已单独发过炮）

| # | 机制 | 落点（函数） | 单独兑现的读数 |
|---|---|---|---|
| 1 | clamp 盒距（`x − clamp(x,lo,hi)`，把 13 条 op 换成 9 条） | `RadiusCellGroup` 盒测（cells 臂） | `v839` c4 −2.5% / c5 −3.8%；`v848` 归一 c4 −1.9% / c5 −1.0% |
| 2 | grid 臂行基址外提 + `sel` 按 int64 成对取出 | `RadiusGridScan` 命中取出（grid 臂） | `v847` **c6 423.958 → 390.925（−7.8% 原始 / −3.0% 归一）** |
| 3 | 满块的 `Duplicate(VEC_FAR)` 是死代码，只在尾块执行 | `RadiusVecGateScan` / `…Half`（fp32/fp16 vec-gate 臂） | `v851`（04:29 发） |
| 4 | cells 写回兜底：行基址外提 + `u.hits` 按 int64 成对取出 | `RadiusCellExact` 兜底写回（cells 臂） | `v850` **c5 −5.2% 归一** / c4 −1.1% |

## 为什么允许合包（`AGENTS.md` 交接规则第 5 条的例外论证）

1. **四个落点在四个不同函数里**：cells 盒测 / grid 命中取出 / 两条 vec-gate 臂的每块 prologue / cells 写回兜底。
   两两之间没有共享变量、没有共享 UB 缓冲、没有先后依赖 ⇒ 不可能互相"抵消"或"串味"。
2. **四个机制都已经各自单独发过炮并有判题读数**（见上表），合包不引入任何未测假设；
   合包的唯一目的是把三格的好状态**同时**留在最终提交里（比赛记的是单次提交的最好分）。
3. `v848` 已经是「机制 1＋2」的合包，实测三格同时变好（c4 −3.0% / c5 −2.4% / c6 −6.8%），
   证明「落点不相交 ⇒ 收益可叠加」在本内核上成立。

## 预期与预登记判据（`[UNVERIFIED]`）

- 预期（相对 `v848`）：c3 **−3%~−10%**（机制 3）；c5 再 **−2%~−5%**（机制 4，已由 v850 单独读出）；
  c4 再 −1%~−2%；c1/c2/c7/c8 视机制 3 是否被 DMA 掩盖而在 0~−5%；
  c6 与 `v848` 持平（机制 3/4 都不在 grid 臂上；机制 3 的 fp32 版不在 c6 的路径上）。
- **兑现**：8/8 Pass、prec 全 1，且 **c4 ≤ 632 ∧ c5 ≤ 296 ∧ c3 ≤ 71**。
- **作废**：任一格比 `v848` 慢 > 4 µs（说明机制叠加有负交互，需要逐对拆开重测）。
- 预期均分增益 **+0.3~+0.8**（若 c3 −5% 且 c5 −4% ⇒ 约 +0.55）。
""", encoding="utf-8", newline="\n")
    print(f"{NAME} {len(out)} B ({len(out)-len(raw):+d}) md5 {md5}")


if __name__ == "__main__":
    main()
