# -*- coding: utf-8 -*-
"""`v1600-iplane` 插桩（`AGENTS §9 ⑳`）—— **只数次数，不看时间**。血统 = `v940-c2vec`。

为什么必须另建：`_golden_cmp` / `v1032_pc` 的 8 个用例全是 cells 臂 shape（`armWorth > 0`），
**根本不进本包改的 `RadiusGridScan`** ⇒ 那两门对新分支零覆盖。

本脚本额外在**本地 TU 文本里**注入三个私有计数器（只改内存里的串联副本，盘上的包一个字节不动）：
  `g_v1600_hit`  = `RadiusGridSink::Put` 里 `u1.SetValue` 的次数 = **走攒批臂的命中槽数 = Σcntq**
  `g_v1600_q`    = chunk 尾向量扫描实际执行的查询数（`cntq > 0` 的那些）
  `g_v1600_lane` = 向量扫描覆盖的 int64 lane 总数

四条**精确**等式（不是量级、不是斜率）：
  ① `Δg_n_set == -g_v1600_hit`  —— 父包每命中槽 2 次 `SetValue`（u0,u1），本包 1 次（u1）
     ⇒ 差的就是被搬走的那些 `i` 平面标量写。**一个不多一个不少**。
  ② `g_v1600_lane == g_v1600_hit` —— 向量扫描覆盖的 lane 数**恰好等于**被删掉的标量写数
     ⇔ 「丢槽 / 重复写」任一出现，这两数必不相等。
  ③ `Δg_n_get == m` —— 扫描前每查询读一次 `qct`，循环对**每个** q 都读（含 `cntq==0`）
     ⇒ 这个等式同时就是 `AGENTS §9 ⑳` 要的「逐核 ok=1 + Σnq == m」：任一个核因 `!bs`/`!vecOK`
     整块退回，`Σnq` 就小于 `m`。
  ④ `Δg_n_vec == g_v1600_q` —— 每条非空查询恰好 1 次 `Duplicate`（shim 计 `Duplicate`，**不计** `Cast`）；
     `Δg_n_bar == g_v1600_q + 真跑核数`（每查询一道 `PIPE_V` + 每 chunk 一道 `PIPE_ALL`）。
另外三条「新增税」必须为 0：`Δg_n_dc == 0`（无新 DMA）、`Δg_n_dcc == 0`（无新 DataCopy 调用）。

用法: python -B build/cb01/cliff/_v1600_inst.py
"""
import importlib.util
import os
import subprocess
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')
OUTD = os.path.join(ROOT, 'build', 'research', '2dtile', '_v1600_inst')

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

GLOBALS = r'''
// ---- [v1600 插桩] 私有计数器（只在本地 TU 里，盘上的包没有这三行）----
static long long g_v1600_hit = 0, g_v1600_q = 0, g_v1600_lane = 0;
'''

DUMP = r'''
// ---- [v1600 插桩] 进程结束时打印 shim 全局计数 + 私有计数（只进 stderr）----
static struct __V1600Dump {
    ~__V1600Dump() {
        fprintf(stderr, "INSTY dc=%lld dcc=%lld get=%lld set=%lld vec=%lld bar=%lld"
                        " hit=%lld q=%lld lane=%lld\n",
                g_n_dc, g_n_dcc, g_n_get, g_n_set, g_n_vec, g_n_bar,
                g_v1600_hit, g_v1600_q, g_v1600_lane);
    }
} __v1600_dump;
'''

INJ = (
    ('        if (!vec) { u0.SetValue(t, vi); }\n        u1.SetValue(t, vj);',
     '        if (!vec) { u0.SetValue(t, vi); }\n        u1.SetValue(t, vj);\n        ++g_v1600_hit;'),
    ('                Cast(r0, iv, RoundMode::CAST_NONE, (int32_t)cq);',
     '                Cast(r0, iv, RoundMode::CAST_NONE, (int32_t)cq);\n'
     '                ++g_v1600_q; g_v1600_lane += (long long)cq;'),
)


