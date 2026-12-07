# -*- coding: utf-8 -*-
import io

p = r'ops/radius/v2603-c6lean/op_kernel/radius.cpp'
s = io.open(p, encoding='utf-8', newline='').read()

old = "    const bool segGate = ((qs1 - qs0) * a.k > (int64_t)4096);"

new = """    // ===== [v2603 · 本包唯一机制变量] 压实方式按**行容量**选，不再只按块密度选 =====
    // 旧式：块内命中多 ⇒ 分段（32 lane/段）压实，靠「空段直接跳」省 GatherMask。
    // 失效条件：`kk <= 32` 时一行最多只装 `kk` 个命中（c6 实测 3~7 个/块），而分段扫描必须把
    //   `al/32` 个掩码字**逐字标量读**出来才知道哪段非空（c6 档 al=512 ⇒ 16 次/块），
    //   再对每个非空段各来一次 `GatherMask`(32 lane) + `PIPE_ALL` ⇒ 为了省几次 GatherMask，
    //   先付 `al/32` 次 UB 标量读；行容量 `kk <= 32` 时这个前置开销大于分段的上限收益。
    // 新式：`kk <= 32` 一律走**整块一次** `GatherMask`（512 lane ≈ 16 cycle 吞吐），掩码字一次不读；
    //   `kk > 32`（c4=64 / c5=128）保持分段，ms 两格一个字节不动。
    // 语义不变：两条路都按扫描序、都以 `cntq < kk` 截断，空槽仍由 chunk 级 `Duplicate(-1)` 铺底。
    const bool segGate = ((qs1 - qs0) * a.k > (int64_t)4096) && (a.k > (int64_t)32);"""

n = s.count(old)
assert n == 1, n
io.open(p, 'w', encoding='utf-8', newline='\n').write(s.replace(old, new))
print('patched', n)
