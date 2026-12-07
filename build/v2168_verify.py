# -*- coding: utf-8 -*-
"""D=3 / fp16 逐字节父子回归门禁（本地 only — 无 NPU、不提交）。

为什么需要一个新的门禁
----------------------
`build/_suite_vec.py` 对整条 CSR/vec 家族**零编译覆盖**（A 列会去掉 `#define RADIUS_HAVE_VEC 1`，
B 列在 `Sort32/MrgSort/MrgSortSrcList/HardEvent::MTE2_S` 上恒失败），
`build/v2157_verify.py` 的静态检查则绑死在它自己那个包的门上（`kAny` / `RADIUS_TAILPAD` / `kScal`）。
任何动 `DD==3` 点池布局的候选，都需要一个**与包无关**的门禁，只回答两个问题：

  ① 候选包 vs 父包：**逐字节 0 diff**（只该动的那一档动了，其它一档不动）；
  ② 候选包 vs 标量工厂链（`A`）：**逐字节 0 diff**（语义金标）。

复用关系
--------
本脚本**不重写**任何 shim / 驱动 / 探针，直接 import `build/v2157_verify.py`
（它内部再 import `build/v2121_verify.py`），只把它的 `KERNEL` / `OUTD` 指到别处，
然后调它的 `compose()` / `run_one()`。三个 exe 的构成：

  A = 父包内核 + `#undef RADIUS_HAVE_VEC`（单块标量工厂链）      -> 金标
  B = 父包内核 + `RADIUS_HAVE_VEC`（40 线程 CSR 臂，`ch.DRV`）   -> 父包基线
  C = 候选内核 + `RADIUS_HAVE_VEC`                                -> 被测

`ch.DRV` 的块数就是 40（判题机 ms 三格拓扑 `blockDim=40`），不是 `bn=1`。

负对照
------
`--mut` 给父包内核打一处**只影响 `D=3`** 的定点扰动（S4 散点 `pSZ[dst] = vz;` → `vz + 1000.0f;`）。
要求：`D=3` 用例 diff>0、`D=2` 用例 diff==0。若全 0 ⇒ 门禁无灵敏度 ⇒ FAIL。
（这是本仓纪律「负对照必须能让门禁亮」的直接落实；不做负对照的 0-diff 读数不算证据。）

Usage
-----
  python -X utf8 -B build/v2168_verify.py                 # 自检：C = B = 父包
  python -X utf8 -B build/v2168_verify.py --mut           # 负对照
  python -X utf8 -B build/v2168_verify.py --cand v2168-c5-f16xyz
  python -X utf8 -B build/v2168_verify.py --shapes c5     # 只跑 c5 域
"""
import hashlib
import importlib.util
import io
import os
import re
import sys

sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
PARENT = os.environ.get('PARENT', 'v2136-c2-thin-unlock')
OUTD = os.path.join(ROOT, 'build', 'c5_f16xyz', 'out')
os.makedirs(OUTD, exist_ok=True)

K4 = ('op_kernel/radius.cpp', 'op_kernel/radius_tiling.h',
      'op_kernel/tiling_key_radius.h', 'op_host/radius.cpp')

FORBIDDEN = [
    (r'\bPRINTF\s*\(', 'PRINTF'),
    (r'\bgetenv\s*\(', 'getenv'),
    (r'RoundMode::CAST_FLOOR', 'CAST_FLOOR'),
    (r'Muls\s*<\s*int32_t\s*>', 'Muls<int32_t>'),
    (r'Duplicate\s*<\s*int64_t\s*>', 'Duplicate<int64_t>'),
    (r'GetWorkspaceSizes\(1\)\[0\]\s*=\s*[1-9]', 'workspace!=0'),
    (r'\bSelect\s*\(', 'Select('),
]


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


# ---- 复用 v2157 的 compose/run_one（shim、40 线程驱动、探针全不重写）---------------
v57 = load(os.path.join(ROOT, 'build', 'v2157_verify.py'), 'v2157_verify')
v57.OUTD = OUTD
ab, ch = v57.ab, v57.ch


def compose_k(tag, kernel, vec, kpatch=None):
    v57.KERNEL = kernel
    return v57.compose(tag, vec, ch.DRV, kpatch)


