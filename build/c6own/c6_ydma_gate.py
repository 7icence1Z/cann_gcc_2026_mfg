# -*- coding: utf-8 -*-
"""v2471-c6ydma 的专用语义门（`_suite_vec` 对 Tile4Scan 零覆盖，原因见 NOTES §3）。

为什么必须另做这一门：
  `build/_suite_vec.py` 编两列 —— A 列不定义 `RADIUS_HAVE_VEC`（逐查询标量链）、
  B 列定义它（向量臂）。本包改的 `RadiusTile4Scan` 只在向量臂里 ⇒ **A 列永远编不到它**；
  而 B 列在 `v2335` 这条血统上**先天编不过**（冻结 shim `build/research/2dtile/shim2dt.h`
  缺 `MrgSortSrcList`/`MrgSort`/`Sort32`，而 `RadiusGlobalCSR`/`RadiusSortGP` 用了它们）——
  基线包跑同一门得到**逐字相同**的报错，所以那不是本包的回归，是这条血统的既定盲点。
  ⇒ 本门改用 `build/v2202_suite/run_suite.py`：它把 `shim_sort.h` 叠在冻结 shim 上补齐排序族、
    伪 UB 改 `thread_local`（40 核各一份），并真跑 `RadiusRunRange`。

本门做四件事：
  1. 与 Python 全量扫 golden **逐字节**比（`RS.cmp_gold`）。
  2. `Σnq == m`（查询覆盖完整）。
  3. 每核 `ok`：`t4`（进入 `RadiusTile4Scan` 的核数）必须 == `bn`。
  4. **新 DMA 真跑了几次**：`ydma` 必须 == `Σ_core ceil((qs1-qs0)/32)`（每段一发），
     证明不是 `ok=0` 回退。基线包跑同一脚本应得 `ydma=0`（对照）。

用法：
  python -B build/c6own/c6_ydma_gate.py v2471-c6ydma
  python -B build/c6own/c6_ydma_gate.py v2335-us4-fma      # 对照：期望 ydma=0
"""
import io
import os
import subprocess
import sys
import time
import zlib

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
import run_suite as RS  # noqa: E402

ab = RS.ab

PKG = sys.argv[1] if len(sys.argv) > 1 else 'v2471-c6ydma'
BN = 40
# 对照模式：基线包里**没有**那条 y-DMA ⇒ 期望 ydma 恒 0（只比语义与 Σnq）
CTRL = (PKG == 'v2335-us4-fma')

# ---- 本门自己的插桩（不改包、不改冻结 shim）----
DECL2 = RS.DECL + (
    'static long long g_ydma = 0;    // 新 y 平面 DMA 发起次数\n'
    'static long long g_t4   = 0;    // 进入 RadiusTile4Scan 的核次数\n'
    'static long long g_qsum = 0;    // 危 nq（每核一次）\n'
)
DUMP2 = RS.DUMP + (
    '\nnamespace { struct CYdmaDump { ~CYdmaDump() {\n'
    '    fprintf(stderr, "YD ydma=%lld t4=%lld qsum=%lld'
    ' G seg=%lld head=%lld box=%lld k32=%lld tail=%lld wend=%lld segloop=%lld\\n",\n'
    '        g_ydma, g_t4, g_qsum,'
    ' g_g_seg, g_g_head, g_g_box, g_g_k32, g_g_tail, g_g_wend, g_g_segloop);\n'
    '} } g_cydma_dump; }\n'
)

ANCH_T4 = 'if (RadiusTile4Scan<DD, false>(a, qs0, qs1, a0, b0, a1, b1)) { return; }'
NEW_T4 = ('__atomic_fetch_add(&g_t4, 1, __ATOMIC_RELAXED);\n'
          '            ' + ANCH_T4)

ANCH_NQ = ('        const int64_t nq = qs1 - qs0;\n'
           '        const int64_t NB = (int64_t)GrdChunk<DD>::NB;   // 2048')
