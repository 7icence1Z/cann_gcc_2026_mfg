# -*- coding: utf-8 -*-
"""[v1802-c5gmask] 在整目录副本上打三个补丁：UB 位图张量 / 每核建位图 / 解交错走 GatherMask。
唯一机制变量 = `RadiusCellLoad` 里 DD==3 && FP16 的解交错实现，其余 7 格代码路径逐字节不碰。

用法：python -X utf8 -B build/v1802_c5_apply.py ops/radius/v1802-c5gmask
"""
import io
import sys

SRC = r'ops/radius/v1791-small-direct-gm/op_kernel/radius.cpp'
DST = sys.argv[1] + r'/op_kernel/radius.cpp'

base = io.open(SRC, encoding='utf-8', newline='').read()
cur = io.open(DST, encoding='utf-8', newline='').read()
assert cur == base, '副本与基线不一致，先重拷'

# ---------------- 补丁 1：UB 里加周期 3 位图张量 ----------------
A1 = """    LocalTensor<int32_t> cvtie{TPosition::VECCALC, 182*1024, 512};
};
"""
B1 = """    LocalTensor<int32_t> cvtie{TPosition::VECCALC, 182*1024, 512};
    // [v1802 · 本包唯一机制变量] Counter 模式 `GatherMask` 解交错的周期 3 位图。
    //   点集是 AoS(x,y,z 交错) ⇒ 解交错 = 取 stride-3 的列；v1791 用 3 条 `Gather`（permute 类）。
    //   `GatherMask` 按「1 bit / 源元素」压实，同一件事的价不是一个量级。
    //   一块 = 512 点 × 3 维 = 1 536 源元素 = 48 word = 192 B；1 536 % 3 == 0
    //   ⇒ 每 512 点块都从同一相位重来 ⇒ 三个相位共用同一份 48 word 位图（无需移位）。
    //   落点 = `cvtie` 之后的已证空闲尾 `[188416, 192512)`，一字节不扩总 UB。
    __aicore__ inline LocalTensor<uint32_t> pat(int d) {
        return LocalTensor<uint32_t>(TPosition::VECCALC, 188416u + (uint32_t)d*192u, 48u);
    }
};
"""
assert cur.count(A1) == 1
cur = cur.replace(A1, B1)

A1b = """static_assert(182*1024+2048 <= 192512, "v1720 qtile tail buffers");
"""
B1b = """static_assert(182*1024+2048 <= 192512, "v1720 qtile tail buffers");
static_assert(188416+3*192 <= 192512, "v1802 deinterleave bit pattern in the free tail");
"""
assert cur.count(A1b) == 1
cur = cur.replace(A1b, B1b)

# ---------------- 补丁 2：解交错改 GatherMask（DD==3 && FP16 专用快路） ----------------
A2 = """        for (int d=0; d<DD; ++d) { Gather(u.plane(d), u.raw, u.stride, 4u*d, (uint32_t)bulk); }
        PipeBarrier<PIPE_ALL>();
    }
"""
B2 = """        if constexpr (DD == 3 && FP16) {
            // [v1802 · 本包唯一机制变量] 3 条 `Gather`（stride-3 列提取）→ 逐 512 点块 `GatherMask`。
            //   每次调用：mask = 3*np ≤ 1 536（< 判题已证的 2 176）、repeatTimes = 1、params {1,1,0,0}
            //   —— 与 v1791 L1598 / L1722 那两处判题 8/8 通过的调用**同形**，只有 mask 长度不同。
            //   顺序与值都与 `Gather` 逐元素同序：第 k 块输出 plane[512k ..)，源读 raw[1536k ..)。
            bool good = true;
            for (int off = 0; off < bulk && good; off += 512) {
                const int np = (bulk - off < 512) ? (bulk - off) : 512;
                for (int d = 0; d < 3; ++d) {
                    uint64_t c = 0;
                    GatherMask(u.plane(d)[off].ReinterpretCast<int32_t>(),
                               u.raw[off*3].ReinterpretCast<int32_t>(),
                               u.pat(d), true, (uint32_t)(3*np), {1,1,0,0}, c);
                    // 文档口径：Counter 模式 total = repeatTimes × mask ⇒ 压实条数必须等于点数。
                    //   不等 ⇒ 位图/接口行为与文档不符 ⇒ 整段退回 v1791 的 Gather（只慢不错）。
                    if (c != (uint64_t)np) { good = false; }
                }
            }
            if (!good) {
                for (int d=0; d<DD; ++d) { Gather(u.plane(d), u.raw, u.stride, 4u*d, (uint32_t)bulk); }
            }
        } else {
            for (int d=0; d<DD; ++d) { Gather(u.plane(d), u.raw, u.stride, 4u*d, (uint32_t)bulk); }
        }
        PipeBarrier<PIPE_ALL>();
    }
"""
assert cur.count(A2) == 1
cur = cur.replace(A2, B2)

# ---------------- 补丁 3：每核建一次位图 ----------------
A3 = """    RadiusCellUB u;
    LocalTensor<int64_t> stridePairs(TPosition::VECCALC,0,u.slab/2);
"""
B3 = """    RadiusCellUB u;
    // [v1802 · 本包唯一机制变量] 周期 3 位图：word w / bit b 覆盖元素 32w+b，bit=1 ⇔ (32w+b)%3 == d。
    //   相位 (32w)%3 = (2w)%3 以 3 为周期 ⇒ 只需 3 个基字 p3[r] = {b : b%3 == r}：
    //   p3[0]=0x49249249（位 0,3,…,30）、p3[1]=0x92492492（位 1,4,…,31）、p3[2]=0x24924924。
    //   plane d 的 word w = p3[(d+w)%3]。建表 = 3×48 = 144 次 UB 标量写，**每核一次**，30 块 slab 共用
    //   ⇒ 摊每查询 ≈1.1 cycle。`Duplicate` 造不了它（3 周期 + 32 B 写粒度会把邻字写成同值）。
    if (DD == 3 && FP16) {
        const uint32_t k3[3] = {0x49249249u, 0x92492492u, 0x24924924u};
        for (int d=0; d<3; ++d) {
            for (int w=0; w<48; ++w) { u.pat(d).SetValue((uint32_t)w, k3[(d+w)%3]); }
        }
        PipeBarrier<PIPE_ALL>();
    }
    LocalTensor<int64_t> stridePairs(TPosition::VECCALC,0,u.slab/2);
"""
assert cur.count(A3) == 1
cur = cur.replace(A3, B3)

io.open(DST, 'w', encoding='utf-8', newline='\n').write(cur)
print('patched %s : chars %d -> %d (delta +%d)' % (DST, len(base), len(cur), len(cur) - len(base)))
