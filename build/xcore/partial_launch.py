#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""部分调度实验：让**真实的 v218 CORE 段代码**只被前 t 个"块"执行一次，
看看哪些查询槽位从来没有被写过。

做法：不在 tools/ 下改任何东西，而是 import tools/radius_hostsim.py，
把它的 DRIVER 源码里那一行
    for (int64_t bid = 0; bid < bn; ++bid) {
替换成
    for (int64_t bid = 0; bid < (bn < RUN_BLOCKS ? bn : RUN_BLOCKS); ++bid) {
再编译运行。CORE 段（kernel 算法）一个字节都没动。

注意：这是**公式层面的模拟**（"GetBlockNum() 报 bn，但只有 t 个 AIV 真的跑起来"），
不是真机实验；它的唯一用途是说明"少跑块"这个故障模式在输出上长什么样。
"""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
HERE = os.path.join(ROOT, 'build', 'xcore')
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import radius_hostsim as H  # noqa: E402

KERNEL = os.path.join(ROOT, 'ops', 'radius', 'v218-wrapscan', 'op_kernel', 'radius.cpp')
SENTINEL = 424242
OLD = 'for (int64_t bid = 0; bid < bn; ++bid) {'
NEW = 'for (int64_t bid = 0; bid < (bn < RUN_BLOCKS ? bn : RUN_BLOCKS); ++bid) {'


def build(t):
    assert OLD in H.DRIVER, 'DRIVER 的循环行变了，需要重看 tools/radius_hostsim.py'
    drv = H.DRIVER.replace(OLD, NEW)
    # 与 tools/radius_hostsim.py:771-774 相同的占位符替换（IO 模式口径）
    drv = (drv.replace('__G_SEG__', '0')
              .replace('__G_POLICY__', '0')
              .replace('__G_CAPR__', '456')
              .replace('__SEG_ASSIGN__', ';'))
    drv = '#define RUN_BLOCKS %d\n' % t + drv
    cut = drv.index('int main(')      # 与 tools/radius_hostsim.py:786 同一做法：换掉 main
    src = os.path.join(HERE, 'partial_%d.cpp' % t)
    exe = os.path.join(HERE, 'partial_%d.exe' % t)
    core = H.extract_core(KERNEL)
    body = H.PRELUDE + H.HELPER + H.HALF_REF + core + drv[:cut] + H.IO_MAIN
    open(src, 'w', encoding='utf-8', newline='\n').write(body)
    p = subprocess.run(['g++', '-O1', '-std=c++17', '-w', '-DRADIUS_IOMODE',
                        '-o', exe, src], capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    if p.returncode != 0:
        print('编译失败:\n', p.stderr[:4000])
        sys.exit(2)
    return exe


def run_case(exe, case, bn, m):
    out = os.path.join(HERE, 'partial_out.txt')
    p = subprocess.run([exe, os.path.join(HERE, case), out, str(bn)],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        print('运行失败 rc=%d\n%s' % (p.returncode, p.stderr[-2000:]))
        return None
    toks = open(out, encoding='utf-8').read().split()
    E = int(toks[0])
    vals = [int(v) for v in toks[1:]]
    K = E // m
    unwritten = [q for q in range(m)
                 if any(v == SENTINEL for v in vals[q * K:(q + 1) * K])]
    return E, K, vals, unwritten


def main():
    print('kernel =', KERNEL)
    print('CORE 段取自 v218；只改驱动里的块循环')
    print()
    print('| 用例 | bn(GetBlockNum) | 实际执行的块 t | 未写查询 | 未写的槽位数 |')
    print('|---|---|---|---|---|')
    for case, bn, m in (('caseA_m5_single.txt', 40, 5),
                        ('caseB_m7_multibatch.txt', 40, 7),
                        ('caseB_m7_multibatch.txt', 3, 7)):
        for t in (bn, bn - 1, bn // 2):
            exe = build(t)
            r = run_case(exe, case, bn, m)
            if r is None:
                return 1
            E, K, vals, unwritten = r
            nslots = sum(1 for q in unwritten for v in vals[q * K:(q + 1) * K]
                         if v == SENTINEL) // 2
            print('| %s | %d | %d | %s | %d |'
                  % (case, bn, t, (str(unwritten) if unwritten else '无'), nslots))
    return 0


if __name__ == '__main__':
    sys.exit(main())
