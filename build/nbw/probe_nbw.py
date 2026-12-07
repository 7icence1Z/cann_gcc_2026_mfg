# -*- coding: utf-8 -*-
r"""c6 档 / 4096 档 / 攒批写回 的分支活跃性探针（v900-nbw）。

## 为什么必须单独做（AGENTS §8.5、纪律 5）
`_suite_vec` 的 A==B 只证**语义**，`_golden_cmp` 的 8 个 cells 形状**进不了 c6 的网格臂分支**
（它们 `m>=512` 且 `armWorth>0` ⇒ 走 cells 臂，NB 那行代码根本不执行）。
⇒ 要证"我改的那条分支真的跑了 / 攒批真的回来了"，只能把桩的计数器打出来看。

## 三个包 / 四个用例，各自要看什么
计数器来自桩（`build/research/2dtile/drv.cpp` 的 STAT/ST3 行）：
    `set`  = 标量 UB 写（`LocalTensor::SetValue`）次数 ⇒ **攒批槽写 2 次/槽**；标量 GM 存不进此计数
    `gath` = `Gather` 调用次数（块内解交错，DD=2 每块 2 次）⇒ 直接反映**块访问次数**
    `gmsk` = `GatherMask` 调用次数（每查询每块 1~多次）
    `dc`   = GM->UB 元素数（应与块数无关）
判据（先写死，再看数）：
  ① 用例 1/2（`m*k > 1000` ⇒ 4096 档，`nslot = m*k <= 4096`）：
     v870 走 NB=512 + 攒批；v881 走 NB=4096 + **攒批被 wOK 关掉**（`set` 掉到只剩造表量）；
     v900 走 NB=4096 + 攒批**回来**（`set` 与 v870 同量级，`gath` 降到 v870 的 1/8 量级）。
  ② 用例 3（`m*k <= 1000`）是对照：三包的 `NB` 都是 512 ⇒ 计数器应**逐项相同**。
  ③ 用例 4（`nslot = m*k = 4800 > 4096`）是**上限边界**：攒批在 v900 里也关
     ⇒ 它诚实地说明"v900 只救 `nslot<=4096` 的格子"。
  ④ 跨包落盘字节必须相同（`_golden_cmp` 没覆盖网格臂的 c6 形状）。

用法： python -X utf8 -B build\nbw\probe_nbw.py [v870-slim-mech v881-nb4k v900-nbw]
"""
import importlib.util
import io
import os
import subprocess
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

OUTD = os.path.join(HERE, 'probe')          # 自己的目录；**不碰** build/research/2dtile/_suite
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

PKGS = ['v870-slim-mech', 'v881-nb4k', 'v900-nbw']
CASES = [
    # name                    n      m   d   k    r    dt      说明
    ('c6like-n4097-m33-k32',  4097,  33, 2,  32,  6.0, 'f32'),  # m*k 1056 -> 4096 档, nslot 1056
    ('c6like-n16385-m33-k32', 16385, 33, 2,  32,  6.0, 'f32'),  # 同上, 块数 33->5
    ('control-n4097-m33-k16', 4097,  33, 2,  16,  6.0, 'f32'),  # m*k 528 -> 不进档, 三包同为 512
    ('bound-n9000-m300-k16',  9000, 300, 2,  16,  6.0, 'f32'),  # m*k 4800 -> 进档但 nslot>4096
    # c3 同类（D=2 / fp16 / k>=64）：v870 走 2048、v881 与 v900 走 4096。
    #   判据：v900 与 v881 的**每一项计数器都必须相同**（oIX 回收只挪地址、不改 wOK）
    #   ⇒ v881 那一发量到的 c3 −4.2% 可以逐字搬到 v900。
    ('c3like-n16385-m33-k64', 16385, 33, 2,  64,  6.0, 'f16'),
]
KEYS = ('gath', 'gmsk', 'set', 'dc', 'vec', 'bar', 'nb', 'wOK', 'bs', 'nslot', 'g')

