# -*- coding: utf-8 -*-
"""v2344-us4-bladder 专项门禁：host 分派真值 + 判题拓扑下每核 nq / Sigma nq == m / golden。

为什么必须单开（AGENTS 第 9 节第 20 条）：
  - `run_suite.py` / `v2325_us_tu.py` 的驱动**自己算 tiling**（`FPGATE_LAND`），
    `op_host/radius.cpp` 的 blockDim 决策一次都不执行 ⇒ 34/34 全绿对"B 是否真变成 1/2/4/7/40"零覆盖。
  - `build/v1032_pc.py` 对**本包内核**编译不过（B 列的 `shim2dt.h` 缺 `Sort32`/`MrgSort`/
    `HardEvent::MTE2_S`，本内核 vec 臂要用），见 NOTES 里贴的原始报错。
  ⇒ 本脚本做三件事：
    A) 把本包 `op_host/radius.cpp` 的 **v2344 分派块原文抽出**，套 main 用 g++ 编译执行
       ⇒ 直接读出 host 对判题 µs 形状算出的 bn（"B 真生效"的硬证据，不是 Python 复刻）。
    B) 用 µs key 的 TU（SMALL_US=1）按这些 bn **真跑 kernel**，与全量扫 golden 逐字节对拍。
    C) 每核 nq：按驱动与内核**同一个整数除法**（`drv.cpp` L75-76 ≡ `radius.cpp` L5793-5794）
       给出每核条数与 Sigma，并逐格校验 Sigma == m。
       ⚠️ 本仓驱动**不打印每核 ok**（`STAT` 只有 dc/get/set/vec 聚合），所以这里不给"每核 ok=1"，
       只给"每核分到几条 + 逐字节 golden PASS"。不许把表格说成插桩实测。
"""
import io
import os
import re
import subprocess
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
sys.path.insert(0, os.path.join(ROOT, 'build'))

import run_suite as rs          # noqa: E402
import v2325_us_tu as U         # noqa: E402

ab = rs.ab
PKG = 'v2344-us4-bladder'
OUTD = os.path.join(ROOT, 'build', 'v2344_probe_out')
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case.txt')
GXX = r'C:\mingw64\bin\g++.exe'
FAIL = []

HOST = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_host', 'radius.cpp')


def fail(msg):
    FAIL.append(msg)
    print('  FAIL ' + msg)


