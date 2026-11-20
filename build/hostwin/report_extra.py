#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""[v170-hostwin] 给 REPORT.md 追加 B / D / E / F / G 五节（幂等：从第一个 '## B.' 起截断重写）。

为什么单独一个脚本：run_equiv.py 每次都会重写 REPORT.md 的 A 段与逐用例表，
手工追加的段落会被冲掉；把这五节集中在这里，重跑 run_equiv.py 之后一条命令即可复原。
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def read(name):
    p = os.path.join(HERE, name)
    if not os.path.isfile(p):
        return '(缺文件 %s)' % name
    with open(p, 'r', encoding='utf-8', errors='replace') as f:
        return f.read().rstrip('\n')


def read_json(name):
    p = os.path.join(HERE, name)
    if not os.path.isfile(p):
        return {}
    with open(p, 'r', encoding='utf-8') as f:
        return json.load(f)


B = u'''## B. 提交前门禁（B 项验收原文）

### B.1 本次实跑（`tools/pre_submit.py ... --semantics contract`，带本地 sim 所需的环境）

```
%s
```

⇒ **`RESULT: PASS 可以提交`**（rc=0）。关键一行是 `[S6] 实现语义 = suffix-attrlocal-global-scan`：
说明 `tools/radius_ref.py` 的语义矩阵里**已经有一格**与本包的实现逐元素全等（12 个参考用例，错元素 0）。

⚠️ 这一条**只证明"本包的实现 = 本地矩阵里某个命名格"**，不等价于"判题机 golden = 那一格"：
用例 2 的真机 precision 仍是 0.525/0.70 档（`build/shots_cache.json`），
矩阵是本地对题面的复述，不是 oracle。AGENTS §6 的口径照旧：本地绿 ≠ 真机绿。

### B.2 与基线的对照（同时刻，同一命令）

```
%s
```

⇒ 基线 v115 与 v170 落在**同一个格**（`suffix-attrlocal-global-scan`），与 A 段的 205/205 互相印证。

### B.3 历史：12:37 那一次的 `RESULT: FAIL` 是**继承自基线**的，不是本变体引入的

12:37 首次跑门禁时，v170 与 v115 **双双** `RESULT: FAIL 不许提交`，且残差表逐字节相同：

```
%s
```

当时的最近格是 `suffix-attr-global-scan`，残差 31 个元素；两个包同残差 ⇒
差异来自"本地矩阵缺一格（attr 门控 + 局部剔除 = attrlocal）"，而不是 host 代算改动本身。
随后上游把 `suffix-attrlocal-global-scan` 补进矩阵，两包同时转 PASS（B.1/B.2）。
按验收条款 B 的要求：**没有为了让门禁变绿而改语义**，残差证据原样留在这里。

### B.4 三条互不依赖的等价信号

| # | 信号 | 命令 | 结果 |
|---|---|---|---|
| 1 | 205 用例 IO dump 逐字节 | `python build/hostwin/run_equiv.py` | **205 / 205** |
| 2 | 内置参考自洽 | `python tools/radius_hostsim.py --all` | **519 / 519**（两包相同） |
| 3 | 12 用例 × 全矩阵的错元素表 | `python tools/cell_diff.py` | 两包的 41×12 残差表**逐字节相同** |
'''

D = u'''## D. 决策真的搬走了吗：两个探针（mode 1 / mode 2）

`run_equiv.py` 走的是本地 sim 的 IO 模式，那个 DRIVER **直接构造** `RadiusCoreArgs a;`
（不经过 host 的 `SetTiling`），所以它只跑到结构体默认值 `winMode = 0` —— 只验了 mode 0。
两个非默认档必须单独证，做法都是"只改默认初始化器"的探针副本（源文件不动）。

### D.1 mode 1（无主批沿用最后 x 批后缀窗）：`python build/hostwin/mode1_probe.py`

```
%s
```

### D.2 mode 2（bx <= 1 时的 host 默认：整段窗 + 核内不带批机器）：`python build/hostwin/mode2_probe.py`

```
%s
```

两条读数的意义：
* `[P1]` 证明 `a.seg` 在 v170 的代码路径上出现 **0 次**（基线是 2 次）⇒ 窗决策确实不在核里了；
* `[E1]` 证明**新默认档 mode 2 与 mode 0 在 67 个 bx<=1 用例上逐字节相同** ⇒ 换档不改输出；
* `[E2]` 证明 mode 2 不是死代码：在 bx>1 的 138 个用例里有 67 个与 mode 0 不同（正是"无主批"那一格）；
* `[P2]/[P4]/[P3]` 证明实验档 mode 1 只改无主批的窗起点，手算 20/20 对得上。

### D.3 结构体布局（`build/hostwin/layout_check.cpp`）

```
%s
```

⇒ `winMode` 在 40 B、`sizeof = 44`、默认 0，与基线前 40 B 逐字节同布局，没有 padding 变化。
'''