# 探针注入（**只插进 build/nbw/probe 生成的 TU，绝不碰包里的源文件**）：
#   ① `wOK`/`NB` 算完处打一行真值 —— 这是"攒批到底开没开"的直接读数，不用再靠计数器反推；
#   ② 两个臂各打一次计数 —— `pb` = 走了攒批铺底的分块数，`ps` = 走了逐槽标量收尾的分块数。
INJ_W = """    const bool wOK = (wEnd <= (188u * 1024u));"""
INJ_W_NEW = INJ_W + """
    fprintf(stderr, "ST8 nb=%lld perCore=%lld n=%lld kk=%lld ubEnd=%lld wEnd=%lld wOK=%d\\n",
            (long long)NB, (long long)((qs1 - qs0) * a.k), (long long)a.n, (long long)a.k,
            (long long)ubEnd, (long long)wEnd, (int)wOK);"""
INJ_B = """        if (bs) {"""
INJ_B_NEW = """        ++g_pb;
        if (bs) {"""
INJ_S = """        if (!bs) {"""
INJ_S_NEW = """        ++g_ps;
        if (!bs) {"""
INJ_BS = """        bool bs = wOK && (nslot <= (int64_t)WSLOT) && (a0 <= sbase) && (b0 >= sbase + nslot) &&
                  (a1 <= sbase) && (b1 >= sbase + nslot) && (((sbase * 8) & 31) == 0) &&
                  (((nslot * 8) & 31) == 0) &&
                  ((reinterpret_cast<uint64_t>(a.o0) & 31u) == 0);"""
INJ_BS_NEW = INJ_BS + """
        fprintf(stderr, "ST7 bs=%d wOK=%d nslot=%lld WSLOT=%lld g=%d%d%d%d%d%d%d\\n", (int)bs, (int)wOK,
                (long long)nslot, (long long)WSLOT, (int)(nslot <= (int64_t)WSLOT), (int)(a0 <= sbase),
                (int)(b0 >= sbase + nslot), (int)(a1 <= sbase), (int)(b1 >= sbase + nslot),
                (int)(((sbase * 8) & 31) == 0), (int)((reinterpret_cast<uint64_t>(a.o0) & 31u) == 0));"""
GLOB = 'static long long g_pb = 0, g_ps = 0;'


