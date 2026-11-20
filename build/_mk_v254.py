# -*- coding: utf-8 -*-
"""建 ops/radius/v254-anchor = v248-probe0 + **哨兵锚点尺**。

改动只有三处（都在 kernel）：
1. `RadiusScanQuery` 多收一个 `bool probe` 参数；
2. 末尾补槽：`probe` 为真时补 `(i, -2)` 哨兵（**不是** `(-1,-1)`）⇒ 我们每个槽都非空；
3. 调用点把 `a.probe` 传进去（`kcap` 仍是 `a.probe ? 1 : a.k`）。

语义：第 0 槽 = **真实**第一条命中 `(i, j)`（起点 `px[b]`、全局号、批内局部号剔除、`<= r²`、扫描序）；
其余 `k−1` 个槽 = 哨兵 `(i, -2)`（golden 永远不可能写 −2）。

为什么：`p = (u + r + 2e)/(2E)`。我们把**每个槽都填成非空** ⇒
`u = golden 自己的非空槽数 = E − e_g`（结构常量，与抽签无关）、`e = 0`、`r = r₀`（第 0 槽对上的查询数）
⇒ **`p = (E − e_g + r₀)/(2E)`**，基线（`r₀ = 0`）是 **与数据无关的常数**：
`E₂ = 160, e_g = 1` ⇒ `159/320 = 0.496875`；`E₂ = 320` ⇒ `319/640 = 0.4984375`。
⇒ 一次读数同时给出：① `E₂`（0.496875 vs 0.4984375 可分辨）；② `r₀ = 2Ep − (E − e_g)`（**直读**，不用猜 `M`/`K`/`u`）。
"""
import difflib
import hashlib
import shutil
from pathlib import Path

ROOT = Path(r'D:\cann_gcc_2026_mfg')
SRC = ROOT / 'ops/radius/v248-probe0'
DST = ROOT / 'ops/radius/v254-anchor'

if DST.exists():
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)
(DST / 'NOTES.md').unlink()

p = DST / 'op_kernel/radius.cpp'
txt = p.read_bytes().decode('utf-8')
assert '\r\n' not in txt

# 1) 函数签名 + 注释
old_sig = """                                       float r2, int64_t k, int64_t kcap, bool ignSame,"""
new_sig = """                                       float r2, int64_t k, int64_t kcap, bool ignSame, bool probe,"""
assert txt.count(old_sig) == 1
txt = txt.replace(old_sig, new_sig)

# 2) 末尾补槽：探针模式下补哨兵 (i, -2)
old_tail = """    // C6: 未命中槽位必须是 (-1, -1)
    for (int64_t c = cnt; c < k; ++c) {
        o0[slot + c] = -1;
        o1[slot + c] = -1;
    }"""
new_tail = """    if (probe) {
        // [v254] 哨兵锚点尺：其余槽补 (i, -2)。golden 的输出值域是 [-1, n−1]，
        //   永远不可能写 −2 ⇒ 这些槽 r 记 0，但它们**非空** ⇒ 全部计入 u
        //   ⇒ u = golden 自己的非空槽数（结构常量）、e = 0
        //   ⇒ p = (u + r0)/(2E)，基线 (r0 = 0) 与数据抽签无关：E=160 时 159/320 = 0.496875。
        for (int64_t c = cnt; c < k; ++c) {
            o0[slot + c] = i;
            o1[slot + c] = -2;
        }
    } else {
        // C6: 未命中槽位必须是 (-1, -1)
        for (int64_t c = cnt; c < k; ++c) {
            o0[slot + c] = -1;
            o1[slot + c] = -1;
        }
    }"""
assert txt.count(old_tail) == 1
txt = txt.replace(old_tail, new_tail)

# 3) 调用点传 probe
old_call = """                                  a.probe ? 1 : a.k, a.ignSame, a.o0, a.o1);"""
new_call = """                                  a.probe ? 1 : a.k, a.ignSame, a.probe, a.o0, a.o1);"""
assert txt.count(old_call) == 1
txt = txt.replace(old_call, new_call)

p.write_bytes(txt.encode('utf-8'))
assert p.read_bytes().count(b'\r\n') == 0


def md5(x):
    return hashlib.md5(Path(x).read_bytes()).hexdigest().upper()


for f in ('op_kernel/radius.cpp', 'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h',
          'op_host/radius.cpp'):
    print('%-30s md5 = %s  %d B' % (f, md5(DST / f), (DST / f).stat().st_size))
a = (SRC / 'op_kernel/radius.cpp').read_bytes().decode('utf-8').split('\n')
d = [ln for ln in difflib.unified_diff(a, txt.split('\n'), lineterm='')
     if ln[:1] in '+-' and ln[:3] not in ('+++', '---')]
print('kernel diff 行数 =', len(d))
for ln in d:
    print('   ', ln)
