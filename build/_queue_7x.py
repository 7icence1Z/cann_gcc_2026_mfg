# -*- coding: utf-8 -*-
"""给 QUEUE_1120.md 追加 §7.6 预登记 + §7.7 队列级背书纪律。"""
import io, sys
sys.stdout.reconfigure(encoding='utf-8')
P = r'D:\cann_gcc_2026_mfg\build\overnight\QUEUE_1120.md'
t = io.open(P, encoding='utf-8').read()
assert '\r' not in t
before = len(t.encode('utf-8'))

ADD = """
### 7.6 第 147 炮预登记（`v340-gridgm` 修复版，04:54:52）

判据顺序：先看有没有读数，再看快不快。**任何一格 `precision < 1` 都优先按语义问题处理，不当成性能读数。**

| 读数形态 | 结论 | 下一发 |
|---|---|---|
| `Compile Error` / 零读数 | 还有未背书调用 | 把报错原文贴给 g1 + r1，第 148 炮改成「只动一处」的最小包 |
| 8/8 `Pass`，c4/c5/c6 ∈ [0.5, 3] ms | 稠密驻留向量扫族成立（第二次换算法族） | 第 148 炮 = fp16 版（c3/c7）；第 149 炮 = 与 `v343-tinypro` 合并 |
| 8/8 `Pass`，c4/c5/c6 仍 9–13 ms | 稠密扫只兑现了小头 ⇒ 残量不在「格内扫描」，在「建格 / 多轮」 | 先查 `GRID_QMAX = 512` 的轮数（每轮重复建格 ⇒ 工作量 ×⌈m_c/512⌉） |
| 8/8 `Pass`，c4/c5/c6 退回 60–133 ms | 探针 1 在真机 fail-closed（走 `return false`） | 只改一条：`valid` 补齐到 32 的倍数后重跑探针 |
| 某格 `precision < 1` | `Gather` 字节偏移 46,080 B 超出已证上限（24,576 B） | `NB` 降到 2048 重发 |
| 只有 c1 慢 >15% | 探针的固定成本压在小格上 | 探针只跑首块 |

**逐格报账格式（硬性）**：c1…c8 每格写 `µs + t/tbest`，并给出**相对第 144 炮的倍数**；不许只写均分。八格里凡未动的，要写清「为什么未动」。

### 7.7 队列级纪律：签名背书必须落到「文件:行号」

第 146 炮换来的规则，从包级升到队列级：

1. 任何一个新出现的 AscendC 调用（含同一调用的新 dtype / 新模板参数），交付时必须给出**背书来源的具体 `文件:行号`**，且该文件必须在真机上编过。
2. **枚举常量也算新 API** —— `CMPMODE::GT` 就是这么冒出来的：本仓没出现过的枚举值要单列，并安排一次顺带的真机曝光（第 147 炮就兼任这一发）。
3. 索引 / 偏移张量的 dtype 是本题最贵的坑：`CreateVecIndex` 与 `GatherMask` 要 **`int32_t`**，`Gather` 的偏移表要 **`uint32_t`**，**两者必须用两块 UB，不许共用一张表**。
4. `#if NRC_GM_PLANE` 里的代码不参与编译 ⇒ 里面的 `DataCopyPad` 既不算背书，也**不许**拿它给同文件别处的调用做担保。
5. hostsim 全绿 **不等于** 真机能编过：`RADIUS_HAVE_VEC` 在 `[CORE-BEGIN]` 之前，向量段在本地从不编译。
"""

t = t.rstrip('\n') + '\n' + ADD
assert '\r' not in t
io.open(P, 'wb').write(t.encode('utf-8'))
after = len(t.encode('utf-8'))
ctrl = [c for c in t if ord(c) < 0x20 and c not in '\n\t']
print('before %d after %d delta %+d ctrl %d' % (before, after, after - before, len(ctrl)))