E = u'''## E. 循环体的形态（"决策在循环外"这件事怎么落地）

| | 基线 v115 | v170-hostwin |
|---|---|---|
| 窗策略判定 | 每条查询在循环体里 `if (a.seg) { if (b < a.bx) ... }` | 每条核区间**一次**（`mode` 提到循环外） |
| 批边界 | 每查询 `py[b+1] <= i` 比较 + `py[b]` 标量读 | 缓存在 `nextY/curYb/curXb` 寄存器里，**跨批那一次**才读 GM |
| `i - yb` | 每个候选点重算 | 每条查询算一次（`ignRel`） |
| 4 点展开 | 4 个 d2 **先算完再判** | 同左（首版曾改成"算-判-算-判"，结构上更差；真机差读不出来，见 G.1） |
| `bx <= 1` 时 | 仍走批循环（`useBatches` 为假，但每查询仍读 `py[0]`） | mode 2：**没有批机器**，`ptr_x/ptr_y` 一个字节都不读 |

CORE 段（`radius.cpp` 第 58–287 行标记之间）是纯标量、无 AscendC API，本地 g++ 可编译 —— 
这是 `radius_hostsim.py` 能把它抽出来跑的前提，也是 205 用例能做逐字节比较的前提。
'''

F = u'''## F. 备注与已知边界

1. **`bool seg` 字段留着不删**：本地 sim 的 DRIVER 会写 `a.seg`，删了驱动编不过；
   v170 的代码路径上一个字节都不读它（D.1 的 `[P1]` 就是这条的机械证明）。
2. **`winMode` 必须有默认成员初始化器**（`= 0`）：IO DRIVER 直接 `RadiusCoreArgs a;`，
   不走 `SetTiling`，否则读到栈垃圾（v21 的 `seg` 字段踩过这个坑）。
3. **越界值 fail-safe**：`td.winMode > 2` 一律按 0 处理，保证 host 写错也不会掉出等价语义。
4. **不改语义换绿**：B.3 的 FAIL 是继承的，等上游补矩阵，没有动 `<=`、没有动扫描序、没有动 `(-1,-1)`。
5. **本报告里的 µs 一律来自判题机**（`build/shots_cache.json`）；本机 x86 的 µs 只能比结构、不能当性能结论（G.2）。
'''

