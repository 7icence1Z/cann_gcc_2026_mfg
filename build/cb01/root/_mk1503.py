# -*- coding: utf-8 -*-
"""Build ops/radius/v1503-planeload = v940-c2vec with the cells arm's de-interleave moved into DMA.

RadiusCellLoad currently does:
    DataCopy(u.raw, gm[start*DD], bulk*DD);            // contiguous AoS slab
    for d<DD: Gather(u.plane(d), u.raw, u.stride, 4u*d, bulk);
We replace that with DD strided DataCopyPad(blockLen=4|2, srcStride=(DD-1)*4|2, dstStride=0),
i.e. the DMA does the AoS->SoA split itself.  This is the same call shape as v1400-qyplane,
which already sits inside v1520-us4qg (gated 29/29 + cov 96/96) -- so the API form is not new.
"""
import io
import os
import shutil
import hashlib

SRC = 'ops/radius/v940-c2vec'
DST = 'ops/radius/v1503-planeload'

assert os.path.isdir(SRC)
if os.path.isdir(DST):
    raise SystemExit('DST exists, refusing')

shutil.copytree(SRC, DST)
K = os.path.join(DST, 'op_kernel', 'radius.cpp')
raw = open(K, 'rb').read()
assert raw.count(b'\r\n') == 0
txt = raw.decode('utf-8')
n0 = len(raw)

# ---------------- 1) the switch, right above RadiusCellUB ----------------
A1 = 'struct RadiusCellUB {'
assert txt.count(A1) == 1, txt.count(A1)
SW = '''// ===== [v1503] 本包唯一变量：cells 臂的解交错搬进 DMA =====
// 0 = 基线：整块交织 DataCopy + DD 次 Gather 拆平面（= v332 第 140/144 炮已上机证过的搬运方式）
// 1 = DD 条 strided DataCopyPad(blockLen = 4|2 B, srcStride = (DD-1)*4|2, dstStride = 0) 直接落成平面
//   调用形态不是新的：v1400-qyplane 用同一形态搬查询坐标（已并入 v1520-us4qg，29/29 + cov 96/96）。
//   ⚠️ 未知量：AGENTS §0.5-5 把「DataCopyPad 基址非 32 B 对齐」列为已闭线，而这里基址是 start*DD + d
//      个元素 = 4 B / 2 B 粒度。**这一条必须在平台回答；本包就是它的最小、带 fail-safe 的判据**
//      （见 RadiusCellLoad 末尾：任何语义异常都会让计数对不上，_suite_cells 8/8 与 golden 逐字节会当场翻）。
#ifndef RADIUS_PLANE_DEINT
#define RADIUS_PLANE_DEINT 1
#endif

struct RadiusCellUB {'''
txt = txt.replace(A1, SW)

# ---------------- 2) the loader ----------------
OLD = '''    if (bulk) {
        if (FP16) {
            GlobalTensor<half> gm;
            gm.SetGlobalBuffer(reinterpret_cast<__gm__ half *>(base));
            DataCopy(u.halves, gm[start*DD], bulk*DD);
            SetFlag<HardEvent::MTE2_V>(0); WaitFlag<HardEvent::MTE2_V>(0);
            Cast(u.raw, u.halves, RoundMode::CAST_NONE, bulk*DD);
            PipeBarrier<PIPE_V>();
        } else {
            GlobalTensor<float> gm;
            gm.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(base));
            DataCopy(u.raw, gm[start*DD], bulk*DD);
            SetFlag<HardEvent::MTE2_V>(0); WaitFlag<HardEvent::MTE2_V>(0);
        }
        for (int d=0; d<DD; ++d) { Gather(u.plane(d), u.raw, u.stride, 4u*d, (uint32_t)bulk); }
        PipeBarrier<PIPE_ALL>();
    }'''
assert txt.count(OLD) == 1, 'loader anchor %d' % txt.count(OLD)