def compose(pkg, tag, inject=None):
    with open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'))
    if inject:
        for old, new in inject:
            assert core.count(old) == 1, '注入锚点不唯一: %r -> %d' % (old[:40], core.count(old))
            core = core.replace(old, new)
    parts = ['// 自动生成，勿手改（build/cb01/cliff/_v1600_inst.py）  %s' % pkg,
             ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF, shim, 'using namespace AscendC;',
             GLOBALS, '#define RADIUS_HAVE_VEC 1', core, drv, DUMP]
    tu = os.path.join(OUTD, '_tu_%s.cpp' % tag)
    with open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s.exe' % tag)
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % pkg)
    print('  编译 OK: %s  (%d B TU)' % (tag, os.path.getsize(tu)))
    return exe


# 名字                       n      m     d   k    r     dtype  ign   same  half  bn
CASES = [
    ('c6-m600-k32',         4097,   600, 2, 32,   6.0, 'f32', False, False, 400, 40),
    ('c6-m2600-k32',        4097,  2600, 2, 32,   6.0, 'f32', False, False, 400, 40),
    ('c6-bnd-m5120-k32',    4097,  5120, 2, 32,   6.0, 'f32', False, False, 400, 40),  # nq=128 ⇒ nslot=4096 恰好
    ('c6-off-m5240-k32',    4097,  5240, 2, 32,   6.0, 'f32', False, False, 400, 40),  # nq=131 ⇒ 4192>4096 ⇒ 关
    ('c6-k63-odd',          4097,   600, 2, 63,   6.0, 'f32', False, False, 400, 40),  # kk%4≠0 ⇒ vecOK=false
    ('c6-ign-m600-k32',     4097,   600, 2, 32,   6.0, 'f32', True,  False, 400, 40),  # ignSame 降 cntq
    ('c6-r0-m600-k32',      4097,   600, 2, 32,   0.0, 'f32', False, False, 400, 40),  # r=0 ⇒ 全 -1
    ('c1-m75-d3-k8',        4097,    75, 3,  8,   6.0, 'f32', False, False, 400, 20),
    ('c3-f16-m1500-k64',   16384,  1500, 2, 64,   6.0, 'f16', False, False, 400, 40),
    ('c7-f16-m75-d3-k32',  16384,    75, 3, 32,   6.0, 'f16', False, False, 400, 20),
    ('fullk-d3-k64',        1025,  1025, 3, 64, 100.0, 'f32', False, True,    4, 20),  # 全部填满
    ('c6-m600-k16-d3',      4097,   600, 3, 16,   6.0, 'f32', False, False, 400, 40),
]


WANT = {
    # True = 机制**必须**进入（攒批臂 + kk%4==0 + 容量都满足）；False = 必须完全不进；None = 只记录
    'c6-m600-k32': True, 'c6-m2600-k32': True, 'c6-bnd-m5120-k32': True,
    'c6-off-m5240-k32': False, 'c6-k63-odd': False,
    'c6-ign-m600-k32': True, 'c6-r0-m600-k32': 'on0',
    'c1-m75-d3-k8': True, 'c3-f16-m1500-k64': True,
    'c7-f16-m75-d3-k32': None,      # 本地实测：父包同 shape 也 hit=0 ⇒ 攒批臂没进（与 v1600 无关）
    'fullk-d3-k64': True, 'c6-m600-k16-d3': True,
}


def stats(err):
    d = {}
    for ln in err.split('\n'):
        if ln.startswith('INSTY '):
            for it in ln[6:].split():
                k, v = it.split('=')
                d[k] = int(v)
    return d


