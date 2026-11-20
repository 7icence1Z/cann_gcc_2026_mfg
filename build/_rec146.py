# -*- coding: utf-8 -*-
"""第 146 炮记账：Compile Error。shotlog + FIRE §4.117 + v340 NOTES §13。"""
import io, sys, os
sys.stdout.reconfigure(encoding='utf-8')
R = r'D:\cann_gcc_2026_mfg'

SID = '6aff5b1485ad43bbe02ac189'
TIME = '2026-11-20 04:24:52'
VAR = 'v340-gridgm'

# ---------- 1) shotlog ----------
p = R + r'\build\shotlog.tsv'
t = io.open(p, 'rb').read().decode('utf-8')
assert '\r' not in t
print('OLD LAST:', t.rstrip('\n').split('\n')[-1][:120])
newrow = '\t'.join([TIME, VAR, SID, 'Compile Error prec=0', 'Skipped prec=0',
                    'Compile Error', '3-7=SSSSS 8=S'])
t2 = t.rstrip('\n') + '\n' + newrow + '\n'
io.open(p, 'wb').write(t2.encode('utf-8'))
print('shotlog rows', len(t2.strip().split('\n')) - 1)

# ---------- 2) FIRE_1119.md ----------
p = R + r'\build\overnight\FIRE_1119.md'
t = io.open(p, 'rb').read().decode('utf-8')
assert '\r' not in t
assert '§4.117' not in t
sec = '''
---

## §4.117 第 146 炮，`v340-gridgm`（2026-11-20 04:24:52，sid `6aff5b1485ad43bbe02ac189`）—— **`Compile Error`，零读数；病灶是 `CreateVecIndex` 的 dtype，不是逻辑**

**结果**：`status=Compile Error`，8 格全 `Skipped`，`precision` 全 0，**没有任何耗时数据点**。
⇒ 整表未受影响（第 144 炮仍是最佳有效读数），只烧掉 **1 次额度 + 1 个 30 min 窗口**。

### 真机报错原文（从 `/api/submissions/{sid}` 的 `result[0].msg` 抠出，两处同一个病根）

```
kernel_operator_vec_createvecindex_impl.h:37:44: error: cast between floating and unsigned
  integer variable is not allowed in aicore function
        dst.SetValue(i, static_cast<float>(firstValue) + static_cast<float>(i));
  note: 'AscendC::CreateVecIndexOneBlk<unsigned int>' requested here
  note: radius.cpp:1048: CreateVecIndex(ix, (uint32_t)0u, 64u);

kernel_operator_vec_binary_scalar_impl.h:32:5: error: static assertion failed
  'SupportType<unsigned int, half, float, short, int>()'
  note: 'AscendC::Adds<unsigned int, true>' requested here（由 CreateVecIndexOneBlk 内部调用）
```

### 根因（一条以后必须记住的语言事实）

`CreateVecIndex` 的签名是 `template<typename T> CreateVecIndex(const LocalTensor<T>& dst, const T& firstValue, int32_t count)`
—— **`T` 是从 `firstValue` 那把推的，不是从 `dst` 推的**。
我们传了 `LocalTensor<uint32_t> ix` + `(uint32_t)0u` ⇒ `T = unsigned int` ⇒ ① AICore 禁止 `unsigned → float` 的 cast；
② `CreateVecIndex` 内部用 `Adds` 铺块，而 `Adds` 的 `static_assert` 只支持 `half/float/int16_t/int32_t`。
⇒ **两处错误一次解释完，与 `CompareScalar`/`GatherMask`/`Gather` 全都无关。**

### 为什么本地门禁放过了（这次是纪律级教训，不是运气）

`#define RADIUS_HAVE_VEC 1` 在 `[CORE-BEGIN]` 之前 ⇒ **hostsim 里整段向量代码被预处理掉，从来没有被编译过**。
g5 的伪 UB 桩有自己的 `GatherMask`/`CreateVecIndex` 签名，桩对上"错签名"也能编过。
⇒ **`S1–S6` 全体通过 + 伪桩 0 反例，都不能证明"真机能编过"。** 这条以前只被用来提醒"语义没验"，
现在钉死到**编译**层面：**门禁对向量臂的编译同样失明。**

### 本仓早就写着的正确形态（三条，全部真机背书）

1. `ops/radius/v332-gridtile-fp32/op_kernel/radius.cpp:562` 的注释：
   「`[v327]` 用**标量 `SetValue`** 造表（`v133` 的真机形态）。`CreateVecIndex`+`Muls` 版本在 …」
   ⇒ **这个平台早就拒过一次 `CreateVecIndex`+`Muls` 造表**，v332 因此退回标量。我们没把它当回事。
2. `ops/radius/v344-seggm-grid/op_kernel/radius.cpp`（第 145 炮，**8/8 `Pass`，真机编过**）：
   ```
   L1360: CompareScalar(mk, d2, a.r2, CMPMODE::LE, al);
   L1370: CreateVecIndex(ix, (int32_t)s, al);            // firstValue = int32_t
   L1373: GatherMask(ix, ix, mk.ReinterpretCast<uint32_t>(), true, (uint32_t)len, {1,1,0,0}, selv);
   ```
   ⇒ 顺带**结案两条 `[不确定]`**：`CMPMODE::LE` 真实存在；`GatherMask` 的 src/dst 必须是 `int32_t`。
3. 官方 265 行 kernel（判题机真编译）：`LocalTensor<int32_t> indexXTensor;` + `int32_t ptrXLeft;` + `CreateVecIndex(indexXTensor, ptrXLeft, ...)`。
   ⇒ 与 ② 完全互证。

### 新增纪律（写进交接）

- **凡新引入一个 AscendC API 调用，签名必须逐字抄自「本仓里已经在真机上编过的那一版」或「官方同题 kernel」，不许抄自桩/不许凭记忆。**
- **`CreateVecIndex` 的索引张量必须是 `int32_t`（或 `float`），`uint32_t` 会直接编译失败；`GatherMask` 的 src/dst 也必须是 `int32_t`。**
- 而 `Gather` 的偏移张量在 v332 里是 **`uint32_t`** 且真机证过 ⇒ **这两者不能共用一张索引表**，v340 的修法因此要多一张 `NB×4 B` 的 int32 表（UB 峰值 80.2–82.1%，仍低于 `188 KiB` 闸门）。

### 这一发的账

| 项目 | 值 |
|---|---|
| 烧掉额度 | 1 发（11-20 已用 10 发：137–146，剩约 **40**） |
| 烧掉窗口 | 1 个（04:24:52 起 30 min） |
| 拿到什么 | ① 一条会反复咬人的语言事实（`T` 从 `firstValue` 推）；② 两条 `[不确定]` 结案（`CMPMODE::LE`、`GatherMask` 要 int32）；③ 门禁盲区从"语义"扩展到"编译" |
| 没拿到什么 | **稠密向量扫族的任何性能证据** —— 整个 `v340` 设计仍然完全未测 |
| 下一发 | **04:54:52**，`v340` 的修复版（g5 改 dtype + 加 int32 表 + 删死代码），门禁与伪桩对拍都要重跑 |
'''
io.open(p, 'wb').write((t.rstrip('\n') + '\n' + sec).encode('utf-8'))
print('FIRE appended', os.path.getsize(p))

