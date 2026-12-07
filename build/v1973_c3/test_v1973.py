# -*- coding: utf-8 -*-
"""v1973-c3-fastgrid 专项门禁：c3 专用新臂的 `bn=40` 语义 + 机制插桩。

为什么必须另建（AGENTS §9-⑳）：
  常设五门全部跑 `bn=1`（`GetBlockNum()==1` ⇒ 单核拿全部 m 条查询）。而本包新臂的
  闸里带 `nq <= F2_QMD(32)`、窗口 `sbase/nslot` 与「每核查询数」强相关 ⇒ **判题拓扑
  （`blockDim=40`）下的行为五门完全没覆盖**。本脚本按 `q0 = m*bid/40` 逐核跑，并打印
  每核的插桩计数（`ent` = 本核是否进了新臂、`u` = (查询,块) 单位数、`tk` = 物化槽数、
  `dset` = 本核 `SetValue` 次数 —— 新臂的目的就是把 `dset` 打下去）。

三门：① 每一核 `A(标量链) == B(向量链)` 逐字节；② `Σ(q1-q0) == m` 且每核 `ent ∈ {0,1}`；
      ③ 抽查列 B 输出对 `tools/radius_ref.py --diff` 的朴素 golden。

用法: python -X utf8 -B build/v1973_c3/test_v1973.py
"""
import importlib.util
import io
import os
import subprocess
import sys
import time
import zlib

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
PKG = 'v1973-c3-fastgrid'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
ABPY = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')
DRV = os.path.join(ROOT, 'build', 'research', '2dtile', 'drv.cpp')
REFPY = os.path.join(ROOT, 'tools', 'radius_ref.py')
OUTD = os.path.join(HERE, '_out')
os.makedirs(OUTD, exist_ok=True)

spec = importlib.util.spec_from_file_location('ab2dt', ABPY)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
ab.CASE = os.path.join(OUTD, '_case.txt')
_s2 = importlib.util.spec_from_file_location('radius_ref', REFPY)
REF = importlib.util.module_from_spec(_s2)
_s2.loader.exec_module(REF)
DUMP_CORE = '--dump-core' in sys.argv

BN = 40
# `cloud` 的格点：坐标 = 整数[-half,half] * 0.5 ⇒ 面积 A = half²（云均匀，与扫描序无关）。
#   ⇒ 每查询命中数 h = n·π·r²/A（half=400 ⇒ h = 0.322·r² @ n=16384），每块命中数 ≈ h/8。
# 名字                 n       m     k    r      half  dtype ign same   说明
CASES = [
    ('c3-k64-h73',    16384,   768, 64, 15.06, 400, 'f16', 0, 0),  # ★ 判题 c3 主形（K=64, m=768）：h≈73 ⇒ 第 7 块才填满
    ('c3-k64-m1210',  16384,  1210, 64, 15.06, 400, 'f16', 0, 0),  # ★ 每核 31 条查询（F2_QMD=32 边界，c3_hunt 的另一 m 假设）
    ('c3-k64-h30',    16384,   768, 64,  9.66, 400, 'f16', 0, 0),  # h≈30 ≪ k=64 ⇒ 永远填不满、8 块全扫、行有 -1 尾
    ('c3-h73-k32',    16384,   768, 32, 15.06, 400, 'f16', 0, 0),  # k=32 假设下同一密度（第 4 块填满）
    ('c3-h22-k32',    16384,   768, 32,  8.27, 400, 'f16', 0, 0),  # h≈22 ⇒ 扫满 8 块才填满（跨块累积）
    ('c3-h6-k32',     16384,   768, 32,  4.32, 400, 'f16', 0, 0),  # h≈6 ≪ k ⇒ 永远填不满、行全是 -1 尾
    ('c3-h200-k32',   16384,   768, 32, 24.93, 400, 'f16', 0, 0),  # h≈200 ⇒ 第 2 块填满
    ('c3-h73-m1023',  16384,  1023, 32, 15.06, 400, 'f16', 0, 0),  # 每核 26 条查询（QMD 边界）
    ('c3-n20000-k16', 20000,   512, 16, 15.06, 400, 'f16', 0, 0),  # 10 块，末块不整
    ('gate-ign',      16384,   240, 64, 15.06, 400, 'f16', 1, 0),  # ignSame ⇒ 新臂必须 **不** 触发
    ('gate-k72',      16384,   768, 72, 15.06, 400, 'f16', 0, 0),  # k>64 ⇒ 闸 7 必须拒绝（fail-closed）
]
GOLDEN_CASES = ('c3-k64-h73', 'c3-k64-h30', 'c3-h22-k32')


def _read(p):
    with io.open(p, encoding='utf-8') as f:
        return f.read()


