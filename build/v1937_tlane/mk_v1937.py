# -*- coding: utf-8 -*-
r"""v1937-c4-tlane 生成器：从 v1923-dma-tiling 整目录复制，只改 op_kernel/radius.cpp 的
`RadiusCellExact<DD>` 候选复核段（唯一机制变量）。

用法（先删掉已存在的 ops/radius/v1937-c4-tlane）：
    set PYTHONUTF8=1 && python -X utf8 -B build\v1937_tlane\mk_v1937.py
"""
import io
import hashlib
import os
import shutil
import sys

SRC = 'ops/radius/v1923-dma-tiling'
DST = 'ops/radius/v1937-c4-tlane'
FILES = ['op_host/radius.cpp', 'op_kernel/radius.cpp',
         'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']
SRC_MD5 = {
    'op_host/radius.cpp': 'C281F275527B9B83538CD82513BFC720',
    'op_kernel/radius.cpp': 'A703FC4A5167EC9583992D0FE14CEFE8',
    'op_kernel/radius_tiling.h': '1036A15004028CF2B3069319C56A7618',
    'op_kernel/tiling_key_radius.h': 'C34C69A6DDB6E9922249C51E8A2A1E88',
}

HEAD = '''        int hitCnt = 0;
        int hitQq[8];
        int64_t hitI[8];
        // ===== [v1937 · 本包唯一机制变量] 候选复核的 `Mul`/`Add` 按查询摊宽（DD==2）
        //   父版逐查询付 6 条宽度 `al` 的向量 op（`Adds`×2 + `Mul`×2 + `Add` + `CompareScalar`）
        //   ＋1 次 `GatherMask`。按 FACTS §63.52/§64.7 的**平坦价**（每条约 73 cycle，与宽度无关），
        //   其中 `Mul`/`Mul`/`Add` 三条只依赖**本查询**的标量 y 与共享的 `packed`，彼此无跨查询耦合
        //   ⇒ 可把 `Tn` 条查询的 `dist` 放进 `u.dist[0, Tn*al)` 的 `Tn` 个连续段，三条 op 各发**一次**
        //   （宽度 `Tn*al`），op 数从 `3/查询` 降到 `3/Tn`。
        //   **lane 数逐位不变**（`Tn*al` 段 = `Tn` 段 `al`），且
        //   `Adds` 与 `CompareScalar`/`GatherMask` **仍逐查询**（掩码仍从 `u.mask` 第 0 位开始，不做切片
        //   ⇒ 不引入任何 32 B 掩码跨步假设）；每个值仍是「同一 IEEE 运算、同一操作数、同一顺序」
        //   ⇒ 输出与父版**逐位相同**。
        //   闸：`DD==2 ∧ al>0 ∧ 2*al <= RadiusCellUB::capacity(4096)`，且
        //   `Tn = min(4, 4096/al, 本批未满 k 的查询数)`；`Tn==1` 时走父版逐查询序列（同序同 op）。
        const int Tmax = ((DD == 2) && al > 0 && al * 2 <= RadiusCellUB::capacity)
                         ? (RadiusCellUB::capacity / al) : 1;
        const int Tb = (Tmax > 4) ? 4 : Tmax;
        int actQ[8];
        int64_t actI[8];
        int actC[8];
        int na = 0;
        for (int qq = 0; qq < rem; ++qq) {
            const int q = q0 + qq;
            const int c0 = u.counts.GetValue(q);
            if (c0 == kk) { continue; }
            actQ[na] = qq;
            actI[na] = epoch + u.rows.GetValue(first+q);
            actC[na] = c0;
            ++na;
        }
        for (int b0 = 0; b0 < na; b0 += Tb) {
            const int Tn = (na - b0 < Tb) ? (na - b0) : Tb;
            if (Tn > 1) {
                for (int t = 0; t < Tn; ++t) {
                    Adds(u.dist[t*al], u.packed(0), -u.ys.GetValue(q0+actQ[b0+t]), al);
                }
                for (int t = 0; t < Tn; ++t) {
                    Adds(u.term[t*al], u.packed(1), -u.ys.GetValue(512+q0+actQ[b0+t]), al);
                }
                PipeBarrier<PIPE_V>();
                Mul(u.dist,u.dist,u.dist,Tn*al);
                PipeBarrier<PIPE_V>();
                Mul(u.term,u.term,u.term,Tn*al);
                PipeBarrier<PIPE_V>();
                Add(u.dist,u.dist,u.term,Tn*al);
                PipeBarrier<PIPE_V>();
            } else {
                for (int d=0; d<DD; ++d) {
                    auto v = d ? u.term : u.dist;
                    Adds(v, u.packed(d), -u.ys.GetValue(d*512+q0+actQ[b0]), al);
                    PipeBarrier<PIPE_V>();
                    Mul(v,v,v,al);
                    PipeBarrier<PIPE_V>();
                    if (d) { Add(u.dist,u.dist,v,al); PipeBarrier<PIPE_V>(); }
                }
            }
            for (int t = 0; t < Tn; ++t) {
                const int qq = actQ[b0+t];
                const int q = q0 + qq;
                int count = actC[b0+t];
                int64_t i = actI[b0+t];
                const int dofs = t * al;
'''