NEW_NQ = ('        const int64_t nq = qs1 - qs0;\n'
          '        __atomic_fetch_add(&g_qsum, (long long)nq, __ATOMIC_RELAXED);\n'
          '        fprintf(stderr, "T4IN n=%lld kk=%lld nq=%lld m=%lld ax=%lld ay=%lld'
          ' ao0=%lld ao1=%lld seg=%lld ign=%lld bx=%lld by=%lld head=%lld n0=%lld\\n",\n'
          '            (long long)n, (long long)kk, (long long)nq, (long long)a.m,\n'
          '            (long long)((unsigned long long)(uintptr_t)a.x & 31u),\n'
          '            (long long)((unsigned long long)(uintptr_t)a.y & 31u),\n'
          '            (long long)((unsigned long long)(uintptr_t)a.o0 & 31u),\n'
          '            (long long)((unsigned long long)(uintptr_t)a.o1 & 31u),\n'
          '            (long long)a.seg, (long long)a.ignSame, (long long)a.bx,\n'
          '            (long long)a.by, (long long)a.head, (long long)a.n0);\n'
          '        const int64_t NB = (int64_t)GrdChunk<DD>::NB;   // 2048')

ANCH_YDMA = 'DataCopyPad(qyd, gy[yqb * DD], ycp, ypd);'
NEW_YDMA = ('__atomic_fetch_add(&g_ydma, 1, __ATOMIC_RELAXED);\n'
            '                ' + ANCH_YDMA)

# ---- 逐门计数：看每例究竟被哪一道 `return false` 挡回去（只在本 TU 里插，不改包）----
# ---- 逐门计数：计数插在 if **主体内**（只统计真正被挡回去的核），看每例被哪一道门退回 ----
BAILS = [
    ('g_g_seg',  'if (a.seg || a.ignSame) { return false; }'),
    ('g_g_head', 'if (a.head != 0 || a.n0 != 0) { return false; }'),
    ('g_g_box',  'if (!(a0 <= sbase && b0 >= sbase + nslot && a1 <= sbase && b1 >= sbase + nslot)) { return false; }'),
    ('g_g_aln',  'if ((reinterpret_cast<uint64_t>(a.x) & 31u) != 0) { return false; }'),
    ('g_g_k32',  'if (kk > 32) { return false; }'),
    ('g_g_tail', 'if (tailCap <= SEQB + 4u * (PST * 4u + MST)) { return false; }'),
    ('g_g_wend', 'if (wEnd > (188u * 1024u)) { return false; }'),
]
LOOP_ANCH = 'for (int64_t qoff = 0; qoff < nq; qoff += qchunk) {'
DECL3 = ('static long long g_g_seg=0,g_g_head=0,g_g_box=0,g_g_aln=0,g_g_k32=0,g_g_tail=0,'
         'g_g_wend=0,g_g_segloop=0;\n')
DECL2 = DECL2 + DECL3


# x/y 在驱动里是 `std::vector<uint8_t>::data()`（**只 16 B 对齐**）⇒ `Tile4Scan` 的
# L1287/L1288 `(uint64_t)a.x & 31 != 0 ⇒ return false` 恒命中 ⇒ 本地 c3/c6 实际走 `GridScan`。
# 本门把 x/y 复制进 32 B 对齐的缓冲，让 Tile4 这条路**真的被执行**（真机 GM 基址恒对齐）。
MYFIX = [(
    '    __gm__ uint8_t *xp = reinterpret_cast<__gm__ uint8_t *>(c.xbuf.data());\n'
    '    __gm__ uint8_t *yp = reinterpret_cast<__gm__ uint8_t *>(c.ybuf.data());',
    '    static std::vector<uint8_t> xalb, yalb;\n'
    '    auto cyalign = [](const std::vector<uint8_t> &s, std::vector<uint8_t> &d)'
    ' -> __gm__ uint8_t * {\n'
    '        d.assign(s.size() + 32u, 0);\n'
    '        const uintptr_t u = (uintptr_t)d.data();\n'
    '        const size_t off = (size_t)(((32u - (uint32_t)(u & 31u)) & 31u));\n'
    '        for (size_t i = 0; i < s.size(); ++i) { d[off + i] = s[i]; }\n'
    '        return reinterpret_cast<__gm__ uint8_t *>(d.data() + off);\n'
    '    };\n'
    '    __gm__ uint8_t *xp = cyalign(c.xbuf, xalb);\n'
    '    __gm__ uint8_t *yp = cyalign(c.ybuf, yalb);')]