def patched_drv():
    """在冻结的 drv.cpp 上打补丁（只写新文件，不改冻结区）：

    ① 每核抓一次计数器快照 ⇒ `PCORE` 行（AGENTS §9-⑳）；
    ② `o0/o1` 抬到 32 B 对齐 —— 真机 host 就是这么给的（v1942/v1962 的血泪坑：`o0` 32 B/64 B
       不对齐 ⇒ `DataCopyPad`/向量写直接 `ACL error 507035`），本臂的闸 16/17 也按这个契约拒收。
       本地 shim 不模拟「32 B 落盘粒度」，所以这条对齐只能由驱动侧提供。
    """
    src = _read(DRV)
    old_alloc = '    std::vector<int64_t> big((size_t)(2 * E + 2 * PAD), 424242);'
    assert src.count(old_alloc) == 1, 'drv.cpp 结构与预期不符（big 分配）'
    new_alloc = (
        '    std::vector<int64_t> bigv((size_t)(2 * E + 2 * PAD) + 8, 424242);\n'
        '    int64_t *bigp = bigv.data();\n'
        '    while ((((uintptr_t)bigp) & 31u) != 0u) { ++bigp; }   // 对齐到 32 B（同真机 host）\n'
        '    int64_t *const big = bigp;'
    )
    src = src.replace(old_alloc, new_alloc, 1)
    old_o0 = '__gm__ int64_t *o0 = big.data() + PAD;'
    assert src.count(old_o0) == 1, 'drv.cpp 结构与预期不符（o0 基址）'
    src = src.replace(old_o0, '__gm__ int64_t *o0 = big + PAD;', 1)
    needle = '        RadiusRunRange<DD, FP16>(a);'
    assert src.count(needle) == 1, 'drv.cpp 结构与预期不符'
    snap = (
        '#ifdef PCORE\n'
        '        const long long s_s[3] = {(long long)AscendC::g_n_set, (long long)AscendC::g_n_vec,\n'
        '                                  (long long)AscendC::g_n_get};\n'
        '        const long long s_f[3] = {(long long)g_f2_enter, (long long)g_f2_units,\n'
        '                                  (long long)g_f2_take};\n'
        '        g_f2_gate = -1;\n'
        '#endif\n'
    )
    post = (
        '#ifdef PCORE\n'
        '        fprintf(stderr, "PCORE bid=%lld q0=%lld q1=%lld nq=%lld ent=%lld u=%lld tk=%lld"\n'
        '                        " gate=%lld dset=%lld dvec=%lld dget=%lld\\n",\n'
        '                (long long)bid, (long long)a.q0, (long long)a.q1, (long long)(a.q1 - a.q0),\n'
        '                (long long)(g_f2_enter - s_f[0]), (long long)(g_f2_units - s_f[1]),\n'
        '                (long long)(g_f2_take - s_f[2]), (long long)g_f2_gate,\n'
        '                (long long)(AscendC::g_n_set - s_s[0]), (long long)(AscendC::g_n_vec - s_s[1]),\n'
        '                (long long)(AscendC::g_n_get - s_s[2]));\n'
        '#endif\n'
    )
    return src.replace(needle, snap + needle + '\n' + post, 1)


def compose(vec, tag, drv):
    shim = _read(ab.SHIM)
    core = ab.SIM.extract_core(KERNEL)
    parts = [
        '// 自动生成，勿手改（build/v1973_c3/test_v1973.py）  %s  %s  bn=%d' % (PKG, tag, BN),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1' if vec else '// A 列：标量链（不给 RADIUS_HAVE_VEC）',
        '#define RADIUS_FAST2D_COUNT 1',   # 本地插桩（判题机没有这两个宏）
        '#define PCORE 1',
        core, drv,
    ]
    tu = os.path.join(OUTD, '_tu_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s.exe' % tag)
    t0 = time.time()
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % tag)
    print('  编译 OK: %s  (%.1f s)' % (tag, time.time() - t0))
    return exe


def parse_pcore(err):
    rows = []
    for ln in err.split('\n'):
        if not ln.startswith('PCORE '):
            continue
        d = {}
        for it in ln[len('PCORE '):].split():
            k, v = it.split('=')
            d[k] = int(v)
        rows.append(d)
    return rows


def hits_per_query(case):
    """朴素统计每查询真实命中数（截断前）——只用来报密度，不做断言（边界会随 dtype 抖）。"""
    import numpy as np
    x = np.asarray(case.x, dtype=np.float32)
    y = np.asarray(case.y, dtype=np.float32)
    r2 = np.float32(case.r) * np.float32(case.r)
    out = np.zeros(y.shape[0], dtype=np.int64)
    step = 128
    for s in range(0, y.shape[0], step):
        dy = y[s:s + step, None, :] - x[None, :, :]
        d2 = (dy * dy).sum(axis=2)
        out[s:s + step] = (d2 <= r2).sum(axis=1)
    return out


def _wrm(err):
    """`GATE A_calls=` = 逐命中写回次数（shim 的 `g_wrm_calls[0]`，每次命中 +1）。"""
    for ln in err.split('\n'):
        if ln.startswith('GATE '):
            for it in ln[len('GATE '):].split():
                if it.startswith('A_calls='):
                    return int(it.split('=')[1])
    return -1


