# -*- coding: utf-8 -*-
"""一次性：给 c4sel_mkpgate.py 的 META 加 vs_nohist 字段，并修正 pC 的 note。"""
import io

P = 'build/c4sel_mkpgate.py'
s = io.open(P, encoding='utf-8', newline='').read()

pairs = [
    ("               note='c4 上 601 点/核 × 每点 2 读 ⇒ 本机 40 核合计 ≈ 24 000 次 UB 标量读'),",
     "               note='c4 上 601 点/核 × 每点 2 读 ⇒ 本机 40 核合计 ≈ 24 000 次 UB 标量读',\n"
     "               vs_nohist='本发保留非零计数（写常量 1.0）⇒ 本机 `poolg` 1047→1045，**没有**塌成空格臂，'\n"
     "                         '量的是「那条 UB 依赖链」本身，不是「删了之后整条下游一起消失」的上界。'),"),
    ("               note='c4 上 190 查询/核 ⇒ ≈ 190 次 UB 读改写/核'),",
     "               note='c4 上 190 查询/核 ⇒ ≈ 190 次 UB 读改写/核',\n"
     "               vs_nohist='同上，本机 `poolg` 1047→1038，**没有**塌陷 ⇒ 量的是依赖链本身；'\n"
     "                         '且这是四段里隔离性最好的（点侧一字未动）。'),"),
    ("               note='C=1024 ⇒ 40 核合计 80 条向量 op + 40 次 DMA；Δ 需 ×2 折算整段（两侧对称）'),",
     "               note='C=1024 ⇒ 40 核合计 80 条向量 op + 40 次 DMA；**但本机 `poolg` 1047→13（池塌）⇒ Δ 只能当上界**',\n"
     "               vs_nohist='**不一样，而且更糟**：本发切掉查询侧合并后前缀和没了 ⇒ 本机 `poolg` 从 1047 崩到 13，'\n"
     "                         '于是它和 nohist 一样落进「整条下游一起变轻」的口径 ⇒ **Δ 是上界，不许记在合并头上**（§8）。'),"),
    ("               note='全 40 核合计 128 点/核 × 6 次比较 = 768 条标量比较 + 1 次 1280 B 广播'),",
     "               note='全 40 核合计 128 点/核 × 6 次比较 = 768 条标量比较 + 1 次 1280 B 广播',\n"
     "               vs_nohist='本发不动直方图（本机 `poolg` 1047→1022，**没有**塌陷），切的是序言最前面的'\n"
     "                         '采样归约；与 nohist 唯一的交集是都落在 `RadiusGlobalCSR` 里。'),"),
]
for a, b in pairs:
    assert s.count(a) == 1, a[:60]
    s = s.replace(a, b)
io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('ok')
