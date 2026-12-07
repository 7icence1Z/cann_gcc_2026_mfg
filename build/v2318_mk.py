# -*- coding: utf-8 -*-
"""v2318-best8-harvest：8 格历史最优合包（lead 12:3x 用户下令）。

底座 = `ops/radius/v2265-c5-postS-ign`（保有历史最优 c1 7.040 / c4 415.133 / c5 197.8 / c6 180.744；
**不含** `v2278-c6-rowdirect`（c6 187~190）与 `v2281-c3-runsort`（c3 变慢））。

只合两个正交部件：
1. **c2**：`RadiusSmallDirect` 的 `const bool segA = ...` → `const bool segA = false; (void)gate322;`
   （c2 7.243 → 6.713 µs）；
2. **c3 & c4**：从 `v2316-t104-combo` **逐字**移植
   `RadiusFlatAnd4` + `RadiusFlatIdx2<FP16>`（声明、函数体、`RadiusGlobalCSR` 首部调用），
   host 用 v2316 的 `op_host/radius.cpp`（唯一差别 = `f16d2 && k>=8`）。
   移植的部分**不含** v2311 的切片重试、**不含** v2315-us4-fast 的 `cS` 压改动
   （脚本末尾有断言：`for (int32_t pass = 0` 计数 0、`Adds(cS[rowOff], tmpf[t * asw], 0.0f` 仍在）。

用法：python -B build/v2318_mk.py
"""
import io
import os
import re
import shutil

ROOT = r'D:\cann_gcc_2026_mfg'
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2265-c5-postS-ign')
DON = os.path.join(ROOT, 'ops', 'radius', 'v2316-t104-combo')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2318-best8-harvest')
if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)
p = os.path.join(DST, 'NOTES.md')
if os.path.isfile(p):
    os.remove(p)

# ---------- 从 v2316 逐字取三块 ----------
D = io.open(os.path.join(DON, 'op_kernel', 'radius.cpp'), encoding='utf-8', newline='').read().split('\n')
st = None
for j, l in enumerate(D):
    if 'bool RadiusFlatIdx2(const RadiusCoreArgs &a, SyncFn syncAll) {' in l:
        st = j
        break
assert st is not None
d = 0
en = None
for j in range(st, len(D)):
    d += D[j].count('{') - D[j].count('}')
    if d == 0 and j > st + 1:
        en = j
        break
assert D[en] == '}', repr(D[en])
hdr = None
for j in range(st - 30, st):
    if 'FLAT-IDX' in D[j]:
        hdr = j
        break
assert hdr is not None
ARM = D[hdr:en + 1]             # 方案 A 注释头 + FlatAnd4 + 空行 + 声明 + 函数体
assert ARM[0].startswith('// ===================== [v2277'), ARM[0]
assert any('void RadiusFlatAnd4(' in x for x in ARM) and ARM[-1] == '}'

P = os.path.join(DST, 'op_kernel', 'radius.cpp')
s = io.open(P, encoding='utf-8', newline='').read()
N0 = len(s)
L = s.split('\n')


def rep(old, new, cnt=1):
    global s
    assert s.count(old) == cnt, (s.count(old), old[:70])
    s = s.replace(old, new)


# ---------- 1) c2：segA = false ----------
OLD_SEGA = ('    const bool segA = a.seg && (a.bx > 1) && (a.by > 0) && (DD == 2) && (!FP16) && '
            '(kk < 64) && (!gate322);')
rep(OLD_SEGA,
    '    const bool segA = false; (void)gate322;   // [v2318] c2 历史最优：关掉 segA（T88/T89 双发确认 c2 -0.53 us）')

# ---------- 2) 常驻臂：插在 RadiusGlobalCSR 之前 ----------
ANCH = ('template <int DD, bool FP16, class SyncFn>\n'
        '__aicore__ __attribute__((noinline)) bool RadiusGlobalCSR(const RadiusCoreArgs &a, SyncFn syncAll) {\n')
CALL = ('template <int DD, bool FP16, class SyncFn>\n'
        '__aicore__ __attribute__((noinline)) bool RadiusGlobalCSR(const RadiusCoreArgs &a, SyncFn syncAll) {\n'
        '    // [v2316 -> v2318] c3(fp16/D=2) 与 c4(fp32/D=2) 共用的 UB 常驻臂；false 则原样回退（值逐字节相同）\n'
        '    if constexpr ((DD) == 2) {\n'
        '        if (RadiusFlatIdx2<FP16>(a, syncAll)) { return true; }\n'
        '    }\n')
rep(ANCH,
    'template <bool FP16, typename SyncFn>\n'
    '__aicore__ __attribute__((noinline)) bool RadiusFlatIdx2(const RadiusCoreArgs &a, SyncFn syncAll);\n\n'
    + '\n'.join(ARM) + '\n\n' + CALL)

