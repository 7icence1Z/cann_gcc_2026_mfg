# build/_halffuzz —— `RadiusHalf2Float` 与 `d2` 累加的逐位审计

生成时间：2026-11-18 07:2x（+08:00）
对象：`ops/radius/v218-wrapscan/op_kernel/radius.cpp`（md5 `B2B1D4F8AA337BFDFD45E0F6627F824A`，335 行 raw-LF）
参考：`tools/radius_ref.py`（md5 `7451A646E7C85C8993F1444273626FF2`，1978 行）
产物目录：`build/_halffuzz/`（本次唯一新增/修改的地方；`ops/`、`tools/`、`data/`、`docs/`、
`AGENTS.md`、`build/shotlog.tsv`、`ops/radius/SHOTS.md` **一个字节都没动**，见 §8 的 md5 复核）

---

## 0. 结论（先看这五行）

| # | 问题 | 答案 |
|---|---|---|
| ① | 65536 个 16 位模式是否与 numpy `float16→float32` 完全相同 | **是，65536 / 65536**（BIG=0、ULP1=0、NANBOTH=0、NANMIX=0） |
| ② | 若有差异，>1 ulp 的位型清单 | **不存在**（`diffs_big.txt` 只有两行表头，0 条数据行） |
| ③ | `[-1,1]` 随机 f16 的"踩雷率" | **0.000000 %**（1e6 个样本，覆盖 18993 个位型、含 77 个次正规数） |
| ④ | kernel 的 `d2` 累加是否与 numpy 参考逐位同构 | **同构**：float32，逐维顺序 `a0²+a1²(+a2²)`；1e6 组随机 f16 对 **0 条**位型不同 |
| ⑤ | 判决：**"手写 fp16 解码不一致 ⇒ d2 偏一点 ⇒ 边界点收错 ⇒ 用例 2 部分 WA"** | **被否（证伪）** |

一句话版：**这个解码函数是对的，不是"跟 numpy 凑巧一样"，而是 IEEE-754 意义上数学正确
（binary16 的每个有限值在 binary32 里都精确可表示、映射唯一），连 2046 个 NaN 的 payload
都逐位与 numpy 相同。所以 f16 输入这条路径不可能让 `d2` 偏离 golden，更不可能造成 0.2–0.7 的
`precision` 缺口。**

---

## 1. 涉及的文件与 md5（复算前先核这几行）

| 文件 | md5 | 说明 |
|---|---|---|
| `ops/radius/v218-wrapscan/op_kernel/radius.cpp` | `B2B1D4F8AA337BFDFD45E0F6627F824A` | 被审计的 kernel（只读） |
| `ops/radius/v218-wrapscan/op_host/radius.cpp` | `F7C2757B5FD9BF91AF56F943F950F74E` | `r2 = r*r` 在 host 侧算（只读） |
| `tools/radius_ref.py` | `7451A646E7C85C8993F1444273626FF2` | numpy 参考（只读） |

⚠️ **注意**：`AGENTS.md` 里记的 `radius_ref.py` md5 是 `3a8af7ea…`，当前文件是 `7451A646…`
（后来加了 v232/v233/v234 等格）。本文引用的行号以**当前文件**为准；如果 ref 又被改过，
行号会漂，请先核 md5。

---

## 2. 抄录：两段"位变换"代码（逐字，`build/_halffuzz/half.cpp`）

`radius.cpp:59-63`（**float 位重组**：把 4 字节按 IEEE-754 binary32 重新解读）与
`radius.cpp:65-87`（**手写 fp16 → fp32**）原样抄进 `half.cpp` 的
`[VERBATIM-BEGIN] … [VERBATIM-END]` 之间，函数体一个字符都没改：