def build_exe(pkg):
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = '\n'.join(l for l in f.read().split('\n') if 'shim_fp16.h' not in l)
    for old, new in RS.DRVFIX:
        assert drv.count(old) == 1, 'DRVFIX: %s' % old[:60]
        drv = drv.replace(old, new)
    for old, new in MYFIX:
        assert drv.count(old) == 1, 'MYFIX: %s' % old[:60]
        drv = drv.replace(old, new)
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'))
    for nm, txt in BAILS:
        c = core.count(txt)
        assert c == 1, '门计数锚点 [%s] 命中 %d 次' % (nm, c)
        core = core.replace(txt, txt.replace(
            'return false;',
            '__atomic_fetch_add(&%s, 1, __ATOMIC_RELAXED); return false;' % nm))
    assert core.count(LOOP_ANCH) == 1, '段循环锚点命中 %d 次' % core.count(LOOP_ANCH)
    core = core.replace(LOOP_ANCH,
                        '__atomic_fetch_add(&g_g_segloop, 1, __ATOMIC_RELAXED); ' + LOOP_ANCH)
    for old, new, need in ((ANCH_T4, NEW_T4, 1), (ANCH_NQ, NEW_NQ, 1), (ANCH_YDMA, NEW_YDMA, 0)):
        c = core.count(old)
        if need:
            assert c == need, '插桩锚点命中 %d 次（期望 %d）: %s' % (c, need, old[:70])
            core = core.replace(old, new)
        elif c == 1:
            core = core.replace(old, new)
        elif c != 0:
            raise SystemExit('y-DMA 锚点命中 %d 次' % c)
    parts = [
        '// auto (build/c6own/c6_ydma_gate.py)  pkg=%s' % pkg,
        '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
        DECL2, ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        '#define V2202_SHIM_INLINED 1', RS.SHIMBASE, RS.SHIMTXT,
        'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1',
        core, RS.RUNTIME, drv + DUMP2,
    ]
    tag = '_cydma_' + pkg
    tu = os.path.join(RS.OUTD, '_tu%s.cpp' % tag)
    exe = os.path.join(RS.OUTD, '_%s.exe' % tag)
    os.makedirs(RS.OUTD, exist_ok=True)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    t0 = time.monotonic()
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败')
    return exe, time.monotonic() - t0


# name, n, m, d, k, r, dtype, ign, same
# 全部必须落 `RadiusTile4Scan`：D==2、fp32、bx=by=1（!seg）、k 为 8 的倍数、n ∈ [1024, 4096)
CASES = [
    ('c6-n1960-m15232-k32-f32',   1960, 15232, 2, 32, 6.0, 'f32', 0, False),  # 判题形状
    ('c6-n1960-m800-k32-f32',     1960,   800, 2, 32, 6.0, 'f32', 0, False),
    ('c6-n1024-m800-k32-f32',     1024,   800, 2, 32, 6.0, 'f32', 0, False),  # n 下界（L1274）
    ('c6-n3000-m800-k8-f32',      3000,   800, 2,  8, 6.0, 'f32', 0, False),  # nblk=2
    ('c6-n4095-m800-k16-f32',     4095,   800, 2, 16, 6.0, 'f32', 0, False),  # n 上界
    ('c6-n1960-m800-k32-ign-f32', 1960,   800, 2, 32, 6.0, 'f32', 1, False),  # ignore_same_index
]


def expect_ydma(m: int, bn: int) -> int:
    """每核 nq = qs1-qs0（floor 均分，与 RadiusDivT 同式），每段 32 查询 ⇒ 段数 = ceil(nq/32)。"""
    tot = 0
    for bid in range(bn):
        qs0 = (m * bid) // bn
        qs1 = (m * (bid + 1)) // bn
        nq = qs1 - qs0
        tot += (nq + 31) // 32
    return tot


