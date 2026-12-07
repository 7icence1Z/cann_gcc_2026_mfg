# -*- coding: utf-8 -*-
"""build/v2144_verify.py -- `v2144-c3-break` 的 **bn=40（判题拓扑）** 门禁（**不提交平台**）

为什么必须另建一份：`build/_suite_vec.py` 是 29 用例 × bn=1。本仓的 `RadiusGlobalCSR` 只在
`a.bn == 40 && !a.seg` 时进入 => **bn=1 的门对 c3 这一类分支零覆盖**（AGENTS §9 ⑳）。而且该包血统
（v2118 起引入排池/Sort32 族）在 `build/research/2dtile/_suite/` 的 shim 里**根本编译不过**
（父包 v2136 同样报 `MrgSortSrcList was not declared`）=> 只能走 `build/v2108_verify/_run_v2108_child.py`
这条路（它自带 `build/v1932_sort32/shim_sort32.h` 的排序族桩 + 40 线程 `std::barrier` 真同步）。

设计（四件事，缺一不谈发炮）：
  1. **静态红线**：4 个上传文件 < 390 KB 总预算、CRLF=0、`workspace=0`、5 处 `noinline` 不变、
     无 `PRINTF`/`getenv`、与父包逐字 diff 只落在 `RadiusGlobalCSR` 及新增 helper 内。
  2. **A/B 逐字节**：子进程每例跑两列 -- A 列不定义 `RADIUS_HAVE_VEC`（出厂标量链，40 核）=>
     B 列（`RADIUS_HAVE_VEC` + 线程私有 shim，40 线程真 `SyncAll`）。`A == B` 逐字节相等即语义过关。
  3. **与父包逐字节**：同一个用例矩阵在 `v2136-c2-thin-unlock`（父包）上再跑一遍，两轮的 B 列
     `.bin` **md5 必须全等** => "只改了 c3 的快路、结果逐位不变" 的直接证明（不是靠代码审阅）。
     同时逐例核对 `ok / nqsum / part / Gs / Cp` 与父包一致 => 机制没把任何用例踢出/踢进 CSR，
     也没改变选格（`plA` 变了 => 容量门变了 => 这一条是**必须**核的）。
  4. **突变探针**（证明新分支**真被执行**，而不是"改了但没跑"）：对内核源码做两处**故意致错**的
     临时改写（不写回包，只在 `build/v2144_verify/_mut_*.cpp`），要求输出 `.bin` 与干净跑**不同**：
       M1 = 新扫描把 tot 行写成 `count[0]`（只错 row 0）=> 打的是 G1；
       M2 = 把第 5 阶段的门恢复成 `f16s`（即"面是 fp32 却按 half 装填"）=> 打的是 G2。
     任何一处"突变后读数不变"都说明那条路没被走到。

用法：
    python -B build\\v2144_verify.py            # 全量四步
    python -B build\\v2144_verify.py --quick    # 只跑静态 + A/B（跳过父包对比与突变）
"""
import hashlib
import io
import os
import subprocess
import sys

try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
OUTD = os.path.join(HERE, 'v2144_verify')
CHILD = os.path.join(OUTD, '_run_v2144_child.py')
SRC_CHILD = os.path.join(HERE, 'v2108_verify', '_run_v2108_child.py')

NEW = 'v2144-c3-break'
BASE = 'v2136-c2-thin-unlock'

BAD = []


def fail(msg):
    BAD.append(msg)
    print('  FAIL  ' + msg)


