# -*- coding: utf-8 -*-
"""v1004-mix = v1003-mix + 三处跨 pipe 屏障（V->S / S->MTE3）+ 闸门收窄到 ms 两格。

唯一变量（相对 v1003-mix）：
  (1) 掩码 V 写 -> 标量读：PipeBarrier<PIPE_V> 之后补 PipeBarrier<PIPE_ALL>
  (2) 行缓冲 V 写(-1) -> 标量写：同上
  (3) 行缓冲标量写 -> MTE3 整行 DataCopy：落盘前补 PipeBarrier<PIPE_ALL>
  (4) 准入收窄：n>=8192 且 (q1-q0)*n>=4000000 且 k>=64
      ⇒ 本机只接管 c4 档（n 16k-24k、m 16k-24k）与 c5 档（n 57k-65k、m≈5.1e3）；
        c3(n≈16384, perCore≈1.2e6) / c6(k<64) / c1・c7(k<64) / c2・c8(多批) 一律落回 v940 老臂。
"""
import io, os, shutil, hashlib

ROOT = r'D:\cann_gcc_2026_mfg'
SRC = os.path.join(ROOT, 'ops', 'radius', 'v1003-mix')
DST = os.path.join(ROOT, 'ops', 'radius', 'v1004-mix')

P1_OLD = '''        Duplicate(rj32, (int32_t)-1, (uint32_t)(RZ_QB * 2 * k));
        PipeBarrier<PIPE_V>();'''
P1_NEW = '''        Duplicate(rj32, (int32_t)-1, (uint32_t)(RZ_QB * 2 * k));
        PipeBarrier<PIPE_V>();
        PipeBarrier<PIPE_ALL>();   // [v1004] V 写 -1 -> 标量 SetValue 读改写：跨 pipe 缺口'''

P2_OLD = '''                CompareScalar(mk, d2, a.r2, CMPMODE::LE, al);
                PipeBarrier<PIPE_V>();'''
P2_NEW = '''                CompareScalar(mk, d2, a.r2, CMPMODE::LE, al);
                PipeBarrier<PIPE_V>();
                PipeBarrier<PIPE_ALL>();   // [v1004] V 写掩码 -> S 读掩码：跨 pipe 缺口'''

P3_OLD = '''        // 整行落盘（空槽已在 UB 里是 -1；槽起点 32 B 对齐由 k%4==0 保证）
        for (int64_t q = 0; q < nq; ++q) {'''
P3_NEW = '''        // [v1004] S 写行缓冲 -> MTE3 整行 DataCopy 读：必须在落盘**之前**屏障
        PipeBarrier<PIPE_ALL>();
        // 整行落盘（空槽已在 UB 里是 -1；槽起点 32 B 对齐由 k%4==0 保证）
        for (int64_t q = 0; q < nq; ++q) {'''

P4_OLD = '''    if (!(n >= 4096)) { return false; }                // 表长 ∝ min(n,2048)：小 n 交老臂
    if ((qs1 - qs0) * n < 16384) { return false; }     // 每核工作量太小，表摊不薄'''
P4_NEW = '''    // [v1004] 闸门收窄：只赌 ms 两格（c4/c5 形状）。c3(n≈16384, perCore≈1.2e6) 太稀，
    //   密度假设在那里是脆的；c6(k<64) 与 c1/c7(k<64) 交老臂。落回老臂 = v940 逐字节原码。
    if (!(n >= 8192)) { return false; }
    if ((qs1 - qs0) * n < 4000000) { return false; }
    if (k < 64) { return false; }'''


def main():
    src = io.open(os.path.join(SRC, 'op_kernel', 'radius.cpp'), encoding='utf-8').read()
    out = src
    for old, new in ((P1_OLD, P1_NEW), (P2_OLD, P2_NEW), (P3_OLD, P3_NEW), (P4_OLD, P4_NEW)):
        assert out.count(old) == 1, (out.count(old), old[:60])
        out = out.replace(old, new, 1)
    out = out.replace('[v1003-mix]  radius', '[v1004-mix]  radius', 1)

    if os.path.isdir(DST):
        shutil.rmtree(DST)
    os.makedirs(os.path.join(DST, 'op_kernel'))
    os.makedirs(os.path.join(DST, 'op_host'))
    io.open(os.path.join(DST, 'op_kernel', 'radius.cpp'), 'w', encoding='utf-8', newline='\n').write(out)
    for rel in ['op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h', 'op_host/radius.cpp']:
        shutil.copyfile(os.path.join(SRC, rel.replace('/', os.sep)),
                        os.path.join(DST, rel.replace('/', os.sep)))
    for rel in ['op_kernel/radius.cpp', 'op_kernel/radius_tiling.h',
                'op_kernel/tiling_key_radius.h', 'op_host/radius.cpp']:
        b = io.open(os.path.join(DST, rel.replace('/', os.sep)), 'rb').read()
        print('%-30s %7d B crlf=%d md5=%s' % (rel, len(b), b.count(b'\r\n'),
                                              hashlib.md5(b).hexdigest().upper()))
    print('PIPE_ALL count =', out.count('PipeBarrier<PIPE_ALL>()'))


main()