```cpp
__aicore__ inline float RadiusBitsToFloat(uint32_t u) {          // radius.cpp:59
    union { uint32_t u; float f; } cv;
    cv.u = u;
    return cv.f;
}

// fp16 -> fp32 手写位变换（不依赖编译器的半精度内建，避免 ccec 版本差异）。   // radius.cpp:67
__aicore__ inline float RadiusHalf2Float(uint16_t h) {
    uint32_t s = (static_cast<uint32_t>(h) & 0x8000u) << 16;   // 符号位
    uint32_t e = (static_cast<uint32_t>(h) >> 10) & 0x1Fu;     // 指数
    uint32_t m = static_cast<uint32_t>(h) & 0x3FFu;            // 尾数
    if (e == 0u) {
        if (m == 0u) {
            return RadiusBitsToFloat(s);                       // ±0
        }
        uint32_t shift = 0u;                                   // 次正规：左移到 bit10 归一
        while ((m & 0x400u) == 0u) {
            m <<= 1;
            ++shift;
        }
        m &= 0x3FFu;
        return RadiusBitsToFloat(s | ((113u - shift) << 23) | (m << 13));
    }
    if (e == 31u) {
        return RadiusBitsToFloat(s | 0x7F800000u | (m << 13)); // inf / nan
    }
    return RadiusBitsToFloat(s | ((e + 112u) << 23) | (m << 13));
}
```

### 2.1 等价替换清单（任务要求的"替换了什么、为什么等价"）

| 原写法 | 替换成 | 为什么等价 |
|---|---|---|
| `__aicore__` | `#define __aicore__`（展开为空） | AscendC 的**函数属性宏**（标注该函数编到 AI Core 上），只影响"编译到哪个目标"，对整数取位/移位/或运算没有任何语义影响。宏定义成空之后，两段函数体保持逐字原样。 |
| `uint16_t` / `uint32_t` | `#include <cstdint>` 的同名类型 | 原文件通过 `kernel_operator.h` 间接拿到，本质就是标准 16/32 位无符号整型。 |
| `int64_t` / `__gm__` | **不需要替换** | 这两段函数的入参全是标量（`uint32_t` / `uint16_t`），不碰 GM 指针；真正用 `__gm__` 的是 `RadiusDist2`（见 §6），不在"解码函数"范围内。 |
| `RadiusBitsToFloat` 的 union 双关 | 保留原写法 **+** 额外用 `memcpy` 版跑一遍交叉验证 | 标准 C++ 里 union 双关是 UB，但 GCC/Clang 都定义为"按存储位重新解读"，与 ccec 一致。实测：**65536 / 65536 个模式上 union 版与 memcpy 版结果完全相同**（`half_stderr.txt` 里的 `OK: union == memcpy on all 65536 patterns`）⇒ 这不是一个变量。 |

---

## 3. 复算命令（一条命令可重跑全部）

```bash
# 一条命令跑完 5 步 + 自检
python build/_halffuzz/all.py

# 或者分开跑（每一步都能单独复算）
g++ -O2 -std=c++17 -Wall -Wextra -o build/_halffuzz/half.exe build/_halffuzz/half.cpp
build/_halffuzz/half.exe > build/_halffuzz/half_out.txt      # 65536 行 `<bits4> <fbits8>`
python build/_halffuzz/cmp_half.py      # 与 numpy 逐位对拍      → cmp_out.txt / cmp_summary.json
python build/_halffuzz/exact_check.py   # 精确有理数独立验证      → exact_out.txt
python build/_halffuzz/f16_sweep.py     # [-1,1] 随机 f16 踩雷率  → f16_sweep_out.txt
python build/_halffuzz/d2_order.py      # d2 累加是否同构         → d2_order_out.txt
python build/_halffuzz/verify_lf.py     # LF / 控制字符自检       → 打印表
```

环境（本次实测）：MinGW-w64 `g++`（`C:\mingw64\bin\g++.exe`，x86-64/SSE）、
`python 3.14.5`、`numpy 2.5.3`。

⚠️ **换行陷阱（已踩过一次，记一笔）**：Windows 上 `half.exe > half_out.txt` 用 PowerShell 的
`>` 重定向会写出 **UTF-16LE + CRLF**；直接让 C++ 的 `printf` 输出也会被 C 运行库的**文本模式**
改写成 CRLF（实测 65536 处）。现在的 `half.cpp` 在 `main()` 开头做了
`_setmode(_fileno(stdout)/_fileno(stderr), _O_BINARY)`，`run_half.py` 用 `subprocess` 把 stdout
按**二进制**落盘 ⇒ 产物是纯 LF、纯 ASCII（`verify_lf.py` 报 `CRLF=0 ctrl=0`）。
另外 `-O0` 与 `-O2` 编出来的 `half_out.txt` **逐字节相同**（同为 md5 `420AFFA934F9D0E08736BFC5157B128A`）
⇒ 这个解码函数没有优化依赖，ccec 那边换优化级也不会变。