def md5(p):
    h = hashlib.md5()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def pkg_dir(name):
    return os.path.join(ROOT, 'ops', 'radius', name)


# ---- 扰动（负对照）：只碰 DD==3 的点 z 散点 -------------------------------------
MUT_OLD = 'pSZ[(uint32_t)dst] = vz;'
MUT_NEW = 'pSZ[(uint32_t)dst] = vz + 1000.0f;'


def mutate(core):
    n = core.count(MUT_OLD)
    if n != 1:
        raise SystemExit('负对照锚点命中 %d 次（必须 1）：%s' % (n, MUT_OLD))
    print('   [MUT] 已注入：%s  ⇒  %s' % (MUT_OLD, MUT_NEW))
    return core.replace(MUT_OLD, MUT_NEW)


# ---- 形状矩阵：D=3∧fp16 是重点，其余是对照 -------------------------------------
C5 = [
    ('c5-n61440-k64',   61440, 5120, 3, 64, 0.100, 1, 0, 1),
    ('c5-n61440-k32',   61440, 5120, 3, 32, 0.100, 1, 0, 1),
    ('c5-n65536-k64',   65536, 5120, 3, 64, 0.100, 1, 0, 1),
    ('c5-n57344-k64',   57344, 5120, 3, 64, 0.100, 1, 0, 1),
    ('c5-n61440-m4096', 61440, 4096, 3, 64, 0.100, 1, 0, 1),
    # 注：`m` 必须撑到 `gO = 8*m*kk >= a0`（c5 的 a0 = 1 639 680 B）才进 CSR 臂。
    #     这正是 `c5-n61440-k32`（m=5120, kk=32 ⇒ gO = 1 310 720 < a0）**整条臂不进**的原因。
    ('d3f16-n16384-m4096-k32', 16384, 4096, 3, 32, 2.000, 1, 0, 1),
    ('d3f16-n4097-m8192-k64',  4097, 8192, 3, 64, 2.000, 1, 0, 1),
    ('d3f16-n2049-m8192-k16',  2049, 8192, 3, 16, 6.000, 1, 0, 1),
    ('d3f16-n1025-m8192-k32',  1025, 8192, 3, 32, 6.000, 1, 0, 1),
]
OTHER = [
    # ---- 回退覆盖（gO < a0 ⇒ 标量链）：这些形状"一个字节都不许变"，但它们测不到臂内改动 ----
    ('d3f16-n4097-k16',   4097,   97, 3, 16, 6.000, 1, 0, 1),
    ('d3f16-n1025-k8',    1025,  129, 3,  8, 6.000, 1, 0, 1),
    ('d3f16-n1025-k32-r2', 1025, 129, 3, 32, 6.000, 1, 0, 1),
    ('d3f16-n4097-ign',   4097, 4097, 3, 32, 2.000, 1, 1, 1),
    ('d3f16-n257-k32',     257,   97, 3, 32, 6.000, 1, 0, 1),
    ('d3f16-n2049-k16',   2049,   33, 3, 16, 6.000, 1, 0, 1),
    # ---- 对照：这些形状**一个字节都不许变** ----
    ('d3f32-n61440-k64', 61440, 5120, 3, 64, 0.100, 0, 0, 1),
    ('d3f32-n4097-k32',   4097,   97, 3, 32, 0.126, 0, 0, 1),
    ('d2f16-n16385-k64', 16385, 1250, 2, 64, 0.126, 1, 0, 1),
    ('d2f16-n4097-k32',   4097,   97, 2, 32, 0.126, 1, 0, 1),
    ('d2f32-n20480-k64', 20480, 4096, 2, 64, 0.126, 0, 0, 1),
]


