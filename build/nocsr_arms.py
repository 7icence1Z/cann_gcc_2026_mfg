# -*- coding: utf-8 -*-
"""nocsr_arms.py —— `v2469-nocsr` 的**臂归属普查**（新建脚本，不改既有脚本）。

判题要报三件事：① 走的是哪条臂；② `bn=40` 逐核 `ok`；③ `Σnq == m`。
套件只印 `csr=`（CSR 臂），其余臂无计数 ⇒ 本脚本往**五个臂的入口**各注入一个计数器
（调用次数 + Σ(qs1-qs0)），跑同一批用例后打印。臂互相串行 try/return ⇒ 若某臂
`nq` 之和 == m 且其它臂为 0，即该臂对全部查询放行。

用法：python -X utf8 -B build/nocsr_arms.py [<包名> ...]
"""
import os
import sys
import zlib

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'v2202_suite'))
import run_suite as RS      # noqa: E402

EXTRA_DECL = (
    'static long long g_ar[8]  = {0, 0, 0, 0, 0, 0, 0, 0};\n'
    'static long long g_arq[8] = {0, 0, 0, 0, 0, 0, 0, 0};\n'
    'static long long g_t4ok = 0;\n'
    'static long long g_t4no = 0;\n'
)

# (短名, 注入锚点, 臂序号, 最少出现次数)
ARMS = [
    ('gs',  '    const bool segGate = ((qs1 - qs0) * a.k > (int64_t)4096);', 0, 1, True),
    ('t4',  '        const int64_t NB = (int64_t)GrdChunk<DD>::NB;   // 2048', 1, 1, True),
    ('qc',  '    const int64_t slots=a.m*a.k;', 2, 1, True),
    ('ub',  '    if constexpr (DD != 2 || FP16) { return false; } else {', 3, 1, True),
    # `RadiusGlobalCSR` 的签名是 `(a, syncAll)`，无 qs0/qs1 ⇒ 只数调用次数
    ('csr', '    if (a.bid < 0 || a.bid >= 40) { return false; }', 4, 1, False),
]

EXTRA_DUMP = (
    '    fprintf(stderr, "SORT gs=%lld gsq=%lld t4=%lld t4q=%lld qc=%lld qcq=%lld '
    'ub=%lld ubq=%lld csr=%lld csrq=%lld t4ok=%lld t4no=%lld\\n",\n'
    '        g_ar[0], g_arq[0], g_ar[1], g_arq[1], g_ar[2], g_arq[2],\n'
    '        g_ar[3], g_arq[3], g_ar[4], g_arq[4], g_t4ok, g_t4no);\n'
)

# 判题 c4 形状（题面：r=1.0、max_num_neighbors=32、ignore_same_index=False）+ 套件里能进 CSR 的两条
EXTRA = [
    ('c4judge-n15350-m7585', 15350, 7585, 2, 32, 1.0, 'f32', 0, False, 400, 1, 1, (40,)),
    ('c4judge-n15350-m1600', 15350, 1600, 2, 32, 1.0, 'f32', 0, False, 400, 1, 1, (40,)),
    ('c4judge-n24576-m7585', 24576, 7585, 2, 32, 1.0, 'f32', 0, False, 400, 1, 1, (40,)),
    ('c4judge-n65536-m7585', 65536, 7585, 2, 32, 1.0, 'f32', 0, False, 400, 1, 1, (40,)),
]
PICK = ('csr-c4-d2k64-f32', 'csr-k32-d2-f32', 'csr-c6-k12-n8k')
KEYS = ('gs', 'gsq', 't4', 't4q', 'qc', 'qcq', 'ub', 'ubq', 'csr', 'csrq', 't4ok', 't4no')