---

## 4. 对拍结果（任务第 3 步）

### 4.1 总账（`cmp_out.txt`）

```
EXACT   位型完全相同        :  65536
ULP1    不同但 <= 1 ulp     :      0
BIG     > 1 ulp             :      0
NANBOTH 都是 NaN,payload 异 :      0     （约定允许，只标记）
NANMIX  一边 NaN 一边不是    :      0     （算错）
=> 严格逐位相同 = 65536 / 65536 = 100.000000%
```

### 4.2 任务点名"必须逐位相同"的三类（逐类 0 反例）

| 类别 | 位型数 | 不一致 |
|---|---|---|
| `Inf`（`e=31,m=0`，两符号） | 2 | **0** |
| `-0`（`bits=0x8000`） | 1 | **0** |
| `+0`（`bits=0x0000`） | 1 | **0** |
| **次正规**（`e=0,m!=0`，含负） | 2046 | **0** |
| 正规数（`1<=e<=30`） | 61440 | **0** |

抽样（`ours` vs `numpy`，第二个是 fp32 位型）：

```
0x0000 -> 0x00000000 (0)              0x8000 -> 0x80000000 (-0)
0x0001 -> 0x33800000 (5.96046448e-08) 0x03ff -> 0x387fc000 (6.09755516e-05)
0x0400 -> 0x38800000 (6.10351562e-05) 0x7bff -> 0x477fe000 (65504)
0x7c00 -> 0x7f800000 (inf)            0xfc00 -> 0xff800000 (-inf)
0x7e00 -> 0x7fc00000 (nan)            0x7c01 -> 0x7f802000 (nan)   ← sNaN 也不置 quiet 位，与 numpy 一致
```

### 4.3 "差异更大"的位型清单

**不存在。** `diffs_big.txt` 只有两行表头（`BIG: >1 ulp (0 条)` + 列名），0 条数据行；
`diffs_ulp1.txt` 与 `diffs_nanmix.txt` 同样为空。⇒ 任务第 3 步要求的"前 5 条 + 总数"= **空清单 / 0 条**。

### 4.4 独立于 numpy 的"数学正确性"验证（`exact_check.py`）

只证"和 numpy 一样"是不够的——numpy 内部也是位变换实现，两者可能一起错。所以再用**精确有理数**
独立算真值：binary16 的每个有限值在 binary32 里都**精确可表示**（尾数 11 位 < 24 位，指数范围远小），
因此正确的 fp16→fp32 是**无损且唯一**的、没有舍入自由度。结果：

```
zero 2 / sub 2046 / norm 61440 / inf 2 / nan 2046
65536 / 65536 全部通过：±0 保号、次正规全部精确、±Inf 正确、NaN 全部仍是 NaN
```

⇒ 这个手写解码**不是"碰巧与 numpy 一致"，而是在 IEEE-754 意义上正确**。内核源码 `:66` 那句注释
"已对 0x0000~0xFFFF 全部 65536 个输入与 numpy float16->float32 逐位对拍一致" **是真的**；
本次还把结论加强了两点：① 对精确真值也一致（数学正确）；② 连 2046 个 NaN 的 payload 都逐位相同。

---

## 5. `[-1,1]` 随机 f16 会不会踩到（任务第 4 步）

`f16_sweep.py`：`numpy.random.default_rng(0)` 造 1e6 个 `[-1,1]` 的 f16。

```
N = 1000000, 取值域 [-1, 1]（最大值正好取到 1.0）
不同 f16 位型 = 18993 个
  zero        0  (0.000000%)          ← 随机连续分布几乎取不到精确 0
  subnormal  77  (0.007700%)          ← 次正规**被覆盖到了**，不是盲测
  normal     999923 (99.992300%)
  inf_nan     0
落在"会出错位型"里的样本 = 0 / 1000000 = 0.0000000000%
```

**结论句（任务要求的形式）**：
> **"如果用 f16 输入，我们的 `d2` 会在 0.000000% 的算术上偏离 golden"**
> ——因为解码逐位一致，不是"比例很低"，是**恒等于 0**。

---