def static_checks(cand, fails):
    print('\n=== [v2168] 1. STATIC（4 文件 / CRLF / 字节数 / 未动文件 md5 / 禁用 API）===')
    if cand is None:
        print('   [SKIP] 未指定 --cand ⇒ 无候选包可查（自检模式）')
        return
    cd, pd = pkg_dir(cand), pkg_dir(PARENT)
    if not os.path.isdir(cd):
        fails.append('candidate dir missing: %s' % cd)
        return
    tot = 0
    for rel in K4:
        p = os.path.join(cd, rel.replace('/', os.sep))
        if not os.path.isfile(p):
            fails.append('missing upload file: %s' % rel)
            continue
        raw = open(p, 'rb').read()
        tot += len(raw)
        crlf = raw.count(b'\r\n')
        lone = raw.count(b'\r') - crlf
        print('   %-28s %7d B  CRLF=%d  loneCR=%d' % (rel, len(raw), crlf, lone))
        if crlf or lone:
            fails.append('%s: CRLF=%d loneCR=%d (提交红线)' % (rel, crlf, lone))
    print('   合计 %d B（红线 < 390 000）⇒ %s' % (tot, 'OK' if tot < 390000 else 'OVER'))
    if tot >= 390000:
        fails.append('total %d B >= 390000' % tot)
    # 唯一变量：除 kernel 外的 3 个文件必须与父包逐字节相同
    for rel in K4[1:]:
        a = os.path.join(cd, rel.replace('/', os.sep))
        b = os.path.join(pd, rel.replace('/', os.sep))
        if os.path.isfile(a) and os.path.isfile(b):
            ma, mb = md5(a), md5(b)
            print('   md5 %-28s %s  %s' % (rel, ma, 'OK(==parent)' if ma == mb else 'DIFF'))
            if ma != mb:
                fails.append('%s differs from parent (唯一变量要求只改 op_kernel/radius.cpp)' % rel)
    # 禁用 API（只看 kernel）
    kp = os.path.join(cd, 'op_kernel', 'radius.cpp')
    if os.path.isfile(kp):
        src = io.open(kp, encoding='utf-8', newline='').read()
        hits = []
        for pat, nm in FORBIDDEN:
            for m in re.finditer(pat, src):
                hits.append('%s@L%d' % (nm, src.count('\n', 0, m.start()) + 1))
        print('   禁用 API 命中：%s' % (hits or '0 处'))
        fails.extend('forbidden ' + h for h in hits)
    # 语义门（提交面）：workspace 必须 0
    hp = os.path.join(cd, 'op_host', 'radius.cpp')
    if os.path.isfile(hp):
        hsrc = io.open(hp, encoding='utf-8', newline='').read()
        ok = 'GetWorkspaceSizes(1)[0] = 0;' in hsrc
        print('   workspace[0] = 0：%s' % ('OK' if ok else 'MISSING'))
        if not ok:
            fails.append('GetWorkspaceSizes(1)[0] = 0 missing')