def compose(pkg, tag):
    kernel = os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp')
    assert os.path.isfile(kernel), kernel
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    # 桩的对齐伪影：`big.data() + PAD` 只保证 8 B 对齐，`bs` 的第 7 条守卫要求 `o0` 本身 32 B 对齐
    # ⇒ 原样跑会让**攒批臂几乎永远关着**（第一轮实测就是全体 bs=0）。这里把 o0 顶到 32 B 边界再 +PAD：
    #   只影响本探针 TU；桩的两端 canary 仍在前/后未写区，检查依旧有效（且更严：写区整体后移）。
    OLD_O0 = '    __gm__ int64_t *o0 = big.data() + PAD;'
    NEW_O0 = ('    const unsigned long long _raw = (unsigned long long)(void *)big.data();\n'
              '    const unsigned long long _al  = (_raw + 31ull) & ~31ull;\n'
              '    __gm__ int64_t *o0 = reinterpret_cast<__gm__ int64_t *>(_al) + PAD;')
    assert drv.count(OLD_O0) == 1, 'o0 锚点不唯一'
    drv = drv.replace(OLD_O0, NEW_O0)
    # 桩的 canary / 回读都写死「o0 == big.data()+PAD」；上面对齐后基址偏移了 shift 个元素
    # ⇒ 三处同步改成「相对 o0-PAD」，并把容器多留 32 个元素（否则尾 canary 读出界）。
    CAN = [
        ('    std::vector<int64_t> big((size_t)(2 * E + 2 * PAD), 424242);',
         '    std::vector<int64_t> big((size_t)(2 * E + 2 * PAD + 32), 424242);'),
        ('    for (int64_t t = 0; t < PAD; ++t) {\n'
         '        if (big[(size_t)t] != 424242 || big[(size_t)(2 * E + PAD + t)] != 424242) {',
         '    __gm__ int64_t *_b = o0 - PAD;\n'
         '    for (int64_t t = 0; t < PAD; ++t) {\n'
         '        if (_b[(size_t)t] != 424242 || _b[(size_t)(2 * E + PAD + t)] != 424242) {'),
        ('    for (int64_t t = 0; t < 2 * E; ++t) { out[(size_t)t] = big[(size_t)(PAD + t)]; }',
         '    for (int64_t t = 0; t < 2 * E; ++t) { out[(size_t)t] = _b[(size_t)(PAD + t)]; }'),
    ]
    for old, new in CAN:
        assert drv.count(old) == 1, 'canary 锚点不唯一: %r' % old[:48]
        drv = drv.replace(old, new)
    core = ab.SIM.extract_core(kernel)
    for old, new in ((INJ_W, INJ_W_NEW), (INJ_BS, INJ_BS_NEW), (INJ_B, INJ_B_NEW), (INJ_S, INJ_S_NEW)):
        assert core.count(old) == 1, '注入锚点不唯一: %r (%d)' % (old, core.count(old))
        core = core.replace(old, new)
    # 收尾把 pb/ps 打到 stderr（drv 的 ST3 行之后）
    drv = drv.replace('fprintf(stderr, "ST3 cmp=',
                      'fprintf(stderr, "ST9 pb=%lld ps=%lld\\n", g_pb, g_ps);\n    '
                      'fprintf(stderr, "ST3 cmp=', 1)
    parts = [
        '// 自动生成，勿手改（build/nbw/probe_nbw.py）  %s  %s' % (pkg, tag),
        '#include <cstdio>', GLOB,
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim, 'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1', core, drv,
    ]
    tu = os.path.join(OUTD, '_tu_%s.cpp' % pkg)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s.exe' % pkg)
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % pkg)
    return exe


def stats(err):
    d = {}
    for ln in err.split('\n'):
        for pre in ('STAT ', 'ST2 ', 'ST3 ', 'ST7 ', 'ST8 ', 'ST9 '):
            if ln.startswith(pre):
                for it in ln[len(pre):].split():
                    if '=' in it:
                        k, v = it.split('=')
                        d[k] = v
    return d


def main():
    pkgs = [a for a in sys.argv[1:] if not a.startswith('-')] or PKGS
    exes = {p: compose(p, 'B') for p in pkgs}
    bad = 0
    for (name, n, m, d, k, r, dt) in CASES:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = ab.case_of(name, n, m, d, k, r, ign=False, dtype=dt, seed=seed,
                            same=False, half=400)
        print('== %s  (n=%d m=%d D=%d k=%d %s r=%.1f  m*k=%d)' % (name, n, m, d, k, dt, r, m * k))
        first = None
        firstname = None
        for p in pkgs:
            o = os.path.join(OUTD, '%s.%s.txt' % (p, name))
            rB, eB = ab.run(exes[p], c, o, 1)
            if rB is None:
                print('  %-18s 运行失败 %s' % (p, eB[:160]))
                bad += 1
                continue
            st = stats(eB)
            line = '  %-18s ' % p + ' '.join('%s=%s' % (k2, st.get(k2, '-')) for k2 in KEYS)
            if first is None:
                first, firstname = rB, p
                line += '   | 落盘基准'
            else:
                eq = (rB == first)
                if not eq:
                    bad += 1
                line += '   | 落盘 vs %s: %s' % (firstname, '逐字节相同' if eq else '**不同**')
            print(line)
        print('')
    print('RESULT: %s  (%d 处异常 / %d 用例 x %d 包)'
          % ('PASS' if bad == 0 else 'FAIL', bad, len(CASES), len(pkgs)))
    return 0 if bad == 0 else 1


sys.exit(main())
