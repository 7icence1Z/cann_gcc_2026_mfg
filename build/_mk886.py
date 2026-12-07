# -*- coding: utf-8 -*-
"""v886-probe-chain2x 生成器：把 v870-slim-mech 的 RadiusCellExact 算术段整条 d 链再跑一遍。

唯一变量：op_kernel/radius.cpp L1519-L1526 的 `for (int d=0; d<DD; ++d)` 算术段外层套
`for (int rep=0; rep<2; ++rep)`，并在两遍之间留一个 PipeBarrier<PIPE_V>()。
幂等性：d==0 用 Adds 从 packed(0) 重算 dist（覆盖，不累加），d>=1 先重算 term 再 Add 进 dist
      ⇒ 第二遍的 dist 与第一遍逐位相同。故输出必须逐字节不变。
不动：UB 布局 / slab / packet / capacity / 候选顺序 / 掩码 / 压实 / 写回。
"""
import shutil, hashlib, os, sys

SRC = 'ops/radius/v870-slim-mech'
DST = 'ops/radius/v886-probe-chain2x'
REL = 'op_kernel/radius.cpp'

OLD = """        for (int d=0; d<DD; ++d) {
            auto v = d ? u.term : u.dist;
            Adds(v, u.packed(d), -u.ys.GetValue(d*512+q), al);
            PipeBarrier<PIPE_V>();
            Mul(v,v,v,al);
            PipeBarrier<PIPE_V>();
            if (d) { Add(u.dist,u.dist,v,al); PipeBarrier<PIPE_V>(); }
        }
"""

NEW = """        // ===== [v886 · 唯一机制变量] 幂等放大器：整条 d 链原样再跑一遍 =====
        //   价格 = 这条算术链（Adds/Mul/Add + 3*DD 个 PIPE_V）的一次全长成本。
        //   幂等性：d==0 的 Adds 是**覆盖** dist（不是累加），d>=1 先重算 term 再 Add 进 dist
        //     ⇒ 第二遍的 dist 与第一遍逐位相同 ⇒ 输出必须逐字节不变（_golden_cmp 8/8 是硬门禁）。
        //   防 CSE：两遍之间夹一个 PipeBarrier<PIPE_V>()，编译器不得跨屏障消除重复计算。
        //   同一构造在 v858/v859/v860 判题机上真实产生了非零 Δ（+4.44% / +2.13%）⇒ 工具链不会消掉它。
        for (int rep=0; rep<2; ++rep) {
        for (int d=0; d<DD; ++d) {
            auto v = d ? u.term : u.dist;
            Adds(v, u.packed(d), -u.ys.GetValue(d*512+q), al);
            PipeBarrier<PIPE_V>();
            Mul(v,v,v,al);
            PipeBarrier<PIPE_V>();
            if (d) { Add(u.dist,u.dist,v,al); PipeBarrier<PIPE_V>(); }
        }
        PipeBarrier<PIPE_V>();
        }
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
    n = s.count(OLD)
    assert n == 1, 'anchor count = %d (expect 1)' % n
    s2 = s.replace(OLD, NEW)
    out = s2.encode('utf-8')
    assert b'\r\n' not in out, 'output would contain CRLF'
    with open(p, 'wb') as f:
        f.write(out)
    old_lines, new_lines = s.count('\n'), s2.count('\n')
    print('parent %s : %d B  md5 %s  lines %d' % (REL, len(raw), md5(raw), old_lines))
    print('v886   %s : %d B  md5 %s  lines %d' % (REL, len(out), md5(out), new_lines))
    print('delta  : %+d B  %+d 行' % (len(out) - len(raw), new_lines - old_lines))
    print('net vs 134104 基线: %+d B  (上限 134104 ⇒ %s)'
          % (len(out) - 134104, 'OK' if len(out) <= 134104 else 'OVER'))
    assert len(out) <= 134104, 'net bytes exceed 134104'
    # 逐字节核对：除该锚点外无其它改动
    import difflib
    d = list(difflib.unified_diff(s.split('\n'), s2.split('\n'), lineterm='', n=0))
    print('diff hunks: %d 行被改/加' % (len([x for x in d if x.startswith(('+', '-')) and not x.startswith(('+++', '---'))])))
    return 0


if __name__ == '__main__':
    sys.exit(main())