def main():
    mut = '--mut' in sys.argv
    cand = None
    if '--cand' in sys.argv:
        cand = sys.argv[sys.argv.index('--cand') + 1]
    only_c5 = '--shapes' in sys.argv and sys.argv[sys.argv.index('--shapes') + 1] == 'c5'
    fails = []

    static_checks(cand, fails)

    pkern = os.path.join(pkg_dir(PARENT), 'op_kernel', 'radius.cpp')
    ckern = os.path.join(pkg_dir(cand), 'op_kernel', 'radius.cpp') if cand else pkern
    print('\n=== [v2168] 2. 构造三个 exe（父包 A 标量链 / 父包 B CSR / 候选 C CSR）===')
    exeA = compose_k('c5_A', pkern, False)
    exeB = compose_k('c5_B', pkern, True)
    exeC = compose_k('c5_C_mut' if mut else 'c5_C', ckern, True, mutate if mut else None)

    cases = C5 if only_c5 else (C5 + OTHER)
    print('\n=== [v2168] 3. EXEC：%d 形状 × (A,B,C)，40 线程 = 判题机 ms 拓扑 ===' % len(cases))
    print('   %-24s %-2s %-6s %-4s %-5s %-4s %-5s %-8s %s'
          % ('case', 'd', 'n', 'k', 'f16', 'ign', 'arm', 'C-vs-B', 'C-vs-A'))
    npass = 0
    narm = 0
    mut_ok = {'d3': 0, 'd2_zero_bad': 0}
    for (nm, n, m, d, k, rr, f16, ign, hot) in cases:
        bA, rA, _, oA = v57.run_one(exeA, nm + '_A', n, m, d, k, rr, f16, ign, hot)
        bB, rB, _, oB = v57.run_one(exeB, nm + '_B', n, m, d, k, rr, f16, ign, hot)
        bC, rC, _, oC = v57.run_one(exeC, nm + '_C', n, m, d, k, rr, f16, ign, hot)
        if bA is None or bB is None or bC is None:
            which = 'A' if bA is None else ('B' if bB is None else 'C')
            print('   %-24s %-2d %-6d %-4d %-5d %-4d EXEC FAIL(%s)' % (nm, d, n, k, f16, ign, which))
            if which == 'C':
                fails.append('%s: cand exec fail' % nm)
            else:
                fails.append('%s: ref exec fail(%s)' % (nm, which))
            print('      ' + ((oA if which == 'A' else (oB if which == 'B' else oC)) or '')[-300:])
            continue
        # 该形状到底进没进 40 线程 CSR 臂：驱动只在进臂时打 `CSR ok=<n>/40`。
        # 这是 AGENTS §9 第⑳条的落实：五道门全跑 bn=1 时，"新分支没跑"和"新分支跑对了"读数一样。
        okn = int(rB.get('ok', 0) or 0)
        entered = (okn >= 40)
        narm += 1 if entered else 0
        nsen = 0
        # 输出全空（每槽都是 (-1,-1)）时，改动点坐标不可观测 ⇒ 负对照对它天然无量敏度。
        has_hits = (bB.count(0xFF) != len(bB))
        same_cb = (bC == bB)
        same_ca = (bC == bA)
        print('   %-24s %-2d %-6d %-4d %-5d %-4d %-5s %-8s %s'
              % (nm, d, n, k, f16, ign, ('%d/40' % okn) if entered else 'scal',
                 'OK' if same_cb else 'DIFF', 'OK' if same_ca else 'DIFF'))
        if mut:
            # 负对照：只有**真进臂且真有命中**的 D=3 形状才必须亮。
            sensitive = (d == 3 and entered and has_hits)
            nsen += 1 if sensitive else 0
            if sensitive:
                if not same_cb:
                    mut_ok['d3'] += 1
                else:
                    fails.append('%s: 负对照在 D=3 臂内没亮（门禁无灵敏度）' % nm)
            else:
                if not same_cb:
                    mut_ok['d2_zero_bad'] += 1
                    fails.append('%s: 负对照泄漏到不该动的分支' % nm)
        else:
            if not same_cb:
                fails.append('%s: C != B（父子不逐字节相同）' % nm)
                _firstdiff(bA, bB, bC)
            if not same_ca:
                fails.append('%s: C != A（与标量金标不符）' % nm)
            else:
                npass += 1

    if mut:
        print('\n   负对照：可感形状亮灯 %d（应 = 可感形状总数），泄漏 %d；本矩阵进臂 %d/%d'
              % (mut_ok['d3'], mut_ok['d2_zero_bad'], narm, len(cases)))
        if mut_ok['d3'] == 0:
            fails.append('负对照一次都没亮 ⇒ 门禁对该档无灵敏度')

    print('\n=== SUMMARY ===')
    if fails:
        print('RESULT: FAIL (%d): %s' % (len(fails), '; '.join(fails)))
        return 1
    if mut:
        print('RESULT: PASS（负对照生效：进臂 D=3 全部 diff>0、D=2 与回退形状全部 0；静态红线 0）')
    else:
        print('RESULT: PASS（%d 形状：C==B 且 C==A 逐字节；其中 %d 个真进 CSR 臂；静态红线 0）'
              % (npass, narm))
    return 0


def _firstdiff(bA, bB, bC):
    for i in range(0, min(len(bB), len(bC)), 8):
        if bB[i:i + 8] != bC[i:i + 8]:
            j = i
            while j < min(len(bB), len(bC)) and bB[j] == bC[j]:
                j += 1
            print('      首个差异 @byte %d：B=0x%s C=0x%s（A=0x%s）'
                  % (j, bB[j:j + 8].hex() if j < len(bB) else '-',
                     bC[j:j + 8].hex() if j < len(bC) else '-',
                     bA[j:j + 8].hex() if j < len(bA) else '-'))
            return
    print('      长度不同：A=%d B=%d C=%d' % (len(bA), len(bB), len(bC)))


if __name__ == '__main__':
    sys.exit(main())