def read_lines(path):
    with io.open(path, encoding='utf-8', newline='') as f:
        return f.read().split('\n')


def main():
    if os.path.exists(DST):
        print('DST exists, remove it first: ' + DST)
        return 1
    for rel in FILES:
        d = os.path.join(DST, os.path.dirname(rel))
        if not os.path.isdir(d):
            os.makedirs(d)
        shutil.copy2(os.path.join(SRC, rel), os.path.join(DST, rel))
        b = open(os.path.join(SRC, rel), 'rb').read()
        got = hashlib.md5(b).hexdigest().upper()
        if got != SRC_MD5[rel]:
            print('SRC md5 mismatch %s %s != %s' % (rel, got, SRC_MD5[rel]))
            return 1

    p = os.path.join(DST, 'op_kernel/radius.cpp')
    L = read_lines(p)

    # 锚点 1：`int hitCnt = 0;` + `int hitQq[8];`（RadiusCellExact 的 Q=8 批内循环开头）
    i0 = None
    for i, s in enumerate(L):
        if s == '        int hitCnt = 0;' and L[i+1] == '        int hitQq[8];':
            i0 = i
            break
    assert i0 is not None, 'anchor hitCnt not found'
    assert L[i0+2] == '        int64_t hitI[8];'

    # 锚点 2：批内循环尾 `pending += count < a.k;` / `PipeBarrier<PIPE_ALL>();` / `        }`
    i1 = None
    for i in range(i0, i0 + 120):
        if L[i] == '            pending += count < a.k;':
            assert L[i+1] == '            PipeBarrier<PIPE_ALL>();', L[i+1]
            assert L[i+2] == '        }', L[i+2]
            i1 = i + 2
            break
    assert i1 is not None, 'anchor pending not found'

    # 锚点 3：复核段起点（CompareScalar），到 i1-1 为止是「每查询」尾段
    j = None
    for i in range(i0, i1):
        if L[i] == '            CompareScalar(u.mask,u.dist,a.r2,CMPMODE::LE,al);':
            j = i
            break
    assert j is not None, 'anchor CompareScalar not found'
    tail = L[j:i1]
    assert tail[-1] == '            PipeBarrier<PIPE_ALL>();', repr(tail[-1])
    # 尾段里除 CompareScalar 外不得出现 u.dist（保证 +dofs 只改这一处）
    nd = [x for x in tail if 'u.dist' in x]
    assert len(nd) == 1 and nd[0] == L[j], nd

    tail2 = [('    ' + x if x.strip() else x) for x in tail]
    hit = [n for n, x in enumerate(tail2) if 'CompareScalar(u.mask,u.dist,a.r2' in x]
    assert len(hit) == 1
    tail2[hit[0]] = tail2[hit[0]].replace('u.mask,u.dist,', 'u.mask,u.dist[dofs],')

    new = HEAD.split('\n')[:-1] + tail2 + ['            }', '        }']
    L[i0:i1 + 1] = new

    out = '\n'.join(L)
    assert '\r' not in out
    with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(out)

    b = open(p, 'rb').read()
    print('v1937 radius.cpp: %d B  CRLF=%d  md5=%s'
          % (len(b), b.count(b'\r\n'), hashlib.md5(b).hexdigest().upper()))
    print('lines: %d' % len(L))
    for rel in FILES[1:]:
        b = open(os.path.join(DST, rel), 'rb').read()
        print('%-32s %6d B  CRLF=%d  md5=%s'
              % (rel, len(b), b.count(b'\r\n'), hashlib.md5(b).hexdigest().upper()))
    return 0


if __name__ == '__main__':
    sys.exit(main())