def host_bn_table():
    lines = io.open(HOST, encoding='utf-8').read().split('\n')
    i0 = next(i for i, l in enumerate(lines) if 'v2344-us4-bladder' in l)
    i1 = next(j for j in range(i0, len(lines)) if 'if (cap < block_dim)' in lines[j])
    block = '\n'.join(lines[i0:i1])
    for key in ('dtype_x', 'ge::DT_FLOAT16', 'wide_axis', 'bstar'):
        assert key in block, '抽出的分派块缺少 %s' % key
    tu = os.path.join(OUTD, '_hostcap.cpp')
    exe = os.path.join(OUTD, '_hostcap.exe')
    src = '\n'.join([
        '#include <cstdio>', '#include <cstdint>',
        'namespace ge { enum DT : int { DT_FLOAT = 0, DT_FLOAT16 = 1, DT_BF16 = 2 }; }',
        'static void one(long long m, int d, int dt, int wide) {',
        '    const bool wide_axis = (wide != 0);',
        '    int32_t block_dim = 40;',
        '    if (m > 0 && m < (long long)block_dim) { block_dim = (int32_t)m; }',
        '    const ge::DT dtype_x = (ge::DT)dt;',
        block,
        '    if (cap < block_dim) { block_dim = cap; }',
        '    printf("m=%-5lld %s %s wide=%d -> bn=%-2d (cap=%d)\\n",',
        '           m, (d == 3) ? "D=3" : "D=2", (dt == 0) ? "f32" : ((dt == 1) ? "f16" : "oth"),',
        '           wide, (int)block_dim, (int)cap);',
        '}',
        'int main() {',
        '    one(75, 3, 0, 0);   // c1',
        '    one(75, 3, 1, 0);   // c7',
        '    one(28, 2, 0, 0);   // c2',
        '    one(28, 2, 1, 0);   // c8',
        '    one(41, 2, 0, 0); one(21, 2, 1, 0); one(19, 3, 0, 0);',
        '    one(3, 2, 1, 0); one(1, 3, 0, 0);',
        '    one(6000, 2, 0, 1); one(5120, 3, 1, 1); one(16384, 2, 1, 1);',
        '    return 0;',
        '}',
    ])
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write(src)
    p = subprocess.run([GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('host 分派块编译失败')
    q = subprocess.run([exe], capture_output=True, text=True, encoding='utf-8', errors='replace')
    print('--- A) host 分派真值（本包 op_host/radius.cpp 原文抽出后编译执行）---')
    print(q.stdout.rstrip())
    return q.stdout


def part(m, bn):
    """`drv.cpp` L75-76 ≡ `radius.cpp` L5793-5794：q0 = m*bid/bn, q1 = m*(bid+1)/bn。"""
    ps = [((m * i) // bn, (m * (i + 1)) // bn) for i in range(bn)]
    return [b - a for a, b in ps]


# name, n, m, d, k, dtype, bx, by, [bn...]（第一个 = 本包 host 分派值，第二个 = 基线 bstar 值）
CASES = [
    ('c1-d3k32-f32', 1025, 75, 3, 32, 'f32', 1, 1, [1, 19]),
    ('c7-d3k32-f16', 1025, 75, 3, 32, 'f16', 1, 1, [2, 19]),
    ('c2-d2k8-f32', 1025, 28, 2, 8, 'f32', 2, 2, [4, 14]),
    ('c8-d2k8-f16', 1025, 28, 2, 8, 'f16', 1, 2, [7, 14]),
]


def main():
    txt = host_bn_table()
    for pat, nm in ((r'm=75\s+D=3 f32 wide=0 -> bn=1', 'c1=1'),
                    (r'm=75\s+D=3 f16 wide=0 -> bn=2', 'c7=2'),
                    (r'm=28\s+D=2 f32 wide=0 -> bn=4', 'c2=4'),
                    (r'm=28\s+D=2 f16 wide=0 -> bn=7', 'c8=7')):
        if not re.search(pat, txt):
            fail('host 真值缺 %s' % nm)
    if txt.count('wide=1 -> bn=40') != 3:
        fail('wide_axis 三档未保持 40')

    print('')
    print('--- B) µs key TU：按 host 的 bn 真跑 kernel，与 golden 逐字节对拍 ---')
    exe, cdt = U.build_exe_us(PKG)
    print('µs TU 编译: OK  %.2f s  (%s)' % (cdt, os.path.basename(exe)))
    for (name, n, m, d, k, dt, bx, by, bns) in CASES:
        c = ab.case_of(name, n, m, d, k, 6.0, ign=False, dtype=dt,
                       seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                       same=False, bx=bx, by=by, half=400)[1]
        for bn in bns:
            out = os.path.join(OUTD, 'nq_%s_b%d.txt' % (name, bn))
            raw, err = ab.run(exe, c, out, bn)
            if raw is None:
                print('  %-14s bn=%-3d CRASH %s' % (name, bn, (err or '')[-200:]))
                fail('%s bn=%d CRASH' % (name, bn))
                continue
            ok, msg, det = rs.cmp_gold(raw, c)
            nqs = part(m, bn)
            sm = sum(nqs)
            show = ','.join(str(x) for x in nqs) if bn <= 20 else '%d cores' % bn
            good = ok and sm == m
            print('  %-14s bn=%-3d golden=%-5s Sigma_nq=%-3d/%-3d max_nq=%-2d nq=[%s]%s'
                  % (name, bn, 'PASS' if ok else 'FAIL', sm, m, max(nqs), show,
                     '' if good else '   <-- 不一致'))
            if not ok:
                fail('%s bn=%d golden %s %s' % (name, bn, msg, det))
            if sm != m:
                fail('%s bn=%d Sigma_nq=%d != m=%d' % (name, bn, sm, m))
    print('')
    print('RESULT: %s' % ('PASS' if not FAIL else ('FAIL ' + str(FAIL))))
    return 0 if not FAIL else 1


if __name__ == '__main__':
    sys.exit(main())