# ---------- 3) v340 NOTES ----------
p = R + r'\ops\radius\v340-gridgm\NOTES.md'
t = io.open(p, 'rb').read().decode('utf-8')
assert '\r' not in t
assert SID not in t
add = '''
## §13 第 146 炮：`Compile Error`（本包唯一一炮，**无读数**）

- **sid `6aff5b1485ad43bbe02ac189`**，2026-11-20 **04:24:52**，`status=Compile Error`，8 格全 `Skipped`。
- **不是逻辑问题**：病灶是两处 `CreateVecIndex(ix, (uint32_t)0u, ...)` 把模板参数 `T` 推成了 `unsigned int`。
  - `kernel_operator_vec_createvecindex_impl.h:37`：AICore 禁止 `unsigned → float` 的 cast；
  - `kernel_operator_vec_binary_scalar_impl.h:32`：`Adds` 的 `static_assert` 只支持 `half/float/int16_t/int32_t`。
- **正确形态**（本仓真机已证，别再猜）：
  - `CreateVecIndex(dst_int32, (int32_t)0, cnt)` —— 见 `v344-seggm-grid/op_kernel/radius.cpp:1370`（第 145 炮 8/8 `Pass`）；
  - `GatherMask(int32_src_dst, int32_src_dst, mask.ReinterpretCast<uint32_t>(), true, (uint32_t)n, {1,1,0,0}, uint64_cnt)`
    —— 见同文件 `L1373`，与官方 265 行 kernel `L157` 一致；
  - `CMPMODE::LE` 真实存在（同文件 `L1360` 真机编过）⇒ 这条 `[不确定]` 结案。
- **`Gather` 的偏移表仍用 `uint32_t`**（v332 第 140/144 炮真机证过）⇒ 与 `GatherMask` 的 int32 表**不能共用**，
  修复版另加一张 `NB×4 B` 的 int32 恒等表，UB 峰值算过 DD=2 **164608 B（80.4%）**、DD=3 **164352 B（80.2%）**，
  仍低于 `188 KiB` 闸门。
- **门禁盲区记录**：`#define RADIUS_HAVE_VEC 1` 在 `[CORE-BEGIN]` 之前 ⇒ hostsim 从不编译这段向量代码，
  所以 `S1–S6` 全绿 + 伪 UB 桩 0 反例，**也不能证明真机能编过**。这一条此后对所有向量改动作数。
'''
io.open(p, 'wb').write((t.rstrip('\n') + '\n' + add).encode('utf-8'))
print('v340 NOTES', os.path.getsize(p), 'CRLF', io.open(p, 'rb').read().count(b'\r\n'))
