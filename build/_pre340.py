# -*- coding: utf-8 -*-
import io, os
p = r'D:\cann_gcc_2026_mfg\ops\radius\v340-gridgm\NOTES.md'
t = io.open(p, 'rb').read().decode('utf-8')
assert '\r' not in t, 'CRLF!'
assert '预登记' not in t, 'already has'
hdr = [l for l in t.split('\n') if l.startswith('#')]
print('HEADERS:', hdr[-6:])

add = '''
## §8 预登记与读法（第 146 炮，2026-11-20 ≥04:24:39）

### 8.1 唯一变量

**`RadiusGridScan<DD>` 的函数体整体替换**：v332 的「逐查询 27 格散列扫描 + 每候选一次标量 `GetValue` 复核」→ 本包的
「每块一次 `DataCopy` 载入 + 5 趟向量累加 + `CompareScalar` + `GatherMask` 位压缩 + 零标量复核」。
签名、调用点、`n >= GRID_NB` 入口门、`return false` 退路**全部未变**；`op_host/radius.cpp` 与两个 tiling 头与 `v332` 逐字节相同（S3 实测只变 2 个文件）。
`NRC_GM_PLANE = 0`（B 路：交织 `DataCopy` + `DD` 次 `Gather` 拆平面 —— 第 140/144 炮已在真机上证过的搬运方式）。

### 8.2 预期

| 格 | 第 144/145 炮 µs | `t/tbest` | 预期 | 成立区间 | 负结果判据 |
|---|---|---|---|---|---|
| c4 | 12646.850 | 25.36× | **0.6–1.5 ms** | 0.5–3 ms | > 12.6 ms |
| c5 | 10340.127 | 50.15× | **0.5–1.3 ms** | 0.4–2.6 ms | > 10.3 ms |
| c6 | 9675.800 | 66.65× | **0.6–1.5 ms** | 0.5–3 ms | > 9.68 ms |
| c1 | 46.247 | 6.53× | ±15% 内 | 39–54 µs | > 54 µs |
| c3 / c7 | 2045.567 / 59.044 | 37.98× / 8.31× | **构造性不动** | ±8% | 任何 >15% 变化 |
| c2 / c8 | 17.203 / 13.537 | 3.23× / 2.61× | **构造性不动** | ±8% | 任何 >15% 变化 |

依据：稠密驻留扫的 ALU 地板（c4 ≈ 450 µs、c5 ≈ 197 µs，均衍生）＋ 每点 0.047–0.1 cycles，
而 v332 网格是「~27% 的点 × 每候选 5 cycles」。两者单价差约 13 倍 ⇒ 稠密版应优于网格版，而不是相反。
**c6 是本发的真正靶子**：它 pre-grid 是 3762.776 µs，网格把它拖慢 2.57 倍到 9675.800；
若本包 < 3762.776 µs，即证明「c4 的 25.36× 与 c6 的 66.65× 是同一个 `p·100` 单价项」这个成本模型成立。

### 8.3 读法（四种结果各指向什么）

1. **8/8 `Pass` 且 c4/c5/c6 ∈ [0.5, 3] ms** ⇒ 稠密驻留向量扫族成立，v332 的网格桶降级为"可以不要"；
   下一步立刻把同一形态搬到 **fp16 臂**（c3 37.98× / c7 8.31×）。
2. **8/8 `Pass` 但 c4/c5/c6 退回 60–133 ms 量级** ⇒ 探针 1 fail-closed 在真机上翻脸
   （`L1060/L1062` 两条掩码位序分支都不中，或 `L1083` 的 `maskCount = 32` 口径不符）
   ⇒ 下一步：把 `valid` 补齐到 32 的倍数再发（一条常量级改动），不要动别的。
3. **c4/c5/c6 出现 `precision < 1`** ⇒ 两处 `[存疑]` 之一：① `Gather` 的字节偏移量级
   （B 路 `ix[e] = e*DD*4` 最大 **46080 B**，真机已证范围只到 **24576 B** = 1.9× 越界）；
   ② 压缩结果升序假设。⇒ 下一步：`NB` 从 3840/4864 降到 **2048**，把 `Gather` 偏移压回已证范围（UB 也更宽裕）。
4. **只有 c1 变慢 >15%** ⇒ 探针 1 的固定成本（约 10 次 API 调用 + 4 次 V→S `GetValue`）落在 46 µs 的小格上
   ⇒ 下一步：探针移到"每核一次"或只在 `qbase == qs0` 的首块跑。

### 8.4 已知风险（发射前逐条记）

- **门禁对本包的改动是盲的**：`#define RADIUS_HAVE_VEC 1` 在 `[CORE-BEGIN]` 之前，hostsim 抽不到 ⇒ 整个网格段被预处理器删掉 ⇒
  S4/S6 只验了标量核心段。**本包的语义证据只能来自伪 UB 逐字节对拍（50 用例 × 3 列，反例 0）与 r1 的独立审计
  `build/research/rivals/AUDIT_v340.md`。**
- **fail-closed 的代价是"难看的读数、不是错的结果"**：探针不过 ⇒ 退回 `RadiusVecGateScan`，c4 会回到 60 ms 量级。
- `[存疑]` `Gather` 字节偏移 46080 B > 已证 24576 B；`[存疑]` `CompareScalar` 的 256 B 对齐是否同时要求 count 64 对齐
  （现按 64 对齐处理，与官方同题 kernel `numBatchPointsAlignedX` 同形态）。
- 尾块 `DataCopy(raw, gx[nbase*DD], nf8)` 最多越界读 7 个 float —— **继承 v332**（它 `n = 131071` 也这么读，8/8 过）。
'''
io.open(p, 'wb').write((t.rstrip('\n') + '\n' + add).encode('utf-8'))
b = io.open(p, 'rb').read()
print('NOTES', len(b), 'CRLF', b.count(b'\r\n'), 'ctrl', [c for c in b.decode('utf-8') if ord(c) < 0x20 and c not in '\n\t'])
