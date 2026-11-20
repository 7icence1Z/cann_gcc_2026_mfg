# -*- coding: utf-8 -*-
"""给 QUEUE_1120 追加 §7.10.10：逐行读完官方同题 kernel（265 行）后的可用结论。"""
import io, sys
sys.stdout.reconfigure(encoding='utf-8')
P = r'D:\cann_gcc_2026_mfg\build\overnight\QUEUE_1120.md'
t = io.open(P, encoding='utf-8', newline='').read()
assert '### 7.10.10' not in t

ADD = '''
### 7.10.10 逐行读完官方同题 kernel（265 行，`build/refhunt/_driving/kernels__op_kernel__radius.cpp`）后的四条可用结论

> 定级：这是 **refs 算子库 JSONL 里收进来的一份真机编过的实现**（不是 golden —— 它的判据写成 `d2 < r`，
> 而题面是 `d2 <= r*r`，所以**它的语义不可当 oracle**）。但它的 **API 用法是 8/8 级别可信的**，这才是我们要抄的东西。

1. **它的主循环骨架 = 我们 `RadiusGridScan` 的稠密臂**：外层遍历本批 Y 点（查询），内层把整批 X 点当向量。
   `Adds/Mul/Add` 三段 → `CompareScalar(maskUint8, dist, r, CMPMODE::LT, count)` →
   **`GatherMask(dst, src0, mask, true, count, {1,1,0,0}, selectCnt)` 且 `dst == src0`（in-place）** →
   `DataCopyPad` 只写出 `selectCnt` 个元素。⇒ **我们第 151 炮的 in-place 形态与它逐字同形**，
   它崩的唯一剩余解释确实只剩"喂进去的两个张量没 256 B 对齐"。
2. **`maskBuf` 的真实尺寸 = `bufferSizePoints / 2 / sizeof(int32_t)` = 4 KB**（`bufferSizePoints = 32 KB`），
   而 4096 点只需 512 B ⇒ **官方自己也是 8× 超配**。⇒ "掩码落点必须刚好等于点数"这条假设**已死**，
   `v353-bigmk`（`LV_MK` 288 → 1024）作为备选仍然合理，但它的正当理由**只剩"顺带恢复 256 B 对齐"**。
3. **`ALIGN_NUM_64 = 64` 在官方代码里是"元素个数"**（`numBatchPointsAligned = (N + 64) / 64 * 64`），
   对 fp32 正好 = 256 B ⇒ 注释里那句 "256B alignment" 说的是 **count 取整到 256 B**；
   而 buffer 起点靠 `InitBuffer` 各槽尺寸都是 4 KB 的整数倍（32768 / 16384 / 4096）**天然 256 B 对齐**。
   ⇒ **两条都要**：`count` 64 元素对齐（我们本来就是 `al`）+ **槽位起点 256 B 对齐**（第 152 炮唯一的改动）。
4. **`DataCopyPad` 的 `blockLen` 允许非 32 B 倍数**（官方写 `selectCnt * sizeof(float)`，而 `selectCnt` 任意、
   目标 GM 偏移 `numOutputPoints` 也任意）⇒ **"逐槽标量 `SetValue` 写输出"不是必须的**。
   一旦稠密臂跑通，**输出这段可以整段换成 `DataCopyPad`**（c4–c6 的写盘量不小），
   这是我们目前**完全没用上的一个向量化口子**，列为第 152 炮之后的第一个性能候选。

> 其余差异（它用 workspace 做跨核 `AtomicAdd` 汇总、`workspace != 0`）**我们不能抄**：
> 题规要求 `workspace_bytes = 0`，且 workspace 的 `aclrtMalloc` 实测 +920~1020 µs。
'''

out = t.rstrip('\n') + '\n' + ADD
assert '\r' not in out
io.open(P, 'w', encoding='utf-8', newline='\n').write(out)
print('QUEUE_1120.md -> %d B' % len(out.encode('utf-8')))
