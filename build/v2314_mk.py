# -*- coding: utf-8 -*-
"""v2314-c3-flat2d：把已验证的 2D `8x5` UB 常驻臂 `RadiusFlatIdx2`（原本只给 fp32 c4）**打开到 fp16 / D=2**，
吃掉 c3（`D=2, fp16, !seg, n>=4096, m∈[512,1023], k∈{8,16,24,32}, ignSame=0`，判题 66.040 µs vs tbest 31.128）。

## 为什么 c3 现在慢
c3 的 m 只有 512~1023 ⇒ 每核 13~26 条查询，可它走的是**逐查询全扫 n**（`RadiusGridScan<,true>` →
`RadiusVecGateScanHalf`）：每条查询都要把 n 个点分块载入、算 8 条向量算术、`CompareScalar`、`GatherMask`。
40 核 × 25 查询 × (n/2048) 块 ≈ 几百次全量扫描。

## 本包做什么（零新内核，全部复用）
1. `RadiusFlatIdx2` 变成 `template <bool FP16, typename SyncFn>`：三处 `RadiusCsrLoadPts<2, false>` → `<2, FP16>`。
   `RadiusCsrLoadPts<DD,FP16>` 对 fp16 也是先 `DataCopy(hlf)` 再 `Cast` 成 **fp32** 落进 `u.raw`（L3839-3854）
   ⇒ `RadiusFlatIdx2` 里所有 `Gather`/算术/比较的**逐字节逻辑无需改动**（坡道 `t*8`/`t*8+4` 作用于 `u.raw` 的 fp32 对）。
2. `RadiusGlobalCSR<DD,FP16>` 里的准入 `if constexpr ((DD)==2 && !(FP16))` → `if constexpr ((DD)==2)`，
   调用改 `RadiusFlatIdx2<FP16>`。fp16 / D=2 的 `RadiusGlobalCSR<2,true>` **本来就被 Process L6170 调用**
   （`(kk&7)==0` 时），之前只是被这行 `if constexpr` 挡掉。
3. host `csr_shaped` 的 fp16 子句 `f16d2 && k>=16` → `f16d2 && k>=8`：
   c3 的 `k` 可能是 8，原门连 `USE_CSR` 都不给（`k>=32` 那条对 fp16 d2 k=8 也不成立）。
   `bx<=1 ∧ by<=1 ∧ aiv==40` 不变 ⇒ 唯一新增形状 = fp16/D=2/单批（即 c3 档），c2(bx>1)/c8(by>1) 不受影响。

## 不变量
- 臂内门一条不放：`n∈[4096,65536]`、`m∈[512,65536]`、`k<=64 ∧ k%8==0`、`!seg ∧ bx==by==1`、40 核；
  任一不满足 ⇒ `return false` ⇒ 原路（fp32 仍是 CSR/fp16 仍是逐查询链）⇒ **值逐字节不变**。
- 不新增 UB、不新增 GM、不新增 `SyncAll`；kernel 只多一个 bool 模板参数（+~0 B，模板已存在两份实例）。

用法：python -B build/v2314_mk.py
"""
import io
import os
import shutil

ROOT = r'D:\cann_gcc_2026_mfg'
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2307-c4c6-combo')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2314-c3-flat2d')
if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)
for junk in ('NOTES.md',):
    p = os.path.join(DST, junk)
    if os.path.isfile(p):
        os.remove(p)

P = os.path.join(DST, 'op_kernel', 'radius.cpp')
s = io.open(P, encoding='utf-8', newline='').read()
N0 = len(s)


def rep(old, new, cnt=1):
    global s
    assert s.count(old) == cnt, (s.count(old), old[:80])
    s = s.replace(old, new)


# 1) 前置声明
rep('template <typename SyncFn>\n'
    '__aicore__ __attribute__((noinline)) bool RadiusFlatIdx2(const RadiusCoreArgs &a, SyncFn syncAll);\n',
    'template <bool FP16, typename SyncFn>\n'
    '__aicore__ __attribute__((noinline)) bool RadiusFlatIdx2(const RadiusCoreArgs &a, SyncFn syncAll);\n')

# 2) 准入：fp16 也走这条臂
rep('    if constexpr ((DD) == 2 && !(FP16)) {\n'
    '        if (RadiusFlatIdx2(a, syncAll)) { return true; }\n'
    '    }\n',
    '    if constexpr ((DD) == 2) {   // [v2314] fp16/D=2（c3 档）也进这条臂；臂内门照旧，进不去就 return false\n'
    '        if (RadiusFlatIdx2<FP16>(a, syncAll)) { return true; }\n'
    '    }\n')

# 3) 定义
rep('template <typename SyncFn>\n'
    '__aicore__ __attribute__((noinline)) bool RadiusFlatIdx2(const RadiusCoreArgs &a, SyncFn syncAll) {\n',
    'template <bool FP16, typename SyncFn>\n'
    '__aicore__ __attribute__((noinline)) bool RadiusFlatIdx2(const RadiusCoreArgs &a, SyncFn syncAll) {\n')

# 4) 三处点载入（bbox 采样 16 点 / res 建表 / 查询收集）
rep('RadiusCsrLoadPts<2, false>(u.raw, u.halves, a.x, st, 16);',
    'RadiusCsrLoadPts<2, FP16>(u.raw, u.halves, a.x, st, 16);')
rep('RadiusCsrLoadPts<2, false>(u.raw, u.halves, a.x, st, cnt);',
    'RadiusCsrLoadPts<2, FP16>(u.raw, u.halves, a.x, st, cnt);')
rep('RadiusCsrLoadPts<2, false>(u.raw, u.halves, a.y, stq, cnt);',
    'RadiusCsrLoadPts<2, FP16>(u.raw, u.halves, a.y, stq, cnt);')

io.open(P, 'w', encoding='utf-8', newline='\n').write(s)

# 5) host：fp16/D=2 的 k 下界 16 -> 8（否则 c3 若 k==8 连 USE_CSR 都拿不到）
H = os.path.join(DST, 'op_host', 'radius.cpp')
h = io.open(H, encoding='utf-8', newline='').read()
h0 = len(h)
oldh = '((((f16d2 && (k >= 16)) || (k >= 32)) &&'
newh = '((((f16d2 && (k >= 8)) || (k >= 32)) &&   // [v2314] fp16/D=2 的 k 下界 16 -> 8（c3 可能是 k=8）'
assert h.count(oldh) == 1, h.count(oldh)
h = h.replace(oldh, newh)
io.open(H, 'w', encoding='utf-8', newline='\n').write(h)

tot = 0
for rel in ('op_host/radius.cpp', 'op_kernel/radius.cpp', 'op_kernel/radius_tiling.h',
            'op_kernel/tiling_key_radius.h'):
    tot += os.path.getsize(os.path.join(DST, rel))
print('kernel %d -> %d B (+%d); host %d -> %d B (+%d)' % (
    N0, os.path.getsize(P), os.path.getsize(P) - N0, h0, len(h), len(h) - h0))
print('4 files total = %d B (limit 385000)' % tot)