NEW = '''    if (bulk) {
#if RADIUS_PLANE_DEINT
        // ---- [v1503] AoS -> SoA 由 DMA 完成；u.raw / u.stride 在本路不再被读 ----
        DataCopyExtParams cp;
        cp.blockCount = (uint16_t)bulk;
        cp.blockLen   = (FP16 ? 2u : 4u);
        cp.srcStride  = (uint32_t)((DD - 1) * (FP16 ? 2 : 4));
        cp.dstStride  = 0u;
        cp.rsv        = 0u;
        if (FP16) {
            // half 先落 u.halves 的三个 slab 窗口（各 slab*2 B，共 3*slab*2 <= 12 288 B <= 该槽容量），再逐平面 Cast。
            GlobalTensor<half> gm;
            gm.SetGlobalBuffer(reinterpret_cast<__gm__ half *>(base));
            DataCopyPadExtParams<half> pp;
            pp.isPad = false;
            for (int d=0; d<DD; ++d) {
                LocalTensor<half> hd(TPosition::VECCALC, (uint32_t)(128*1024 + d * u.slab * 2), (uint32_t)u.slab);
                DataCopyPad(hd, gm[(uint32_t)(start*DD) + (uint32_t)d], cp, pp);
            }
            SetFlag<HardEvent::MTE2_V>(0); WaitFlag<HardEvent::MTE2_V>(0);
            for (int d=0; d<DD; ++d) {
                LocalTensor<half> hd(TPosition::VECCALC, (uint32_t)(128*1024 + d * u.slab * 2), (uint32_t)u.slab);
                Cast(u.plane(d), hd, RoundMode::CAST_NONE, bulk);
            }
        } else {
            GlobalTensor<float> gm;
            gm.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(base));
            DataCopyPadExtParams<float> pp;
            pp.isPad = false;
            for (int d=0; d<DD; ++d) {
                DataCopyPad(u.plane(d), gm[(uint32_t)(start*DD) + (uint32_t)d], cp, pp);
            }
            SetFlag<HardEvent::MTE2_V>(0); WaitFlag<HardEvent::MTE2_V>(0);
        }
        PipeBarrier<PIPE_ALL>();
#else
        if (FP16) {
            GlobalTensor<half> gm;
            gm.SetGlobalBuffer(reinterpret_cast<__gm__ half *>(base));
            DataCopy(u.halves, gm[start*DD], bulk*DD);
            SetFlag<HardEvent::MTE2_V>(0); WaitFlag<HardEvent::MTE2_V>(0);
            Cast(u.raw, u.halves, RoundMode::CAST_NONE, bulk*DD);
            PipeBarrier<PIPE_V>();
        } else {
            GlobalTensor<float> gm;
            gm.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(base));
            DataCopy(u.raw, gm[start*DD], bulk*DD);
            SetFlag<HardEvent::MTE2_V>(0); WaitFlag<HardEvent::MTE2_V>(0);
        }
        for (int d=0; d<DD; ++d) { Gather(u.plane(d), u.raw, u.stride, 4u*d, (uint32_t)bulk); }
#endif
    }'''
txt = txt.replace(OLD, NEW)

out = txt.encode('utf-8')
assert out.count(b'\r\n') == 0
open(K, 'wb').write(out)
n1 = len(out)