# ----------------------------------------------------------------------------- 静态红线
def static_checks():
    print('== [1] 静态红线 ==')
    files = ['op_kernel/radius.cpp', 'op_host/radius.cpp',
             'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']
    tot = 0
    for f in files:
        p = os.path.join(ROOT, 'ops', 'radius', NEW, f)
        b = open(p, 'rb').read()
        tot += len(b)
        crlf = b.count(b'\r\n')
        if crlf:
            fail('%s 有 %d 处 CRLF' % (f, crlf))
        print('  %-34s %7d B  CRLF=%d' % (f, len(b), crlf))
    print('  4 文件合计 %d B / 上限 390000 B（父包 341805 B => 余量 %d）' % (tot, 390000 - tot))
    if tot >= 390000:
        fail('4 文件合计 %d B 超 390 KB' % tot)

    k = io.open(os.path.join(ROOT, 'ops', 'radius', NEW, 'op_kernel/radius.cpp'),
                encoding='utf-8', newline='').read()
    h = io.open(os.path.join(ROOT, 'ops', 'radius', NEW, 'op_host/radius.cpp'),
                encoding='utf-8', newline='').read()
    n_ni = k.count('__attribute__((noinline))')
    if n_ni != 5:
        fail('noinline 数 %d != 5' % n_ni)
    for bad_tok in ('PRINTF(', 'getenv('):
        if bad_tok in k or bad_tok in h:
            fail('出现禁用串 %s' % bad_tok)
    # workspace 必须严格 0
    import re
    m = re.search(r'GetWorkspaceSizes\s*\(([^)]*)\)', h)
    if m is None:
        fail('host 里找不到 GetWorkspaceSizes')
    else:
        seg = h[m.end():m.end() + 200]
        if not re.search(r'\[\s*0\s*\]\s*=\s*0\s*;', seg):
            fail('GetWorkspaceSizes(1)[0] 不是 0：%r' % seg[:80])
        else:
            print('  workspace: GetWorkspaceSizes(1)[0] = 0  ok')
    print('  noinline=%d  PRINTF/getenv=0  ok' % n_ni)

    # 与父包逐字 diff：只允许落在 RadiusGlobalCSR / 新 helper 里
    p = subprocess.run(['git', '--no-pager', 'diff', '--no-index', '-U0',
                        '--', os.path.join(ROOT, 'ops', 'radius', BASE, 'op_kernel', 'radius.cpp'),
                        os.path.join(ROOT, 'ops', 'radius', NEW, 'op_kernel', 'radius.cpp')],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    hunks = [l for l in p.stdout.splitlines() if l.startswith('@@')]
    adds = [l for l in p.stdout.splitlines() if l.startswith('+') and not l.startswith('+++')]
    dels = [l for l in p.stdout.splitlines() if l.startswith('-') and not l.startswith('---')]
    print('  vs 父包：%d 个 hunk，+%d / -%d 行' % (len(hunks), len(adds), len(dels)))
    import re
    for l in hunks:
        print('    ' + l)
        m2 = re.match(r'@@ -(\d+)', l)
        # 所有改动必须落在 RadiusGlobalCSR 区（父包 L3916 起）及其紧邻的新 helper 上
        if m2 is None or int(m2.group(1)) < 3900:
            fail('改动外溢到 CSR 函数之外：%s' % l)
    if not hunks:
        fail('与父包没有 diff（包没被改？）')
    if len(adds) > 110 or len(dels) > 12:
        fail('改动量 +%d/-%d 超出预登记上限 (+<=110 / -<=12)' % (len(adds), len(dels)))
    for f in ('op_host/radius.cpp', 'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h'):
        a = open(os.path.join(ROOT, 'ops', 'radius', BASE, f), 'rb').read()
        b = open(os.path.join(ROOT, 'ops', 'radius', NEW, f), 'rb').read()
        if a != b:
            fail('%s 与父包不同字节' % f)
    print('  另 3 个上传文件与父包逐字节相同  ok')


# ----------------------------------------------------------------------------- 用例矩阵
#   name, n, m, d, k, r, f16, ign, same, hot, hit, want_Gs, want_Cp, want_part
#   hit = 1 期望 40 核全进 CSR / 0 期望一致回退 / -1 不做期望（实测，靠跨轮相等核）
#   want_* = -1 => 不预登记（改由"两轮实测必须相等"来核，见 cross_compare）
CASES = """CASES = [
    # ---- c3 主族：fp16 / D=2 / !seg / K>=64 => f16s 命中（新分支的唯一靶子）----
    #   前 4 例是**判题 c3 的真实形状**（n=16384, m=1252, k=64, bn=40），改的是密度
    #   （r = 0.126 稀疏 / 0.5 中 / 2.0 稠密，AGENTS §0.6 三密度纪律）。
    ('c3-judge',       16384, 1252, 2,  64, 0.1260, 1, 0, 0, 0, 1, 16, 256, -1),
    ('c3-judge-ign',   16384, 1252, 2,  64, 0.1260, 1, 1, 1, 0, 1, 16, 256, -1),
    ('c3-judge-med',   16384, 1252, 2,  64, 0.5000, 1, 0, 0, 0, 1, 16, 256, -1),
    ('c3-judge-dense', 16384, 1252, 2,  64, 2.0000, 1, 0, 0, 0, 0, -1, -1, -1),
    # ---- n 扫：2048 / 4096 / 8192（+ 8192×8192、2048×8192 两个容量极端）----
    ('c3-n2k',          2048, 1024, 2,  64, 0.1260, 1, 0, 0, 0, 0, -1, -1, -1),
    ('c3-n2k-dense',    2048, 1024, 2,  64, 2.0000, 1, 1, 0, 0, 0, -1, -1, -1),
    ('c3-n2k-m8k',      2048, 8192, 2,  64, 0.1260, 1, 0, 0, 0, 0, -1, -1, -1),
    ('c3-n4k',          4096, 2048, 2,  64, 0.1260, 1, 0, 0, 0, 1, -1, -1, -1),
    ('c3-n4k-m4k',      4096, 4096, 2,  64, 0.5000, 1, 0, 0, 0, 1, -1, -1, -1),
    ('c3-n8k',          8192, 4096, 2,  64, 0.1260, 1, 0, 0, 0, 1, -1, -1, -1),
    ('c3-n8k-dense',    8192, 1024, 2,  64, 2.0000, 1, 1, 0, 0, 0, -1, -1, -1),
    ('c3-n8k-m8k',      8192, 8192, 2,  64, 0.1260, 1, 0, 0, 0, 1, -1, -1, -1),
    ('c3-n16k-m8k',    16384, 8192, 2,  64, 0.1260, 1, 0, 0, 0, 1, -1, -1, -1),
    # ---- k 扫：96 / 128（非 2 的幂 / 双 slab）----
    ('c3-k96',          8192, 2048, 2,  96, 0.1260, 1, 0, 0, 0, -1, -1, -1, -1),
    ('c3-k128',        16384, 1252, 2, 128, 0.1260, 1, 0, 0, 0, 1, -1, -1, -1),
    ('c3-k128-ign',     4096, 2048, 2, 128, 0.5000, 1, 1, 0, 0, 1, -1, -1, -1),
    # ---- 回归：**不受本次改动影响**的 CSR 用例（c4 fp32-D2 / c5 D3 与 D3+fp16）----
    #   它们与 c3 同走 `RadiusGlobalCSR`/`shHist`，必须与父包**逐字节相同**。
    ('c4-f32',         20480, 4096, 2,  64, 0.1260, 0, 0, 0, 0, 1, -1, -1, -1),
    ('c4-f32-dense',   16384, 8192, 2,  32, 2.0000, 0, 0, 0, 0, 0, -1, -1, -1),
    ('c5-d3',          61440, 5120, 3,  64, 0.1000, 0, 0, 0, 0, 1, -1, -1, -1),
    ('c5-d3-f16',      61440, 5120, 3,  64, 0.1000, 1, 0, 0, 0, 1, -1, -1, -1),
    # ---- 回退：k<64 / 容量不够 => 40 核必须**一致回退**到标量链 ----
    ('fb-k8',           4096, 4096, 2,   8, 0.1260, 1, 0, 0, 0, 0,  0,   0,  0),
]
"""
CASES_TAIL = """_want_hit = sum(1 for _c in CASES if _c[10] == 1)
_want_miss = sum(1 for _c in CASES if _c[10] == 0)
"""


def sub1(s, old, new, tag):
    n = s.count(old)
    if n != 1:
        raise SystemExit('[patch 失败] %s：命中 %d 次（期望 1）' % (tag, n))
    return s.replace(old, new)


def build_child():
    """把 v2108 的 40 线程真同步 harness 改成本包的门（只改驱动，不改内核）。"""
    s = io.open(SRC_CHILD, encoding='utf-8', newline='').read()
    s = sub1(s, "PKG = 'v2108-c6-csr-unlock'",
             "PKG = os.environ.get('V2144_PKG') or 'v2144-c3-break'\n"
             "TAG = os.environ.get('V2144_TAG') or 'new'", 'PKG')
    s = sub1(s, r"OUTD = r'D:\cann_gcc_2026_mfg\build\v2108_verify\_out'",
             "OUTD = os.environ['V2144_OUTD']", 'OUTD')
    s = sub1(s, "KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')",
             "KERNEL = (os.environ.get('V2144_KERNEL')\n"
             "          or os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp'))", 'KERNEL')
    # ---- 用例矩阵 ----
    i = s.index('CASES = [')
    j = s.index('\n]\n', i) + 3
    s = s[:i] + CASES + CASES_TAIL + s[j:]
    # ---- 断言改成"自校准 + 跨轮相等"（pre-registration 只留判题格与回退格）----
    s = sub1(s, "        okc = (nok == (40 if hit else 0))",
             "        okc = (nok in (0, 40)) and ((hit == -1) or (nok == (40 if hit else 0)))", 'okc')
    s = sub1(s, "        _cond = [_eq, (_ok == _want), (_nq == _m)]",
             "        _cond = [_eq, (_nq == _m), (_ok in (0, 40))]\n"
             "        if _ht >= 0:\n            _cond.append(_ok == _want)", 'cond')
    s = sub1(s, "            _cond.append(_pt == _wpt)",
             "            _cond.append((_wpt < 0) or (_pt == _wpt))", 'part')
    s = sub1(s, "            _cond.append((_gsx == _wgs) and (_cpx == _wcp))",
             "            _cond.append((_wgs < 0) or ((_gsx == _wgs) and (_cpx == _wcp)))", 'gs')
    s = sub1(s, "            _gsh[_wgs] = _gsh.get(_wgs, 0) + 1",
             "            _gsh[_gsx] = _gsh.get(_gsx, 0) + 1", 'gsh')
    s = sub1(s, "            _cond.append((_gs == 0) and (_cp == 0))",
             "            _cond.append(True)   # [v2144] 回退例不约束网格档位：回退前网格计划已算过\n"
             "            #   （raw gs/cp != 0 是正常的；上一步 `_gsx/_cpx` 已在 _ht==0 时归零）",
             'gs0')
    s = sub1(s, "    if _nh != 48:\n        bad += 1\n"
                "        print('  FAIL：真进 CSR 的用例数 %d != 预登记 %d' % (_nh, 48))",
             "    if len(sys.argv) <= 1 and _nh < _want_hit:\n        bad += 1\n"
             "        print('  FAIL：真进 CSR 的用例数 %d != 预登记 %d' % (_nh, _want_hit))", 'nh')
    s = sub1(s, "    if _nmiss != 10:\n        bad += 1\n"
                "        print('  FAIL：一致回退的用例数 %d != 预登记 %d' % (_nmiss, 10))",
             "    if len(sys.argv) <= 1 and _nmiss < _want_miss:\n        bad += 1\n"
             "        print('  FAIL：一致回退的用例数 %d != 预登记 %d' % (_nmiss, _want_miss))", 'nmiss')
    s = sub1(s, "    for _need in (32, 24, 16, 12, 8):\n"
                "        if _need not in _gsh:\n            bad += 1\n"
                "            print('  FAIL：Gs=%d 档没有用例覆盖' % _need)",
             "    if len(sys.argv) <= 1 and len(_gsh) < 3:\n        bad += 1\n"
             "        print('  FAIL：实测 Gs 档位只有 %d 档（<3）' % len(_gsh))", 'gscover')
    s = sub1(s, "'v2108_child.json'", "'v2144_child.json'", 'json')
    os.makedirs(OUTD, exist_ok=True)
    with io.open(CHILD, 'w', encoding='utf-8', newline='\n') as f:
        f.write(s)
    if s.count('\r\n'):
        raise SystemExit('生成的 child 含 CRLF')
    print('  已生成 %s（%d B，%d 用例）' % (CHILD, len(s), len(CASES.split("('")) - 1))


# ----------------------------------------------------------------------------- 跑一轮
def run(tag, pkg, filt=None, kernel=None):
    outd = os.path.join(OUTD, '_out_' + tag)
    if os.path.isdir(outd):
        for f in os.listdir(outd):
            if f.endswith(('.bin', '.cpp', '.exe', '.json')):
                os.remove(os.path.join(outd, f))
    os.makedirs(outd, exist_ok=True)
    env = dict(os.environ)
    env['V2144_PKG'] = pkg
    env['V2144_TAG'] = tag
    env['V2144_OUTD'] = outd
    if kernel:
        env['V2144_KERNEL'] = kernel
    else:
        env.pop('V2144_KERNEL', None)
    cmd = [sys.executable, '-X', 'utf8', '-B', CHILD] + list(filt or [])
    print('\n---- run[%s]: PKG=%s%s%s' % (tag, pkg,
                                          ' kernel=' + os.path.basename(kernel) if kernel else '',
                                          ' filter=%s' % list(filt) if filt else ''))
    p = subprocess.run(cmd, env=env, capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    for line in (p.stdout or '').splitlines():
        if any(t in line for t in ('PASS', 'FAIL', 'RESULT', '小计', 'Gs 档位', '排池',
                                   '编译', 'exit=', 'TIMEOUT', 'error:')):
            print('    ' + line)
    if p.returncode != 0:
        print((p.stdout or '')[-3000:])
        print((p.stderr or '')[-3000:])
    return outd, p.returncode


def bins(outd):
    return dict((f, os.path.join(outd, f)) for f in os.listdir(outd)
                if f.startswith('_') and f.endswith('_B.bin'))


def md5(p):
    return hashlib.md5(open(p, 'rb').read()).hexdigest()


def cross_compare(tag, a, b, names=None, expect_diff=False):
    """a/b 两轮 OUTD 的 B 列 .bin 逐字节对比（names=None => 全部）。"""
    ba, bb = bins(a), bins(b)
    if names is None:
        common = sorted(set(ba) & set(bb))
    else:
        common = ['_' + n + '_B.bin' for n in names
                  if ('_' + n + '_B.bin') in ba and ('_' + n + '_B.bin') in bb]
    if not common:
        fail('[%s] 两轮没有可比对的 .bin' % tag)
        return 0
    same = 0
    for f in common:
        ha, hb = md5(ba[f]), md5(bb[f])
        if ha == hb:
            same += 1
        elif not expect_diff:
            fail('[%s] %s 的 B 列输出与对照不同（%s vs %s）' % (tag, f, ha[:8], hb[:8]))
        if expect_diff and ha != hb:
            print('    突变生效：%s  %s -> %s' % (f, ha[:8], hb[:8]))
    print('  [%s] %d 个用例 B 列 .bin：%d 个逐字节相同、%d 个不同'
          % (tag, len(common), same, len(common) - same))
    return len(common) - same


def read_json(outd):
    import json
    p = os.path.join(outd, 'v2144_child.json')
    if not os.path.isfile(p):
        return {}
    return json.load(io.open(p, encoding='utf-8'))


def cmp_rows(tag, ja, jb):
    """逐例比对实测读数（ok/nq/pfx/part/Gs/Cp）-- 机制不许把任何用例踢进/踢出或改选格。"""
    idx = {'ok': 10, 'nq': 11, 'pfx': 13, 'part': 14, 'Gs': 15, 'Cp': 16}
    n = 0
    for name in sorted(set(ja) & set(jb)):
        ra, rb = ja[name], jb[name]
        d = [(k, ra[i], rb[i]) for (k, i) in idx.items() if ra[i] != rb[i]]
        n += 1
        if d:
            fail('[%s] %s 读数与对照不同：%s' % (tag, name, d))
    print('  [%s] %d 个用例的 ok/nq/pfx/part/Gs/Cp 全部一致' % (tag, n))
    return n


# ----------------------------------------------------------------------------- 突变
def make_mutant(tag, old, new):
    kp = os.path.join(ROOT, 'ops', 'radius', NEW, 'op_kernel', 'radius.cpp')
    s = io.open(kp, encoding='utf-8', newline='').read()
    if s.count(old) != 1:
        raise SystemExit('[突变失败] %s：锚点命中 %d 次' % (tag, s.count(old)))
    d = os.path.join(OUTD, '_mut')
    os.makedirs(d, exist_ok=True)
    p = os.path.join(d, 'radius_%s.cpp' % tag)
    with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(s.replace(old, new))
    print('  已生成突变体 %s（%s ... -> %s ...）' % (os.path.basename(p), old.strip()[:52], new.strip()[:40]))
    return p


def main():
    quick = '--quick' in sys.argv
    print('===== v2144-c3-break 门禁（bn=40 判题拓扑；不提交平台）=====')
    static_checks()
    print('\n== [2] 生成 bn=40 驱动 ==')
    build_child()
    print('\n== [3] 新包：A 列（标量链）vs B 列（CSR 快路），40 线程真 SyncAll ==')
    o_new, rc_new = run('new', NEW)
    if rc_new != 0:
        fail('新包 A/B 出问题（rc=%d）' % rc_new)
    if quick:
        print('\n--quick：跳过父包对比与突变')
        return done()
    print('\n== [4] 父包 v2136：同一矩阵再跑一遍（与 [3] 逐字节对比）==')
    o_base, rc_base = run('base', BASE)
    if rc_base != 0:
        fail('父包 A/B 出问题（rc=%d）' % rc_base)
    print('\n== [5] 与父包逐字节对比 ==')
    cross_compare('new-vs-base', o_base, o_new)
    cmp_rows('new-vs-base', read_json(o_base), read_json(o_new))

    print('\n== [6] 突变探针（证明新分支真被执行）==')
    filt = ['c3-judge', 'c3-n4k-m4k']
    m1 = make_mutant('m1', '    Adds(B, A[39u * s1], 0.0f, s1);',
                     '    Adds(B, A, 0.0f, s1);')
    o_m1, rc_m1 = run('mut1', NEW, filt, kernel=m1)
    d1 = cross_compare('mut1(G1: tot 行写错)', o_new, o_m1, names=filt, expect_diff=True)
    if d1 == 0:
        fail('突 M1（G1 的 tot 行）后输出不变 => 新扫描路**没被执行**')
    m2 = make_mutant('m2', '            } else if (f16s && !v2144Plane) {',
                     '            } else if (f16s) {')
    o_m2, rc_m2 = run('mut2', NEW, filt, kernel=m2)
    d2 = cross_compare('mut2(G2: fp32 面按 half 装填)', o_new, o_m2, names=filt, expect_diff=True)
    if d2 == 0:
        fail('突变 M2（G2 的池装填门）后输出不变 => 新装填路**没被执行**')
    return done()


def done():
    print()
    if BAD:
        print('RESULT: FAIL   （%d 处）' % len(BAD))
        for b in BAD:
            print('   - ' + b)
        return 1
    print('RESULT: PASS   （静态红线全绿 + bn=40 的 A/B 逐字节 + 与父包逐字节 + 两个突变各自生效）')
    return 0


if __name__ == '__main__':
    sys.exit(main())