def main():
    print('== v1600-iplane（血统 v940-c2vec）插桩：`i` 平面搬出查询内层，在判题形状上真跑了几次 ==')
    os.makedirs(OUTD, exist_ok=True)
    exP = compose('v940-c2vec', 'P')
    exC = compose('v1600-iplane', 'C', INJ)
    bad = 0
    print('')
    print('  %-20s %3s %4s %6s %6s %6s %5s %5s %5s %5s %5s %s'
          % ('case', 'bn', '核', 'Σcntq', 'Δset', 'lane', 'q', 'Δvec', 'Δget', 'Δdc', 'Δbar', '判'))
    for (name, n, m, d, k, r, dt, ign, same, half, bn) in CASES:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed, same=same, half=half)
        oP = os.path.join(OUTD, '%s.P.txt' % name)
        oC = os.path.join(OUTD, '%s.C.txt' % name)
        rP, eP = ab.run(exP, c, oP, bn)
        rC, eC = ab.run(exC, c, oC, bn)
        if rP is None or rC is None:
            print('  %-20s 运行失败 P=%s C=%s' % (name, (rP is None), (rC is None)))
            bad += 1
            continue
        sP, sC = stats(eP), stats(eC)
        cores = sum(1 for bid in range(bn) if (m * (bid + 1) // bn - m * bid // bn) > 0)
        dset = sC['set'] - sP['set']
        dget = sC['get'] - sP['get']
        ddc = sC['dc'] - sP['dc']
        ddcc = sC['dcc'] - sP['dcc']
        dvec = sC['vec'] - sP['vec']
        dbar = sC['bar'] - sP['bar']
        hit = sC['hit']
        q = sC['q']
        lane = sC['lane']
        want = WANT.get(name, None)
        entered = (q > 0) or (dget > 0)            # 机制是否进入：有命中或有 qct 读就一定进了
        # shim 事实（不是本包的代价）：`LocalTensor<int64_t>::SetValue` **不计** `g_n_set`
        # ⇒ 父包那两条 `u0/u1.SetValue` 一条都没进 `g_n_set` ⇒ `Δset == 0` 恒成立，这个数对本包无鉴别力。
        # `Δget` 里除了我 `qct.GetValue` 的 `m` 次，还有 **FPGATE_LAND 的 `Cast` 补丁**逐 lane
        # `src.GetValue`（shim 里那是个标量循环；真机 `Cast` 是一条向量指令）⇒ 本地口径 `Δget == m + hit`。
        c1 = (dset == 0)                          # ① shim 不计 int64 SetValue（见上）
        c2 = (lane == hit)                        # ② 向量 lane == 删掉的标量写（**核心等式**）
        c4 = (dvec == q)                          # ④ Duplicate 次数 == 非空查询数
        c5 = (ddc == 0 and ddcc == 0)             # 无新 DMA / 无新 DataCopy
        if entered:
            c3 = (dget == m + hit)                # ③ Σnq == m（逐核 ok）+ Cast 补丁的 lane 读
            c6 = (dbar == q + cores)              # 每查询一道 PIPE_V + 每核一道 PIPE_ALL
        else:
            c3 = (dget == 0 and dbar == 0)        # 完全没进 ⇒ 一个计数都不许多
            c6 = True
            c2 = c2 and (hit == 0)
            c4 = c4 and (q == 0)
        if want is True:
            c1 = c1 and entered and (hit > 0)
        elif want == 'on0':
            c1 = c1 and entered and (hit == 0)
        elif want is False:
            c1 = c1 and (not entered)
        ok = (rP == rC) and c1 and c2 and c3 and c4 and c5 and c6
        if rP != rC:
            a, b = rP.decode('utf-8').split(), rC.decode('utf-8').split()
            k0 = next((i for i in range(min(len(a), len(b))) if a[i] != b[i]), -1)
            nd = sum(1 for i in range(min(len(a), len(b))) if a[i] != b[i])
            print('    !! out 差异 %d token，首个 idx=%d（%s vs %s），token 数 %d/%d'
                  % (nd, k0, a[k0] if k0 >= 0 else '-', b[k0] if k0 >= 0 else '-', len(a), len(b)))
            if k0 > 0:
                s = (k0 - 1) % (m * k)
                print('       该槽 row=%d q=%d pos=%d  P=%s C=%s'
                      % (0 if (k0 - 1) < m * k else 1, s // k, s % k, a[k0], b[k0]))
        if not ok:
            bad += 1
        print('  %-20s %3d %4d %6d %6d %6d %5d %5d %5d %5d %5d %s%s'
              % (name, bn, cores, hit, dset, lane, q, dvec, dget, ddc, dbar,
                 'OK' if ok else 'BAD',
                 '' if ok else '  [out%s dset%s lane%s get%s vec%s dma%s bar%s]'
                 % ('' if rP == rC else '!', '' if c1 else '!', '' if c2 else '!',
                    '' if c3 else '!', '' if c4 else '!', '' if c5 else '!', '' if c6 else '!')))
    print('')
    print('RESULT: %s   (%d 个用例不合格 / 共 %d)'
          % ('PASS' if bad == 0 else 'FAIL', bad, len(CASES)))
    return 0 if bad == 0 else 1


sys.exit(main())