## 6. `d2` 的精度与顺序（任务第 5 步）

### 6.1 逐字引文

**kernel（`radius.cpp:90-101`，FP16 分支）**

```
 94:  float a0 = RadiusHalf2Float(p[0]) - y0;
 95:  float a1 = RadiusHalf2Float(p[1]) - y1;
 96:  float d2 = a0 * a0 + a1 * a1;
 97:  if (DD == 3) {
 98:      float a2 = RadiusHalf2Float(p[2]) - y2;
 99:      d2 = d2 + a2 * a2;
100:  }
101:  return d2;
```

⇒ **float32、先平方再累加、按维序 0→1→(2)、每个乘法各自一次舍入**。`y0/y1/y2` 也是
`RadiusHalf2Float` 解出来的（`:246-248`），所以查询侧与点侧用同一个解码函数。

**numpy 参考（`radius_ref.py:674-679`，`golden()` 里的向量版）**

```
674:  d2 = np.zeros(j1 - j0, dtype=np.float32)
676:  for dd in range(dim):
677:      t = xs[:, dd] - yi[dd]          # float32
678:      d2 += t * t                     # float32, sequential over dimensions
679:  jj = np.flatnonzero((d2 < r2) if band == 'lt' else (d2 <= r2))
```

**标量版（`radius_ref.py:789-793`，`stage_c()`，自带独立性）**

```
789:  acc = np.float32(0.0)
791:  t = np.float32(x[j, dd]) - np.float32(y[i, dd])
792:  acc = np.float32(acc + np.float32(t * t))
793:  if not bool((acc < r2) if c.get('band', 'le') == 'lt' else (acc <= r2)):
```

f16 加宽与 `r2`：参考在 `:534-535` 就把 `x/y` 加宽成 float32，`:578-582` 算 `r2`；
kernel 的 `r2` 在 host：`op_host/radius.cpp:68  tiling->r2 = (r > 0.0f) ? (r * r) : 0.0f;`

### 6.2 是否逐位同构：**是**

参考多了一步 `acc = 0; acc += t*t`，但 `t*t` 恒为 `+0` 或正数（**永不为 `-0`**），而
`fl32(+0 + x) == x` 对一切非 `-0` 的 `x` 成立（实测 398 万个随机 f32 位型，**0 个反例**）。
所以：

```
参考  (0 + a0²) + a1² (+ a2²)   ≡   kernel  fl32(a0² + a1²) (+ a2²)
```

**数值验证**（`d2_order.py`，1e6 组随机 f16 `(x,y)`，`[-1,1]`，D=2 与 D=3）：

```
kernel(非融合) vs numpy参考(0起手) : 位型不同 0 条    ⇒ 同构     （D=2）
kernel(非融合) vs numpy参考(0起手) : 位型不同 0 条    ⇒ 同构     （D=3）
```

`r2` 也逐位相同（`float32(r*r)`；`r=1.0` 时 `r2 = 1.0` 精确可表示，边界就是 1.0 这个数本身）。
`r<=0`/NaN 时两边都直接判"整段 `(-1,-1)`"，行为一致。

### 6.3 唯一残留的不同构风险：编译期 FMA 收缩（并附实测影响）

`a0 * a0 + a1 * a1` 是"乘加"表达式，C/C++ 允许编译器把它收缩成
`fma(a0, a0, a1*a1)`（**一次舍入**而不是两次）。GCC/Clang 默认 `-ffp-contract=fast/on`，
而 ccec 是 clang 系、AICore 标量单元是 ARMv8 有 FMA 指令 ⇒ **这条风险在真机上真实存在**
（本机 x86-64 baseline 没有 FMA 指令，所以本地编译观察不到，这也是为什么只能"量化影响"而不能"实测"）。

量化（1e6 组随机 f16 对）：

| 对照 | D=2 位型不同 | D=3 位型不同 |
|---|---|---|
| kernel vs numpy 参考 | **0** | **0** |
| kernel vs FMA 收缩 | 43243（4.32 %） | 30815（3.08 %） |
| kernel vs 乱序累加 `(a0²+a2²)+a1²` | 0（D=2 无第三项） | 93653（9.37 %） |
| kernel vs float64 累加后回落 f32 | 80353（8.04 %） | 179326（17.93 %） |