def golden_check(got_path):
    """对 `tools/radius_ref.py` 的朴素 golden 逐格比：命中的那一格名 + 是否 0 差异。

    先算判题口径最常用的那几格（`full-none-global-scan` 优先），一旦逐位相等就停 ⇒ 每个用例
    只花一次 golden 的计算量（`--diff` 会把 30+ 格全算一遍，太慢）。
    """
    import numpy as np
    case = REF.load_case(ab.CASE)
    got = REF.load_out(got_path)
    order = sorted(REF.MATRIX, key=lambda c: 0 if 'global-scan' in c['name'] else 1)
    for c in order:
        want = REF.golden(case, c)
        if want.shape == got.shape and np.array_equal(want, got):
            return '  golden=%s(0)' % c['name'], False
    best = None
    for c in order[:3]:
        want = REF.golden(case, c)
        if want.shape != got.shape:
            continue
        n = int(np.count_nonzero(want != got))
        if best is None or n < best[1]:
            best = (c['name'], n)
    if best is None:
        return '  golden 形状不符 ✗', True
    return '  golden best=%s(%d) ✗' % best, True


def main():
    t_all = time.time()
    print('== v1973 c3 专项门禁 · 判题拓扑 bn=%d · %d 个用例 ==' % (BN, len(CASES)))
    drv = patched_drv()
    exA = compose(False, 'A', drv)
    exB = compose(True, 'B', drv)
    bad = 0
    for (name, n, m, k, r, half, dt, ign, same) in CASES:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = ab.case_of(name, n, m, 2, k, r, ign=bool(ign), dtype=dt, seed=seed,
                            same=bool(same), half=half)
        oA = os.path.join(OUTD, '%s.A.txt' % name)
        oB = os.path.join(OUTD, '%s.B.txt' % name)
        t0 = time.time()
        rA, eA = ab.run(exA, c, oA, BN)
        rB, eB = ab.run(exB, c, oB, BN)
        dt_s = time.time() - t0
        if rA is None or rB is None:
            print('  %-16s 运行失败 A=%s B=%s' % (name, eA[-160:], eB[-160:]))
            bad += 1
            continue
        pc = parse_pcore(eB)
        pcA = parse_pcore(eA)
        nq_sum = sum(x['nq'] for x in pc)
        ent = sum(x['ent'] for x in pc)
        units = sum(x['u'] for x in pc)
        take = sum(x['tk'] for x in pc)
        dset = sum(x['dset'] for x in pc)
        dvec = sum(x['dvec'] for x in pc)
        setA = _wrm(eA)
        vecA = _wrm(eB)
        gates = sorted(set(x['gate'] for x in pc))
        expect_fire = (kk_ok(k) and n >= 2048 and not ign and ((m + BN - 1) // BN) <= 32)
        notes = []
        if pc and nq_sum != m:
            notes.append('Σnq=%d != m=%d' % (nq_sum, m))
        if len(pc) != BN:
            notes.append('只跑了 %d/%d 核' % (len(pc), BN))
        if expect_fire and ent != len(pc):
            notes.append('新臂该触发但只 %d/%d 核触发' % (ent, len(pc)))
        if (not expect_fire) and ent != 0:
            notes.append('闸失效：新臂触发 %d 核' % ent)
        ok = (rA == rB)
        if not ok:
            bad += 1
            idx = next((t for t in range(min(len(rA), len(rB))) if rA[t] != rB[t]), -1)
            notes.append('A!=B @ %d' % idx)
        if notes:
            bad += 1
        gtxt = ''
        case = REF.load_case(ab.CASE)
        h = hits_per_query(case)
        nfill = sum(int(min(int(z), k)) for z in h)
        outA = REF.load_out(oA)
        got_fill = int((outA[1] != -1).sum())
        hstat = ' h=%.1f/max%d 填槽 A=%d 理论=%d' % (h.mean(), h.max(), got_fill, nfill)
        if abs(got_fill - nfill) > 2:
            notes.append('A 填槽数与几何不符 %d vs %d' % (got_fill, nfill))
            bad += 1
        if name in GOLDEN_CASES:
            gtxt, gbad = golden_check(oB)
            if gbad:
                bad += 1
        print('  %-16s %s  核%d/%d 触发%d u=%d tk=%d gate=%s | vec A→B %d→%d %s %.1fs%s%s'
              % (name, 'A==B' if ok else 'DIFF', len(pc), BN, ent, units, take, gates,
                 sum(x['dvec'] for x in pcA), dvec, hstat, dt_s,
                 ('' if not notes else '  ⚠ ' + '; '.join(notes)), gtxt))
        if DUMP_CORE and name == CASES[0][0]:
            for x in pc:
                print('      core %2d  q0=%4d q1=%4d nq=%3d ent=%d u=%3d tk=%4d set=%5d vec=%4d'
                      % (x['bid'], x['q0'], x['q1'], x['nq'], x['ent'], x['u'], x['tk'],
                         x['dset'], x['dvec']))
    print('')
    print('RESULT: %s   (%d 处不合格 / 共 %d 用例)  总耗时 %.1f s'
          % ('PASS' if bad == 0 else 'FAIL', bad, len(CASES), time.time() - t_all))
    return 0 if bad == 0 else 1


def kk_ok(k):
    return 8 <= k <= 64 and (k % 8) == 0


sys.exit(main())