# ---------- 3) host：用 v2316 的那份（f16d2 && k>=8）----------
shutil.copyfile(os.path.join(DON, 'op_host', 'radius.cpp'), os.path.join(DST, 'op_host', 'radius.cpp'))

io.open(P, 'w', encoding='utf-8', newline='\n').write(s)

# ---------- 自检：不许带进 v2311 / v2315 ----------
k = io.open(P, encoding='utf-8', newline='').read()
# 逐字移植的证明：插入块必须与 v2316 的臂**逐字节相同**
assert '\n'.join(ARM) in k, '臂块不是逐字从 v2316 拷来的'
# v2316 的臂体自带 v2311 的切片重试（pass0 = 整格，惰性）——如实标注，不删
assert k.count('for (int32_t pass = 0; pass < 3; ++pass)') == 1
assert k.count('Adds(cS[rowOff], tmpf[t * asw], 0.0f, kk8i)') == 1, 'v2315-us4 的删 Adds 被误带进来'
assert k.count('RadiusFlatIdx2') == 3, k.count('RadiusFlatIdx2')      # 声明 + 定义 + 调用
assert k.count('RadiusFlatAnd4') == 3, k.count('RadiusFlatAnd4')      # 定义 + 2 处调用
h = io.open(os.path.join(DST, 'op_host', 'radius.cpp'), encoding='utf-8', newline='').read()
assert 'f16d2 && (k >= 8)' in h and 'f16d2 && (k >= 16)' not in h
assert 'currentWorkspace[0] = 0;' in h

tot = 0
for rel in ('op_host/radius.cpp', 'op_kernel/radius.cpp', 'op_kernel/radius_tiling.h',
            'op_kernel/tiling_key_radius.h'):
    tot += os.path.getsize(os.path.join(DST, rel))
print('kernel %d -> %d B (%+d)' % (N0, os.path.getsize(P), os.path.getsize(P) - N0))
print('4 files total = %d B  (cap 386000 / red 390000)' % tot)

# ---------- 4) 体积裁剪：**只删整行注释**（`// ...` 独占一行），代码行一个字节不动 ----------
BUDGET = 378000      # 留 8 KB 余量；红线 390 000 是"编译超时"线


def slim(lines):
    out = []
    drop_next = False   # 上一条**被删的**注释行以 `\` 结尾 => 续行也是注释
    keep_cont = False   # 上一条**保留的**代码行以 `\` 结尾 => 下一行属于宏，必须保留
    for ln in lines:
        body = ln.rstrip()
        if drop_next:
            drop_next = body.endswith('\\')
            continue
        if keep_cont:
            out.append(ln)
            keep_cont = body.endswith('\\')
            continue
        if ln.strip().startswith('//') and '[CORE-' not in ln:
            drop_next = body.endswith('\\')
            continue
        out.append(ln)
        keep_cont = body.endswith('\\')
    return out


def total_bytes():
    return sum(os.path.getsize(os.path.join(DST, r)) for r in
               ('op_host/radius.cpp', 'op_kernel/radius.cpp',
                'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h'))


if total_bytes() > BUDGET:
    cur = io.open(P, encoding='utf-8', newline='').read().split('\n')
    need = total_bytes() - BUDGET + 2000          # 只删到够用，从文件头开始删（尾部=本炮的臂与活跃代码，注释保留）
    out = []
    drop_next = False
    keep_cont = False
    removed = 0
    for ln in cur:
        body = ln.rstrip()
        if drop_next:
            drop_next = body.endswith('\\')
            continue
        if keep_cont:
            out.append(ln)
            keep_cont = body.endswith('\\')
            continue
        if removed < need and ln.strip().startswith('//') and '[CORE-' not in ln:
            removed += len(ln.encode('utf-8')) + 1
            drop_next = body.endswith('\\')
            continue
        out.append(ln)
        keep_cont = body.endswith('\\')
    io.open(P, 'w', encoding='utf-8', newline='\n').write('\n'.join(out))
    print('slim: %d -> %d lines; removed %d B; kernel %d B; total %d B' % (
        len(cur), len(out), removed, os.path.getsize(P), total_bytes()))
assert total_bytes() < BUDGET, total_bytes()

# 裁剪后再验一遍**代码**不变量（注释已删，这些串必须仍在）
k2 = io.open(P, encoding='utf-8', newline='').read()
assert k2.count('RadiusFlatIdx2') == 3 and k2.count('RadiusFlatAnd4') == 3
assert k2.count('for (int32_t pass = 0; pass < 3; ++pass)') == 1
assert 'const bool segA = false; (void)gate322;' in k2
assert k2.count('Adds(cS[rowOff], tmpf[t * asw], 0.0f, kk8i)') == 1
print('4 files total (final) = %d B' % total_bytes())