def patch(pkg):
    src = open(os.path.join(RS.ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'),
               encoding='utf-8').read()
    inj = []
    for name, anchor, idx, need, hasq in ARMS:
        cnt = src.count(anchor)
        assert cnt >= need, 'anchor for %s not found (%d)' % (name, cnt)
        repl = (anchor + '\n'
                '    __atomic_fetch_add(&g_ar[%d], 1, __ATOMIC_RELAXED);' % idx)
        if hasq:
            repl += ('\n    __atomic_fetch_add(&g_arq[%d], (long long)(qs1 - qs0), '
                     '__ATOMIC_RELAXED);' % idx)
        inj.append((anchor, repl))
    RS.DECL = RS.DECL + EXTRA_DECL
    RS.INJ = list(RS.INJ) + inj
    i = RS.DUMP.rindex('} } g_v2202_dump; }')
    RS.DUMP = RS.DUMP[:i] + EXTRA_DUMP + RS.DUMP[i:]


def patch_driver(mode='runrange'):
    """把套件驱动里那句**直接调 `RadiusGlobalCSR` 模板**换掉。

    原因：`run_suite.py` 的 `bn==40` 分支**绕过 `KernelRadius::Process`**、直接实例化 CSR 臂
    （L149），所以 host 侧 `csr_shaped` 的改动在本地不可见（`csr` 恒 40）。

    mode='runrange'：换成 `RadiusRunRange<DD,FP16,false,false>`，即 `Process` 在 `USE_CSR=0`
                     时走的那条真实路由（QueryCells → UbDirect → Tile4Scan → …）。
    mode='t4'      ：直接调 `RadiusTile4Scan<DD,false>`，只看它对形状放不放行（`t4ok/t4no`）。
    """
    out, hit = [], 0
    src_line = 'const bool r = RadiusGlobalCSR<DD, FP16>(av[(size_t)bid], V2202Sync{&bar});'
    for anchor, repl in RS.DRVFIX:
        new = repl
        if src_line in new:
            if mode == 't4':
                rep = ('const bool r = RadiusTile4Scan<DD, false>(av[(size_t)bid], '
                       'av[(size_t)bid].q0, av[(size_t)bid].q1, 0L, 0x7FFFFFFFFFFFFFFFLL, '
                       '0L, 0x7FFFFFFFFFFFFFFFLL);\n'
                       '                    __atomic_fetch_add(r ? &g_t4ok : &g_t4no, 1, '
                       '__ATOMIC_RELAXED);   // [nocsr_arms] Tile4Scan 放行计数')
            else:
                rep = ('RadiusRunRange<DD, FP16, false, false>(av[(size_t)bid], av[(size_t)bid].q0, '
                       'av[(size_t)bid].q1, 0, 0x7FFFFFFFFFFFFFFFLL, 0, 0x7FFFFFFFFFFFFFFFLL);\n'
                       '                    const bool r = true;   // [nocsr_arms] USE_CSR=0 的真机路由')
            new = new.replace(src_line, rep)
            hit += 1
        out.append((anchor, new))
    assert hit == 1, 'driver CSR call not found (%d)' % hit
    RS.DRVFIX = out


def main(argv):
    mode = 'runrange'
    pkgs = [a for a in argv[1:] if not a.startswith('--')]
    if '--t4' in argv:
        mode = 't4'
    pkgs = pkgs or ['v2469-nocsr']
    os.makedirs(RS.OUTD, exist_ok=True)
    for pkg in pkgs:
        patch_driver(mode)
        patch(pkg)
        exe, sec = RS.build_exe(pkg, '_arms')
        print('=' * 130)
        print('[arms] %s   编译 %.2f s   （gs=GridScan t4=Tile4Scan qc=QueryCells ub=UbDirect csr=GlobalCSR）' % (pkg, sec))
        print('%-24s b%-3s %-5s ' % ('case', 'n', 'res') + ' '.join('%-6s' % k for k in KEYS) + ' Σnq')
        for spec in list(RS.CASES) + EXTRA:
            name, n, m, d, k, r, dt, ign, same, hf, bx, by, bns = spec
            if name not in PICK and spec not in EXTRA:
                continue
            case = RS.ab.case_of(name, n, m, d, k, r, ign=bool(ign), dtype=dt,
                                 seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                                 nohit=False, same=same, bx=bx, by=by, half=hf)
            c = case[1]
            for bn in bns:
                out = os.path.join(RS.OUTD, '%s_%s_b%d_arms.txt' % (pkg, name, bn))
                raw, err = RS.ab.run(exe, c, out, bn)
                if raw is None:
                    print('%-24s b%-3d CRASH  %s' % (name, bn, (err or '')[-160:]))
                    continue
                ok, msg, det = RS.cmp_gold(raw, c)
                st = RS.parse_all(err)
                tot = sum(int(st.get('t4q', 0) or 0) for _ in (0,))
                print('%-24s b%-3d %-5s ' % (name, bn, 'PASS' if ok else 'FAIL')
                      + ' '.join('%-6s' % st.get(k, '-') for k in KEYS)
                      + ' t4q=%s/csrq=%s/m=%d' % (st.get('t4q', '-'), st.get('csrq', '-'), m))
        print()
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
