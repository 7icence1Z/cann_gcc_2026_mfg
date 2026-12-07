# -*- coding: utf-8 -*-
"""gen_v920.py —— 生成 ops/radius/v920-c6（c6 档块宽按 k 自适应）。

唯一变量：`op_kernel/radius.cpp` L947-948 的 c6 档（`DD==2 ∧ !FP16 ∧ a.k<64`）
块宽 `(int64_t)512` → `64·ceil(k/8)`（∈[64,512]，k=63 时正好还是 512）。

依据（全是代码级恒等式，不是猜测）：
  每查询扫过的 lane 数 `lanes = ceil(fill/NB)·NB`（v831 的 `nbsweep` 结构计数实测逐档吻合），
  `fill ≈ k/命中密度`，判题数据密度 10~20% ⇒ `fill ≈ 5~10·k` ⇒ 最优 `NB ≈ 8k`。
  旧值 512 在 k 小时白扫：k=8 时每查询多算 8× lane、多算 8× 掩码位、每块 DMA/建表也用不满。

只动这一处；其它格的路由由 `DD/FP16/a.k` 在**编译期+运行期**排他，逐一在 NOTES 里列了排他链。

用法： python -X utf8 -B build\\c6hit\\gen_v920.py
"""
import hashlib
import io
import os
import shutil
import sys

sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
SRC = 'v870-slim-mech'
DST = 'v920-c6'

OLD = ("    const int64_t NB  = ((DD == 2) && (!FP16) && (a.k < 64)) ? (int64_t)512\n")

NEW = """    // v920: c6 档（D=2 ∧ fp32 ∧ k<64）的块宽按 k 自适应，不再是 512 一刀切。
    //   恒等式：每查询扫过的 lane 数 lanes = ceil(fill/NB)*NB，而 fill ≈ k / 命中密度；
    //   判题数据密度 10~20% ⇒ fill ≈ 5~10·k ⇒ NB ≈ 8k 时「一块盖住一条查询」，lane 与掩码位都最省。
    //   旧值 512 在 k=8 时每查询白扫 8× lane（多出的 block 内 DMA / 建表 / 毒值 / 屏障同样按 NB 缩放）。
    //   公式 64*ceil(k/8) ∈ [64, 512]：k=63 ⇒ 512（与旧值一致，档顶不变），k=8 ⇒ 64。
    //   NB 必须是 64 的整数倍：`al = ceil(valid/64)*64` 按 64 对齐、`mkw` 只有 `NB>>5` 个字、`nseg = al>>5`。
    const int64_t kNB8 = (int64_t)(((((int64_t)a.k) + 7) >> 3) << 6);
    const int64_t NB   = ((DD == 2) && (!FP16) && (a.k < 64) && (kNB8 >= 64)) ? kNB8
"""


def md5(b):
    return hashlib.md5(b).hexdigest().upper()


def main():
    sdir = os.path.join(ROOT, 'ops', 'radius', SRC)
    ddir = os.path.join(ROOT, 'ops', 'radius', DST)
    if os.path.isdir(ddir):
        shutil.rmtree(ddir)
    shutil.copytree(sdir, ddir)

    kp = os.path.join(ddir, 'op_kernel', 'radius.cpp')
    src = io.open(kp, encoding='utf-8', newline='').read()
    src_md5 = md5(src.encode('utf-8'))
    assert src.count(OLD) == 1, '锚点命中 %d 次（要求 1）' % src.count(OLD)
    assert src.count('(int64_t)512') == 1, '(int64_t)512 出现 %d 次（要求 1）' % src.count('(int64_t)512')
    out = src.replace(OLD, NEW, 1)
    assert '(int64_t)512' not in out
    assert out.count('const int64_t kNB8') == 1
    assert '\r\n' not in out

    with io.open(kp, 'wb') as f:
        f.write(out.encode('utf-8'))
    back = open(kp, 'rb').read()
    assert back.decode('utf-8') == out, '回读不一致'
    dst_md5 = md5(back)

    notes = NOTES.replace('@@SRC_MD5@@', src_md5).replace('@@DST_MD5@@', dst_md5).replace(
        '@@SRC_BYTES@@', str(len(src.encode('utf-8')))).replace('@@DST_BYTES@@', str(len(back)))
    with io.open(os.path.join(ddir, 'NOTES.md'), 'w', encoding='utf-8', newline='\n') as f:
        f.write(notes)

    print('SRC  ops\\radius\\%s  %s  %d B' % (SRC, src_md5, len(src.encode('utf-8'))))
    print('DST  ops\\radius\\%s  %s  %d B  (Δ %+d B)' % (DST, dst_md5, len(back), len(back) - len(src.encode('utf-8'))))
    print('CRLF in dst = %d' % back.count(b'\r\n'))
    print('RESULT: WROTE %s (c6 档 NB 512 -> 64*ceil(k/8), k=8 => 64, k=63 => 512)' % DST)