G_TMPL = u'''
## G. 为什么 TP1 没有显著变快 / "全部搬到 host" 为什么不行

### G.1 先纠正我自己的一个错误归因：跨时刻比较把噪声读成了代码差

| 变体 | 判题时刻 | sid | 用例 1 | 用例 2 |
|---|---|---|---|---|
| v115-suffixlocal | 04:02:53 | `6afb616d6bd0f9be371fb5f9` | **36.637 µs** | 0.70 |
| v170-hostwin（本包首版） | 12:40:27 | `6afbdabb6bd0f9be37cc7a25` | **41.717 µs** | 0.525 |
| **v115 重交（同夜基线对照）** | 12:49:41 | `6afbdce56bd0f9be37d02210` | **44.165 µs** | 0.5875 |

拿 v170(12:40) 比 v115(04:02) 会说"慢 14%"。但**同一个 v115 源码在 12:49 重交是 44.165 µs**，
比它自己 8 小时前的读数慢 **20.6%** ⇒ 那 5 µs 的差**不是代码差，是时刻差**。
按 AGENTS §5.5（候选包必须与「同夜重交的基线」逐格比），v170 首版相对同夜基线是 **0.945×（快 5.5%）**。

⇒ 两条硬结论（这是本变体最贵的一条读数）：

1. **TP1 的判题噪声 ≈ ±10~20%**（同一份源码、用例 1 是固定数据，实测 36.637 / 44.165）。
   任何 5~15% 的改进都**无法用单炮裁决**；要比就同夜重交基线、或者攒到 ≥1.5× 的量级。
2. 我此前"v170 首版把 bool 串行门控塞进 4 点展开 ⇒ 倒退 14%"的归因**建立在跨时刻比较上，已撤回**。
   "先算后判"的结构仍然保留（它不会更慢、且与基线同形），但**不能声称它买回了 5 µs**。

### G.2 "host 代算窗"在 TP1 上不可能显著变快的三个层因

| # | 原因 | 量化 |
|---|---|---|
| 1 | **决策本来就不是成本** | 基线的窗决策是"每查询 1 次分支 + 1 次 `py` 标量读"；TP1 的扫描是 ~25.7 µs 的量级 ⇒ 决策占比 **<1%**，落在噪声下 |
| 2 | **默认档必须逐位等价** | 等价 ⇒ 核里干的是同一批活；把决策搬到 host 只能**少几条标量指令**，不可能改变数值计算 |
| 3 | **真正的时间在扫描与固定地板** | 零扫描地板 10.9 µs（启动 + 取 tiling + 全额填 `(-1,-1)`）、扫描 ≈25.7 µs（70%），见 G.4 |

⇒ 所以"host 代算窗"这一版的价值**不在提速**，而在：把策略变成一个显式 id（A/B 只改 host 一行）、
把 `bx <= 1` 拓扑下的批机器整段删掉（mode 2：核内 0 次 ptr 读）、并让"决策在循环外"这件事可机械核验。

### G.3 本地量不出来（这也解释了为什么必须靠炮）

`python build/hostwin/bench/bench.py`（x86 标量代理，同一份数据、只换循环结构）：

```
{BENCH}
```

三份 kernel 的 checksum **逐位相同**（等价性又一信号），但时间差在 ±2% 内 ——
**x86 的乱序执行会自动掩盖依赖链**，ccec 的标量流水不会。
按 AGENTS §5.3/§5.5：本地这一栏只能读"结构对了"，**不能读性能**；∆ 的符号只能由真机炮给，
而真机的噪声（G.1）又比待测的 ∆ 还大 —— 这就是 TP1 这一格现在的处境。

### G.4 "把全部东西放到不计时的 host，kernel 只留一点点" —— 这个前提在本题不成立

三条**本仓已实测**的事实（都不是推断）：

| 事实 | 出处 | 含义 |
|---|---|---|
| `workspace` 的 `aclrtMalloc` **计入算子耗时**，实测 +920~1020 µs | `docs/01` 第 158 行、`docs/repo-distillation.md` A3、AGENTS §3 | 计时区间**包含 host 侧 API 调用**，没有"不计时的 host" |
| TilingData 结构体拷贝是 **µs 级**（3.0 µs，占 TP1 的 6.6%、占零扫描地板的 27%） | `docs/speedup-playbook.md` 第 36 行、E3 | 连 host→kernel 的**元数据**都要过计时表，何况数据 |
| 零扫描地板 = **10.9 µs**（启动 + 取 tiling + 全额填 `(-1,-1)`）；扫描 ≈34.7 µs | `docs/speedup-playbook.md` §〇（v04 探针、v07 减法） | TP1 = 36.6 µs 的构成：固定 ~10.9 + 扫描 ~25.7 |

⇒ 真正值钱的是**扫描那 25.7 µs**（约 70%），而它必须读 `x`/`y` 的**数据**才做得出来。
host 要碰数据就得 D2H/H2D，这笔账无论怎么算都是亏的：

| 量 | 上界（题面约束 N,M ≤ 1e6、D ≤ 3、M·K ≤ 4e6） | 代价 |
|---|---|---|
| D2H `x` + `y` | (N+M)·D·4 B ≤ **24 MB** | ≥1 ms（PCIe ≈25 GB/s），**≥27× 整个 TP1** |
| H2D `out` | 2·M·K·8 B ≤ **64 MB** | ≥2.6 ms，**≥70× 整个 TP1** |
| 单次 D2H 同步延迟 | — | 10~20 µs，≈0.5× TP1，**8 个用例各付一次** |

即使把规则放到一边，这条路的**下限也比现状慢两个数量级**；而题面第 605 行把这条路直接列进了禁止事项：

> **禁止事项**：**禁止回退到 CPU**；禁止按距离排序或改变扫描序输出契约；禁止跨 batch 配对；
> 禁止未命中槽位填充 `(-1, -1)` 以外的值（含 0）。

### G.5 所以"kernel 只留一点点"在本变体里被落成了什么

| 能搬的 | 搬到哪 | 本包状态 |
|---|---|---|
| 窗策略（按批/整段/无主批） | host tiling → `winMode` | ✅ 已搬（`a.seg` 在核里 0 次引用） |
| `r <= 0` 的归零、`r2` 计算 | host tiling | ✅ 已搬 |
| D / dtype 的模板分派 | host（tiling_key） | ✅ 已搬 |
| 核数 / 每核查询区间 | host（`blockDim = min(AIV, m)`，`q0/q1` 闭式） | ✅ 已搬 |
| workspace | 恒 0 | ✅（AGENTS §3 的 920~1020 µs 惩罚规避） |
| 批边界标量读 | 寄存器缓存（跨批才读一次） | ✅ 已减（mode 2 时 0 次） |
| **距离计算 / 判据 / 落槽** | **必须留在核里** | ❌ 不能搬（要数据；且"回退 CPU"是禁止项） |

⇒ host 侧代算的边界 = **只吃 shape 与 attrs，不碰张量内容**。这条边界之内已经搬空；
要再往下砍，只剩"把扫描本身向量化"（`docs/speedup-playbook.md` §二的 E8：`CompareScalar`+`GatherMask`
粗筛 + 只在命中段做标量 first-K），那是换算法族，不是搬家 —— 也是唯一有可能把 TP1 拉进 2× 的方向。
'''


