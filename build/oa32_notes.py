# -*- coding: utf-8 -*-
import io
T = u"""# v2381-oa32 —— 把 cells 臂的对齐门从 64 B 放宽到 32 B

## 血统
- 父包：`v2335-us4-fma`（clean 基线，判题均分 38.83，sid `6b11536185ad43bbe080b535`）
- 父 kernel `340492 B / 6103 行 / md5 6c4387b2b496c7750af718932ce9b9d9`
- 本包 kernel `340492 B / 6103 行 / md5 9d12342e6ca55917658a7a6ba90d3269`
- host / tiling / tiling_key 三个文件与父包**逐字节相同**

## 唯一变量（一个字符）
`op_kernel/radius.cpp` **L2182**，`RadiusQueryCells` 的入口闸：

```
- ... || (reinterpret_cast<uint64_t>(a.o0)&63u) ||
+ ... || (reinterpret_cast<uint64_t>(a.o0)&31u) ||
```

## 为什么这不是「调参」，而是修一个过严的门

**① cells 写输出的颗粒度是 32 B，不是 64 B。** 写路径在 `RadiusCellExact` L2056-2064：

```
g0.SetGlobalBuffer(&a.o0[hi * a.k]);
DataCopyPad(g0, u.o0tie[qq * kk], {1, (uint32_t)(kk * 8), 0, 0, 0});
```

长度 `k*8`：c4 `k=64 ⇒ 512 B`、c5 `k=64 ⇒ 512 B`，都是 32 B 的整数倍；
目标地址 = `off + hi*512` ⇒ **只要有 `off & 31 == 0` 就合法。**

**② 真正写这段代码的人已经在 32 B 处判过一次了。** 同一个臂里 `RadiusCellGroup` L2086-2089：

```
const bool fastOk = kkG > 0 && kkG <= 64 && (kkG & 7) == 0
                    && (!a.ignSame || a.r2 < 1.0e28f)
                    && ((((uint64_t)(uintptr_t)a.o0) & 31u) == 0u)
                    && ((((uint64_t)(uintptr_t)a.o1) & 31u) == 0u);
```

`fastOk` 假时 L2172 走逐槽标量写 `a.o0[slot+j]=-1`，任何对齐都合法。
⇒ **外层闸 `&63u` 比它保护的东西严了一倍；放宽到 `&31u` 后，`off&31 != 0` 的情形仍由 `fastOk` 挡在慢路上，不存在非法写。**

**③ `o1` 不需要单独放宽。** `args_.o1 = args_.o0 + args_.m * args_.k`（L5733），
c4 `m*k*8 = 3 883 520 % 64 == 0`、c5 `m*k*8 = 775 680 % 64 == 0`
⇒ `off1 == off`，`o0` 过 31 B 则 `o1` 也过。

**④ `a0/b0/a1/b1` 在函数体里从未被使用**（只在 L2183 那道哨兵闸里出现），
所以本包不动它们 —— 这是下一发的事，见 §5。

## 为什么这一发可能值 +8 均分

`RadiusRunRange` L3500-3503 决定 c4/c5 能否进 cells：

```
bool armWorth = ((float)a.n*(0.156f - 6.0f/128.0f) - 1400.0f
                 - (float)a.n*128.0f/(float)a.m) > 0.0f;
if (a.bx==1 && a.by==1 && armWorth &&
    RadiusQueryCells<DD,FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }
```

c4 `armWorth = +816`（逐字算过）、`m=7585 ∈ [512,65536]`、`n=24025 ∈ [1024,2^24]`、
`k=64 ⇒ k&7==0`、`r>0`、单批 ⇒ `a0=a1=0`、`b0=b1=INT64_MAX ≥ slots`。
**⇒ c4 通过 cells 的每一道门，只剩 `o0 & 63` 这一个位。c5 同理（`armWorth` 反推 `m(c5) > 1588`）。**

而 `armWorth` 自己写的 cells 每对价是 `6/128 = 0.047`，对 grid 的 `0.156` 是 **3.3×**：

| 格 | 现在（grid） | 若 cells 打开（按 0.047 估） | 分数 |
|---|---|---|---|
| c4 | 415.4 µs | `13.7 + 4.56M×0.047/1800 = 133 µs` | 19.77 → **44.4** |
| c5 | 200.2 µs | `13.7 + 2.33M×0.047/1800 = 74.5 µs` | 25.3 → **66.2** |

## 为什么 `off` 很可能不是 0（三条独立证据）
1. **L5765 `off = (int64_t)((uint64_t)args_.o0 & 63u)` 是运行期读**，不是编译期常量 ——
   作者认为它会变。
2. **L5806-5876 有一整段 70 行的相位支**，按 `ph0 = ((64-off)&63)>>3` / `ph1 = (ph0-(e&7))&7`
   把查询区间切成 `s0/s1` 两段再分别喂 `RadiusRunRange`。**若 `off ≡ 0`，这 70 行 +
   `RadiusSeg` 结构 + `RadiusRunSegs`（L3595）在八格里全是死码。** 没人会为恒零的相位写这段。
3. **`v2378-csrgate` 的空读数现在有更简单的解释**：把 host 的 `USE_CSR` 从 1 改成 0，
   对 c4 的唯一差别只是「试不试 `RadiusTile4Scan`」（L3514/L3523），而它的 L1295
   `if (kk > 32) return false` 在 `kk=64` 下立刻返回 ⇒ **差别本来就应该是 0**。
   （L5774 的 `if (off == 0)` 才是 CSR 的第一道门；`off != 0` 时 CSR 连同快支一起不进。）

## 预登记判据（发炮前写死）

| 读数 | 结论 |
|---|---|
| **c4 落在 110~160 µs 或 c5 落在 60~95 µs** | cells 打开，`off & 31 == 0` 而 `off & 63 == 32`；按 §4 表兑现约 +8 均分，**下一发直接做同一放宽到 `RadiusUbDirect`** |
| **c4 落在 200~350 µs（比 415 明显降但不到 133）** | 部分打开（相位支只放行了一段），下一发拆 L2183 的 `b0<slots` |
| **c4/c5 一动没动（±6 / ±3.5% 噪声内）** | `off & 31 != 0` ⇒ 相位支也确实在跑 ⇒ 下一发＝本包 **加上** 删掉 L2183 的 `a0!=0||a1!=0||b0<slots||b1<slots`（函数体不用这些实参，删它是行为保持的） |
| **c4/c5 明显变差** | `off&31!=0` 下 cells 走了 `fastOk=false` 的标量写，得不偿失 ⇒ 回滚，索引族在本题关闭 |
| c1/c2/c3/c6/c7/c8 超噪声 | 本发作废（`SMALL_US=1` 的 c1/c2/c7/c8 与 c3/c6 都不该受影响） |

**噪声门（本仓实测）**：µs 四格 c1 ±0.05 / c2 ±0.18 / c7 ±0.15 / c8 ±0.05；ms 四格 c4 **±6 µs（±1.5%）**、c3 ±7 µs。**c4 必须动 ≥15 µs 才算数。**

## 风险（逐条）
1. **`RadiusCellGroup` 的写路径我只核到 `DataCopyPad` + `fastOk` 内的 31 B 判据，没有核它内部是否有别处假定 64 B。** 缓解：`fastOk` 假时有标量写兜底。
2. **`o1` 的 `m*k % 8 == 0` 从来没有被检查过。** c4 `7585×64 = 485440 ✓`、c5 `1515×64 = 96960 ✓`，都是运气；若某格不满足，`off1 != off`。本包只影响这两格，已核。
3. **若 `off&31 != 0`，cells 会以慢写路径运行，可能比 grid 慢** ⇒ 见判据第 4 行，回滚即可。
4. **本包不改 host** ⇒ `USE_CSR` 仍由 `csr_shaped` 给出；对 c4/c5 它与本包正交（L5774 的 `off==0` 在它之前）。

## 下一发（已排好，取决于本发读数）
- **若 `off & 31 == 0`**：`v2382` = 同一放宽到 `RadiusUbDirect` L2953-2954（**只对 c6 有效**，`if constexpr (DD!=2||FP16)` 把其余七格编译期排除）。
- **若 `off & 31 != 0`**：`v2382` = 本包 + 删 L2183 的四个哨兵比较（`a0!=0 || a1!=0 || b0<slots || b1<slots`）。
  依据：`RadiusQueryCells` 函数体 L2184-2252 **从未引用这四个实参**，删它是可证的行为保持变换。

## sid
未发。
"""
p = r"ops\radius\v2381-oa32\NOTES.md"
io.open(p, "w", encoding="utf-8", newline="\n").write(T)
raw = io.open(p, "rb").read()
import hashlib
print("NOTES %d B / %d lines / md5 %s" % (len(raw), T.count("\n")+1, hashlib.md5(raw).hexdigest()))
print("CRLF:", T.count("\r\n"), " ctrl:", [c for c in T if ord(c) < 0x20 and c not in "\n\t"], " U+FFFD:", T.count("\ufffd"))