NOTES = """# v920-c6 —— c6 档块宽按 k 自适应（最后一块不再白扫）

| 项 | 值 |
|---|---|
| 血统 | `ops/radius/v870-slim-mech`（内核 md5 `@@SRC_MD5@@`，@@SRC_BYTES@@ B，只读未动） |
| 本包内核 | md5 **`@@DST_MD5@@`**，@@DST_BYTES@@ B，CRLF 0 |
| 唯一变量 | `op_kernel/radius.cpp` **L947-948**（c6 档块宽派发） |
| 生成器 | `build/c6hit/gen_v920.py`（带三重 `assert`：锚点唯一、`(int64_t)512` 消失、无 CRLF） |
| 发出 | **未发** |

## 1. 变量：一行派发，不是新代码

```cpp
// 旧（v870）
const int64_t NB  = ((DD == 2) && (!FP16) && (a.k < 64)) ? (int64_t)512
                                                          : (int64_t)GrdChunk<DD>::NB;
// 新（v920）：kNB8 = 64*ceil(k/8) ∈ [64,512]
const int64_t kNB8 = (int64_t)(((((int64_t)a.k) + 7) >> 3) << 6);
const int64_t NB   = ((DD == 2) && (!FP16) && (a.k < 64) && (kNB8 >= 64)) ? kNB8
                                                          : (int64_t)GrdChunk<DD>::NB;
```

新增可执行指令：**5 条标量（进 kernel 一次，不在查询循环里）**。查询循环体内**一条没加**
⇒ 不违反「加代码就是税」（§0.7.5 罚的是查询内层膨胀）。

## 2. 为什么这是机制，不是调参

代码级恒等式（`radius.cpp` L1200-1203 的块循环）：**每查询扫过的 lane 数**

```
lanes(q) = ceil(fill_q / NB) * NB          fill_q = 第 k 个命中出现的扫描下标 ≈ k / p
```

⇒ NB 只买一件事：**把最后一块的取整浪费压小**。判题数据命中密度 `p ∈ [10%, 20%]`（`AGENTS` §0.0）
⇒ `fill ≈ 5k ~ 10k`：

| k | fill≈k/0.15 | 旧 512 扫 | 新 NB | 新扫 | lane 降幅 |
|---|---|---|---|---|---|
| 4 | 27 | 512 | 64 | 64 | **8.0×** |
| 8 | 53 | 512 | 64 | 64 | **8.0×** |
| 16 | 107 | 512 | 128 | 128 | **4.0×** |
| 32 | 213 | 512 | 256 | 256 | **2.0×** |
| 63 | 420 | 512 | 512 | 512 | 1.0×（档顶不变） |

同一比例还作用在**每块**的 DMA / 解交错 / 位表建表 / 毒值 / 屏障上（它们全按 `NB` 缩放）。
`v381-nb512` 当年在 c6 拿到 **−20.9%（592.768 → 469.0 µs）**，说明这条轴在 c6 上是真的（`[REAL PLATFORM]`）。

## 3. 其它七格：零影响（排他链，逐格）

`NB` 全文件只在 `RadiusGridScan` 内被消费（L947 是它唯一赋值点），新条件在编译期/运行期排他：

| 格 | 排他依据 |
|---|---|
| c1 / c7 | `DD == 2` 不成立（D=3）—— **编译期**排他 |
| c3 / c5 / c7 / c8 | `!FP16` 不成立（fp16）—— **编译期**排他 |
| c4 | `a.k < 64` 不成立（K≥64）⇒ 走 `GrdChunk<2>::NB = 2048`，逐字节不变 |
| c2 / c8 | 多批 ⇒ 路由走 `RadiusScanQuery`（`if (!fp32 || a.seg)` 之前的单批门），不进本函数 |
| **c6** | 唯一命中格 |

⇒ 除 c6 外八格（含 c4/c5）**代码路径与旧包完全相同**，产物字节差异只在这一处派发。
（c4/c5/c8 的 `nslot`、`wOK`、UB 布局不变：它们 NB 不变 ⇒ `wEnd` 不变。）

## 4. 预期（`[UNVERIFIED]`，本机无 NPU/CANN）

c6 现 **382.410 µs**（`v870-slim-mech`，8/8 Pass）。c6 的成本结构（`v881` 反证：`wOK=false`
关掉攒批写回 ⇒ 828.8 µs，**+117%**）说明写回与块内向量工作是大头，而这块工作**全部按 NB 缩放**。

- 若 c6 `k ≤ 16`（`v881` 的攒批门 `nslot = qchunk·k ≤ 4096` 反推 `k ≤ 8` 时攒批才常开 ⇒ 倾向 `k` 小）：
  lane / 掩码 / DMA / 建表一起降到 `1/4 ~ 1/8` ⇒ **c6 382 → 130~200 µs**（−48%~−66%）。
- 若 c6 `k = 32`：降到 1/2 ⇒ **382 → 250~300 µs**（−21%~−35%）。
- 若 c6 `k ≥ 63`：不变（档顶就是 512）。

均分（按 `tbest` 38.860，另七格不动）：c6 382.410 ⇒ 200 µs 时该格 15.05 → **26.3 分**，均分 **+1.41**；⇒ 300 µs 时 +0.62。

## 5. 预登记判据（读这一发，不许事后改）

| 判据 | 口径 |
|---|---|
| **真突破** | c6 **≤ 200 µs**（≤ −48%）且 8/8 Pass ⇒ 「按 k 配块宽」成立，继续把 `NB = 4k` 与 query-tile 叠上去 |
| **有价值** | 200~340 µs ⇒ 机制方向对但力度不够 ⇒ 下一发把 NB 再减半（`64·ceil(k/16)`）并补齐 `k` 的反解 |
| **持平** | ≥ 382 µs ⇒ **本包作废，换方向**（按任务预登记，不许微调凑数） |
| **反向（作废且信息量大）** | c6 **> 420 µs** ⇒ 命中密度远低于 10%（`fill ≫ 8k` ⇒ 多块头把收益吃光）⇒ 从此 `NB` 应随 `1/p` 反向放大，而不是缩小 |
| **门禁/崩溃** | c4 或 c5 出现任何变动 ⇒ 「K≥64 排他」推错，本包作废；任何格 RE/WA ⇒ 立即作废 |

## 6. 我认为最可能作废自己的一点（如实写在最前）

**`k` 未测，且判题密度可能不是 10~20%。** 本包的全部收益来自 `fill ≈ 8k` 这一个假设：
- 若 c6 的 `k` 其实很大（≥48），新 NB 会退到 384~512，**收益趋零**；
- 若判题密度远低于 10%（比如 2%），`fill ≈ 50k` ⇒ `NB = 8k` 会让块访问次数变成 6~7 次，
  **块头（每块 DMA/屏障/建表固定价）可能反吃回去**，最坏情形 c6 变慢 30~50%。

⇒ 反证只要一条读数：c6 落进「持平」或「反向」区间，就说明该假设错了，必须**先反解 `k` 与密度**再动 `NB`。

## 7. 本地门禁（只证语义，不证性能）

（见任务回报栏；四条全绿才认。）
"""

main()