**但这些"位型不同"能不能在 `r = 1.0` 边界上翻判定？** 不能（差 ≤1 ulp，只有在某个方案把 `d2`
**正好压在 `r2` 上**、另一个落在 `r2±1ulp` 时才会翻）。实测（2e7 组/维）：

```
D=2: r2=0.25  恰好==r2 0 条 → 翻转 0 ;  r2=1  恰好 5 条 (2.5e-7/对) → 翻转 0 ;
     r2=4     恰好 1 条        → 翻转 0
D=3: r2=1     恰好 1 条        → 翻转 0 ;  其余 0 条
```

⇒ 换算：每 1e5 个 (查询,点) 对期望翻转 ~0.01 个；即使翻 1 个槽，也只动
`precision` 1/320 = **0.003**，与实测 0.2–0.7 的缺口差**两个数量级**。
（对比：真正的"顺序错"在 D=3 上能改 9.4% 的 `d2`、真正的"窗口错"能改整片的命中集合 —— 量级完全不同。）

---

## 7. 附带发现（不在假设范围内，但记一笔）

`r > 0` 且 `r*r` 在 float32 下**溢成 0**（需要 `r < 1.1e-19`）时，两边语义分岔：

* kernel `radius.cpp:125` 的 `if (r2 > 0.0f)` ⇒ **整段扫描被跳过** ⇒ 该查询全 `(-1,-1)`；
* 参考 `radius_ref.py:579` 只挡 `not (r32 > 0)`，`r2 == 0` 时仍走 `d2 <= r2`
  ⇒ 若存在与查询**完全重合**的点（`d2 == 0.0`），参考会产出命中。
  （参考自己的 selftest `:1440-1443` 对这条只断言"不崩"，没有断言命中/不命中。）

这条要求 `r` 小到 `1e-19` 量级（那种用例 golden 几乎全空），与用例 2 的 WA 无关，
也**不属于**本次被检验的假设。

---

## 8. 自检与只读纪律

* `verify_lf.py`：全部文本产物 `CRLF=0`、控制字符 `0`（`\n`/`\t` 之外）、均以 `\n` 结尾 ⇒ **OK**。
* 本目录外未改任何文件；核对的三个只读文件 md5 见 §1（与 §1 表一致）。
* 未 `git commit`，未提交判题。

产物清单（`build/_halffuzz/`）：

| 文件 | 内容 |
|---|---|
| `half.cpp` | 逐字抄录的两段函数 + 65536 穷举驱动（`#include <cstdio>/<cstring>/<cstdint>`，无 Ascend 头文件） |
| `half_out.txt` | 65536 行 `<bits_hex> <float_bits_hex>`（纯 ASCII / 纯 LF，md5 `420AFFA934F9D0E08736BFC5157B128A`） |
| `half_stderr.txt` | 一行：`OK: union == memcpy on all 65536 patterns` |
| `run_half.py` / `cmp_half.py` / `exact_check.py` / `f16_sweep.py` / `d2_order.py` / `all.py` / `verify_lf.py` | 复算脚本 |
| `cmp_out.txt` / `cmp_summary.json` / `diffs_big.txt` / `diffs_ulp1.txt` / `diffs_nanmix.txt` | 与 numpy 对拍的台账（三个 diff 文件均为空清单） |
| `exact_out.txt` / `exact_summary.json` | 精确有理数独立验证 |
| `f16_sweep_out.txt` | 1e6 抽样踩雷率 |
| `d2_order_out.txt` | d2 精度/顺序/同构性/FMA 影响/边界翻转率 |

---

## 9. 给"追 f16 那条线"的收尾建议

这一次审计把"解码/算术"这条路径**封死**了：无论判题用例 2 的输入 dtype 是 `float16` 还是
`float32`，我们的 `d2` 与 golden 的 `d2` 都是逐位相同的（唯一的例外是 FMA 收缩那条，量级
`~2.5e-7/对`、只动 0.003 的 `precision`，不可能是 0.2–0.7 的来源）。

⇒ 用例 2 的 WA 只能来自**语义**（窗 / 起点 / 选哪 K 个 / 落批 / `row1` 坐标系），
与 `AGENTS.md` §0.1 的结论一致。继续往"数值精度"方向排查是浪费炮次。
