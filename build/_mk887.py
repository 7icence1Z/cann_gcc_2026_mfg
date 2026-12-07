# -*- coding: utf-8 -*-
"""v887-chain2x 生成器：v870-slim-mech + `RadiusCellExact` 两条查询链真交错（仅 c4 路径）。

用法：
  python -X utf8 -B build/_mk887.py            # 生成 ops/radius/v887-chain2x
  python -X utf8 -B build/_mk887.py --force    # 生成 ops/radius/v887b-pairforce（闸恒开，二分用）

三处替换（全部 assert count==1）：
  1) RadiusCellUB：新增 dist2（落 plane(0..2) 死区 [21504,31232)）+ pairAl 常量 + static_assert
  2) RadiusCellExact：算术段按「能否配对」二分；单链分支逐字保留原码
  3) RadiusCellExact：CompareScalar 的源改为 (fromPre ? dist2 : dist)
不动：slab/packet/capacity、packed/plane/raw/halves/dist/term/work/hits/mask 地址、
      候选顺序、掩码、GatherMask、counts/rows、写回、快路径。
"""
import shutil, hashlib, os, sys

FORCE = '--force' in sys.argv
SRC = 'ops/radius/v870-slim-mech'
DST = 'ops/radius/v887b-pairforce' if FORCE else 'ops/radius/v887-chain2x'
REL = 'op_kernel/radius.cpp'

# ---- 1) UB 成员 ----
OLD1 = """    LocalTensor<int64_t> o1row{TPosition::VECCALC, 16*1024+1024+2048, 256};
};
"""
NEW1 = """    LocalTensor<int64_t> o1row{TPosition::VECCALC, 16*1024+1024+2048, 256};
    // [v887] 2 链交错用的第二份临时区之一。落点 = plane(0..2) 的死区：
    //   `RadiusCellExact`（L1511-1601）对 plane(d) 零引用，下一块 slab 由 Gather 整块重写。
    //   行缓冲已占 [16K,21504) ⇒ 本块 [21504,21504+9728) ⊆ [16K,40K)，UB 末端一字节不增。
    //   第二份 `term2` 直接复用 u.work（Exact 算术段内 u.work/u.hits 未被读写）。
    static constexpr int pairAl = PAIREL;
    LocalTensor<float> dist2{TPosition::VECCALC, 21504, pairAl};
};
static_assert(21504 + PAIRCAPT*4 <= 40*1024, "v887 dist2 inside the dead plane slab");
"""
NEW1 = NEW1.replace('PAIREL', '4096' if FORCE else '2432')
NEW1 = NEW1.replace('PAIRCAPT', '4096' if FORCE else '2432')

# ---- 2) 算术段 ----
OLD2 = """        for (int d=0; d<DD; ++d) {
            auto v = d ? u.term : u.dist;
            Adds(v, u.packed(d), -u.ys.GetValue(d*512+q), al);
            PipeBarrier<PIPE_V>();
            Mul(v,v,v,al);
            PipeBarrier<PIPE_V>();
            if (d) { Add(u.dist,u.dist,v,al); PipeBarrier<PIPE_V>(); }
        }
        CompareScalar(u.mask,u.dist,a.r2,CMPMODE::LE,al);
"""

NEW2 = """        const bool fromPre = (q == pre);
        if (!fromPre) {
            int qb = -1;
            if (al <= RadiusCellUB::pairAl && q+1 < nq
                && (int)u.counts.GetValue(q+1) != (int)a.k) { qb = q+1; }
            if (qb < 0) {
                for (int d=0; d<DD; ++d) {
                    auto v = d ? u.term : u.dist;
                    Adds(v, u.packed(d), -u.ys.GetValue(d*512+q), al);
                    PipeBarrier<PIPE_V>();
                    Mul(v,v,v,al);
                    PipeBarrier<PIPE_V>();
                    if (d) { Add(u.dist,u.dist,v,al); PipeBarrier<PIPE_V>(); }
                }
            } else {
                // [v887 · 唯一机制变量] 两条查询的算术链交错发：A=q 走 dist/term，B=q+1 走 dist2/work。
                //   成对相邻发出；两条独立链之间不插屏障，只在依赖边前留 PIPE_V。
                //   每条链的指令、操作数、IEEE 舍入序与串行版逐字相同 ⇒ dist/dist2 逐位相同。
                pre = qb;
                for (int d=0; d<DD; ++d) {
                    auto vA = d ? u.term : u.dist;
                    auto vB = d ? u.work : u.dist2;
                    Adds(vA, u.packed(d), -u.ys.GetValue(d*512+q), al);
                    Adds(vB, u.packed(d), -u.ys.GetValue(d*512+qb), al);
                    PipeBarrier<PIPE_V>();
                    Mul(vA,vA,vA,al);
                    Mul(vB,vB,vB,al);
                    PipeBarrier<PIPE_V>();
                    if (d) {
                        Add(u.dist, u.dist, vA, al);
                        Add(u.dist2,u.dist2,vB,al);
                        PipeBarrier<PIPE_V>();
                    }
                }
            }
        }
        CompareScalar(u.mask, fromPre ? u.dist2 : u.dist, a.r2, CMPMODE::LE, al);
"""

# ---- 3) 循环头引入 pre ----
OLD3 = """    int pending = 0;
    for (int q=0; q<nq; ++q) {
        int count = u.counts.GetValue(q);
"""
NEW3 = """    int pending = 0;
    int pre = -1;   // [v887] 算术已在本轮配对中算好的第二条查询号；-1 = 无
    for (int q=0; q<nq; ++q) {
        int count = u.counts.GetValue(q);
"""


def md5(b):
    return hashlib.md5(b).hexdigest().upper()


def main():
    if os.path.isdir(DST):
        shutil.rmtree(DST)
    shutil.copytree(SRC, DST)
    p = os.path.join(DST, REL)
    raw = open(p, 'rb').read()
    assert b'\r\n' not in raw, 'source has CRLF'
    s = raw.decode('utf-8')
    for tag, old, new in (('UB', OLD1, NEW1), ('ARITH', OLD2, NEW2), ('HEAD', OLD3, NEW3)):
        n = s.count(old)
        assert n == 1, 'anchor %s count = %d (expect 1)' % (tag, n)
        s = s.replace(old, new)
    out = s.encode('utf-8')
    assert b'\r\n' not in out, 'output would contain CRLF'
    with open(p, 'wb') as f:
        f.write(out)
    print('parent  : %d B  md5 %s' % (len(raw), md5(raw)))
    print('target  : %d B  md5 %s   (%s)' % (len(out), md5(out), DST))
    print('delta   : %+d B  %+d 行  (force=%s)'
          % (len(out) - len(raw), s.count('\n') - raw.count(b'\n'), FORCE))
    print('net vs 134104: %+d B  => %s' % (len(out) - 134104, 'OK' if len(out) <= 134104 else 'OVER'))
    assert len(out) <= 134104, 'net bytes exceed 134104'
    return 0


if __name__ == '__main__':
    sys.exit(main())