def main():
    exe, cdt = build_exe(PKG)
    print('=' * 122)
    print('[c6_ydma_gate] %s   bn=%d   编译 %.1f s' % (PKG, BN, cdt))
    print('=' * 122)
    print('%-28s %-4s %-6s %-9s %-6s %-6s %-6s %-8s' %
          ('case', 'br', 'diff', 'qsum/m', 't4/40', 'ydma', 'ydmaExp', 'time'))
    bad = []
    for (name, n, m, d, k, r, dt, ign, same) in CASES:
        c = ab.case_of(name, n, m, d, k, r, ign=bool(ign), dtype=dt,
                       seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                       same=same, bx=1, by=1, half=400)[1]
        out = os.path.join(RS.OUTD, 'cydma_%s_%s.txt' % (PKG, name))
        t0 = time.monotonic()
        raw, err = ab.run(exe, c, out, BN)
        rd = time.monotonic() - t0
        if raw is None:
            print('%-28s b%-3d CRASH %s' % (name, BN, (err or '')[-160:]))
            bad.append((name, 'CRASH'))
            continue
        ok, msg, det = RS.cmp_gold(raw, c)
        st = RS.parse_all(err)
        for ln in (err or '').split('\n'):
            if ln.startswith('YD '):
                for it in ln[3:].split():
                    kv = it.split('=', 1)
                    if len(kv) == 2:
                        try:
                            st[kv[0]] = int(kv[1])
                        except ValueError:
                            pass
        qsum, t4, ydma = st.get('qsum', 0), st.get('t4', 0), st.get('ydma', 0)
        # ign=1 的用例在 `L1277 a.ignSame` 门按设计退回 ⇒ 期望 0 发、40 核全被挡
        exp = 0 if (ign or CTRL) else expect_ydma(m, BN)
        print('%-28s b%-3d %-6s %-9s %-6s %-6d %-6d %5.1f s' % (
            name, BN, 'PASS' if ok else 'FAIL', '%d/%d' % (qsum, m),
            '%d/40' % t4, ydma, exp, rd))
        t4in = [ln for ln in (err or '').split('\n') if ln.startswith('T4IN ')]
        alns = set()
        for ln in t4in:
            d = dict(kv.split('=', 1) for kv in ln.split()[1:] if '=' in kv)
            alns.add((d.get('ax'), d.get('ay'), d.get('ao0')))
        print('     ├ T4IN×%d 对齐(x,y,o0 mod32)=%s' % (len(t4in), sorted(alns)))
        print('     ├ 门: seg=%d head=%d box=%d aln=%d k32=%d tail=%d wend=%d 段循环=%d' % (
            st.get('seg', 0), st.get('head', 0), st.get('box', 0), st.get('aln', 0),
            st.get('k32', 0), st.get('tail', 0), st.get('wend', 0), st.get('segloop', 0)))
        if not ok:
            print('     └ %s %s' % (msg, det))
            bad.append((name, 'DIFF'))
        if qsum != m:
            print('     └ Σnq=%d != m=%d' % (qsum, m))
            bad.append((name, 'QSUM'))
        if t4 != BN:
            print('     └ t4=%d/40（有核没进 Tile4Scan）' % t4)
            bad.append((name, 'T4'))
        if ydma != exp:
            print('     └ ydma=%d != 期望 %d（每段一发）' % (ydma, exp))
            bad.append((name, 'YDMA'))
        if ign and st.get('seg', 0) != BN:
            print('     └ ign 用例应 40 核全在 a.ignSame 门退回，实际 %d' % st.get('seg', 0))
            bad.append((name, 'IGN'))
    print('-' * 122)
    print('结论: %s' % ('全部 PASS' if not bad else 'FAIL %s' % bad))
    print('RESULT: %s' % ('PASS' if not bad else 'FAIL'))


if __name__ == '__main__':
    main()