def main():
    report = os.path.join(HERE, 'REPORT.md')
    with open(report, 'r', encoding='utf-8') as f:
        text = f.read()
    cut = text.find(u'\n## B.')
    if cut >= 0:
        text = text[:cut]
    text = text.rstrip('\n') + '\n\n'

    probe = read('probe_result.json')
    mode2 = read_json('mode2_result.json')

    bench_path = os.path.join(HERE, 'bench', 'bench_out.txt')
    bench = read(os.path.join('bench', 'bench_out.txt')) if os.path.isfile(bench_path) else '(未跑)'

    out = text
    out += B % (read('pre_submit_env.txt'), read('pre_submit_v115_env.txt'),
                read('cell_diff_v170.txt')) + '\n'
    out += D % (read('probe_out.txt') if os.path.isfile(os.path.join(HERE, 'probe_out.txt'))
                else '(见 probe_result.json：%s)' % json.dumps(probe, ensure_ascii=False),
                read('mode2_out.txt') if os.path.isfile(os.path.join(HERE, 'mode2_out.txt'))
                else '(见 mode2_result.json：%s)' % json.dumps(mode2, ensure_ascii=False),
                read('layout_out.txt')) + '\n'
    out += E + '\n'
    out += F + '\n'
    out += G_TMPL.replace('{BENCH}', bench)
    # H 节放在独立 .md 里再拼接：CJK/百分号/引号太多，内嵌成 Python 字符串会被转义坑两次
    h_path = os.path.join(HERE, 'h_section_tmpl.md')
    if os.path.isfile(h_path):
        with open(h_path, 'r', encoding='utf-8') as f:
            h = f.read()
        if not h.endswith('\n'):
            h += '\n'
        out = out.rstrip('\n') + '\n\n' + h

    with open(report, 'w', encoding='utf-8', newline='\n') as f:
        f.write(out)
    print('REPORT.md 已更新：%d B' % len(out.encode('utf-8')))
    return 0


if __name__ == '__main__':
    sys.exit(main())