NOTES = '''# v1503-planeload —— cells 臂的解交错搬进 DMA（唯一变量）

## 血统
基线 `ops/radius/v940-c2vec`（kernel 134 063 B，md5 `3FDCDA816CE866E4E122719D2524F237`）。
本包 = 整目录复制 + `op_kernel/radius.cpp` 两处改动，**其余四个文件逐字节不变**。

## 唯一变量（具体到函数与行）
`RadiusCellLoad<DD,FP16>` 内 `if (bulk) { ... }` 的搬运段，外加一个 `RADIUS_PLANE_DEINT` 编译开关（默认 1）。

**改前**
```cpp
DataCopy(u.raw, gm[start*DD], bulk*DD);                       // 整块交织 AoS
for (int d=0; d<DD; ++d) Gather(u.plane(d), u.raw, u.stride, 4u*d, bulk);   // 1.19 cycle/元素
```
**改后**
```cpp
cp.blockCount = bulk; cp.blockLen = FP16?2u:4u;
cp.srcStride  = (DD-1)*(FP16?2:4); cp.dstStride = 0u;
for (int d=0; d<DD; ++d) DataCopyPad(u.plane(d), gm[start*DD + d], cp, pp);   // FP16 先落 u.halves 窗口再 Cast
```
FP32 直接落 `u.plane(d)`；FP16 落 `u.halves` 的三个 `slab*2 B` 窗口后逐平面 `Cast`，与基线 `Cast(u.raw,u.halves,CAST_NONE,bulk*DD)` 同语义同舍入。

## 为什么不是已封方向
- `AGENTS §0.5-5` 的「`DataCopyPad` 长度够但**基址**非 32 B 对齐」是已闭线，而本包基址是 `start*DD + d` 个元素 ⇒ **粒度 4 B（fp32）/ 2 B（fp16）**。这是本包唯一真正的未知量，只能由平台回答。
- 但**调用形态本身不是新的**：`v1400-qyplane`（已并入 `v1520-us4qg`，29/29 + `cov.py` 96/96）用的就是同一段形态，而那条路标的是"`blockLen=4`、基址 `+1/+2` 个元素"。
- 本包与它的区别只有一个：**作用在点数（`n` 可达 61 440）而不是查询数（`nq ≤ 512`）** ⇒ **`blockCount` 从 ≤512 升到 2048**。若平台在 `blockCount` 大时行为不同，本包是唯一能测出来的东西。

## 预期增益 `[UNVERIFIED]`（记账口径：两端各算一遍分再相减）
被删掉的量 = `DD × bulk × 1.19 cycle` 每次装载；`bulk = 2048`（`NB` 默认），`1.19` 取自 `FACTS §17.1/§49.1`（三路独立）。
- **c4**：`46 次装载/核`（`Group 20 + Rows 26`），`DD=2` ⇒ `46×2×2048×1.19 = 224 000 cycle/核`
  = 机身 `1 054 872 cycle/核` 的 **21.2%**。全兑现 ⇒ `584.988 → ~477 µs`，`17.40 → 19.06` 分 ⇒ **+0.21 均分**。
- **c5**：`33 次装载/核`（`Group 30 + Rows 3`），`DD=3` ⇒ `33×3×2048×1.19 = 241 300 cycle/核`
  = 机身 `482 688 cycle/核` 的 **50.0%**。全兑现 ⇒ `266.638 → ~137 µs`，`22.76 → 36.41` 分 ⇒ **+1.71 均分**。
⇒ 合计上界 **+1.92 均分**（`tbest` 用 `FACTS §56` 的 `85.356 / 67.390`）。
**⚠️ 这是零扣项上界**：它假设 strided `DataCopyPad` 的成本 ≈ 0。真实的盈亏平衡价由 `redund` 的 `PLANE_BREAKEVEN.md` 给（`cycle/块` 口径）。
**判据**：`c4 ≤ 520 µs ∧ c5 ≤ 230 µs` ⇒ 兑现；`c4 > 580 ∨ c5 > 265` ⇒ 判负。

## 覆盖（本包作用在哪几格）
`RadiusCellLoad` 只被 `RadiusCellRows` 与 `RadiusCellGroup` 调用，二者只被 `RadiusQueryCells` 调用。
`RadiusQueryCells` 只有 **c4 / c5** 进（`bx==1 ∧ by==1 ∧ armWorth`，L1815-1818）⇒ **本包对 c1/c2/c3/c6/c7/c8 是零改动、零风险**；
c4 走 `nc=80,bn=40 ⇒ nq=2`，c5 走 `nc=40=bn ⇒ nq=1`。**必须报插桩计数证明新分支真跑了**，不许只报"六门全绿"。

## 门禁
见 `GATES.log`（`_suite_cells` 8/8、`_suite_vec` 29/29、`_suite_seg` 13/13、`_golden_cmp` 逐字节、`_prefire_check`）。

## 未发
未提交平台。零探针、零真机。
'''
open(os.path.join(DST, 'NOTES.md'), 'w', encoding='utf-8', newline='\n').write(NOTES)

print('built', DST)
print('kernel %d -> %d B (%+d)  CRLF=%d' % (n0, n1, n1 - n0, open(K, 'rb').read().count(b'\r\n')))
print('md5', hashlib.md5(open(K, 'rb').read()).hexdigest().upper())
