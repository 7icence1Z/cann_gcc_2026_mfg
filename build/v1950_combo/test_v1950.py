# -*- coding: utf-8 -*-
"""v1950-clean-combo 的**专发对拍**（不属于常设门禁；常设门禁另跑五道）。

它补的是五道常设门禁的**三个零覆盖区**：
  ① 入口段（`radius(...)` 的 tiling 解包 + SMALL_US 直通入口）：hostsim / shim 只抽
     [CORE-BEGIN]..[CORE-END]，入口一行都编不到 ⇒ 本脚本把包内**门口表达式原文**抽出来
     编进 TU，逐核复刻入口控制流，再用**朴素全量扫 golden** 对拍落盘字节。
  ② `bn`：常设门禁全跑 bn=1（AGENTS §9 ⑳）⇒ 这里的 c1/c8/c4/c5 形状全部按判题拓扑
     `bn=20`（µs 四格）/`bn=40`（ms 三格）跑，并报**每核 ok 计数 + Σnq==m**。
  ③ `FP16 ∧ seg ∧ bx>1`（v1950 合入 B 的那条臂）：常设门禁里这类形状一格都没有。

四类用例（每类都打印逐核表）：
  E* 入口快路：c1 形状（`bx==1 ∧ by==1`）与 c8 形状（`bx==1 ∧ by=4`），要求 100% 核 ok=1
     + 与 golden 逐字节同；另有 6 条**负向**用例证明门口 fail-closed（c2 的 bx>1 必须被拒）。
  C* cells 臂：c4/c5 形状（`bn=40`），要求 100% 核 ok=1 + 与 golden 同。
  S* 分段向量臂：`FP16 ∧ seg ∧ bx>1`（合入 B），要求 100% 核 ok=1 + 与标量链同。
  M  元数据：三个非内核文件与父包 md5 逐字节同、总字节 < 390 KB、`\\r\\n`==0、
     无 `(float)(<无符号表达式>)`。

用法： python -X utf8 -B build\\v1950_combo\\test_v1950.py [-v]
退出码 0 = 全绿。
"""
import hashlib
import importlib.util
import io
import os
import re
import subprocess
import sys

import numpy as np

sys.stdout.reconfigure(encoding='utf-8')

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
PKG = 'v1950-clean-combo'
PARENT = 'v1942-cells-novs'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
SHIM = os.path.join(ROOT, 'build', 'research', '2dtile', 'shim2dt.h')
DRV = os.path.join(HERE, 'drv1950.cpp')
OUTD = os.path.join(HERE, '_run')
GXX = r'C:\mingw64\bin\g++.exe'
if not os.path.isfile(GXX):
    GXX = 'g++'
VERBOSE = '-v' in sys.argv

os.makedirs(OUTD, exist_ok=True)


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


SIM = _load(os.path.join(ROOT, 'tools', 'radius_hostsim.py'), 'radius_hostsim')

FAILS = []


def chk(cond, msg):
    if cond:
        print('    [ OK ] ' + msg)
    else:
        print('    [FAIL] ' + msg)
        FAILS.append(msg)
    return cond


# ---------------------------------------------------------------- 源码抽取
def read_src(path):
    with io.open(path, encoding='utf-8', newline='') as f:
        return f.read()


SRC = read_src(KERNEL)


def extract_entry_gate(src):
    """把入口的 `const bool fastOK = ...;` 整句**逐字**抽出来。"""
    lines = src.split('\n')
    i0 = None
    for i, l in enumerate(lines):
        if l.strip() == 'const bool fastOK =':
            i0 = i
            break
    if i0 is None:
        raise SystemExit('抽不到入口门口表达式（`const bool fastOK =`）')
    for i in range(i0, i0 + 40):
        if lines[i].rstrip().endswith(';'):
            return '\n'.join(lines[i0:i + 1]), i0 + 1, i + 1
    raise SystemExit('门口表达式没有以 ; 结尾')


GATE_TEXT, GATE_L0, GATE_L1 = extract_entry_gate(SRC)


def compose(tag, vec):
    with io.open(SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(DRV, encoding='utf-8') as f:
        drv = f.read()
    core = SIM.extract_core(KERNEL)
    gate_fn = (
        '// 由 test_v1950.py 从 %s L%d-L%d **原文**抽出（逐字；改门口 ⇒ 本用例自动跟着变）\n'
        'static bool EntryFastOK(uint32_t tvN, uint32_t tvM, uint32_t tvD, uint32_t tvK,\n'
        '                        uint32_t tvBx, uint32_t tvBy, float tvR2, float tvR, uint32_t tvSpin,\n'
        '                        const void *x, const void *out) {\n'
        '    (void)tvM; (void)tvD; (void)tvK;\n'
        '%s\n'
        '    return fastOK;\n'
        '    (void)x; (void)out;\n'
        '}\n' % (KERNEL, GATE_L0, GATE_L1, GATE_TEXT))
    parts = [
        '// 自动生成，勿手改（build/v1950_combo/test_v1950.py）  %s  %s' % (PKG, tag),
        SIM.PRELUDE, SIM.HELPER, SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1' if vec else '// 参考列：不定义 RADIUS_HAVE_VEC（逐查询标量链）',
        core,
        gate_fn,
        drv,
    ]
    tu = os.path.join(OUTD, '_tu_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s.exe' % tag)
    p = subprocess.run([GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % tag)
    print('  编译 OK: %s' % os.path.basename(exe))
    return exe


# ---------------------------------------------------------------- 用例文件
def write_case(path, x, y, r, k, px, py, ign, dtype):
    """与 tools/radius_ref.py 的 dump_case 同格式（7 行，LF，浮点按原始字节 hex）。"""
    x = np.ascontiguousarray(x)
    y = np.ascontiguousarray(y)
    n, d = x.shape
    m = y.shape[0]
    assert n == px[-1] and m == py[-1]
    lines = [
        '%d %d %d %d %d %s' % (n, m, d, k, 1 if ign else 0, dtype),
        float(r).hex(),
        '%d %d' % (len(px) - 1, len(py) - 1),
        ' '.join(str(int(v)) for v in px),
        ' '.join(str(int(v)) for v in py),
        x.astype(np.float16 if dtype == 'f16' else np.float32).tobytes().hex(),
        y.astype(np.float16 if dtype == 'f16' else np.float32).tobytes().hex(),
    ]
    with io.open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(lines) + '\n')
    return x.astype(np.float16 if dtype == 'f16' else np.float32), \
        y.astype(np.float16 if dtype == 'f16' else np.float32)


def cloud(rng, cnt, d, half):
    """整数点云：坐标全是小整数 ⇒ d2 与 r2 在 fp32/fp16 里**精确**，边界判据不会因舍入翻面。"""
    return rng.integers(-half, half + 1, size=(cnt, d)).astype(np.int64)


def golden_naive(x, y, r, k, ign):
    """朴素全量扫 golden（题面契约；AGENTS §0.8 第 2 条：判题 golden 就是全量扫）。"""
    x32 = x.astype(np.float32)
    y32 = y.astype(np.float32)
    n, d = x32.shape
    m = y32.shape[0]
    r32 = np.float32(r)
    r2 = np.float32(r32 * r32)
    out = np.full((2, m * k), -1, dtype=np.int64)
    for i in range(m):
        diff = x32 - y32[i]
        d2 = (diff * diff).sum(axis=1)   # d≤3 个精确整数项 ⇒ 无舍入
        idx = np.nonzero(d2 <= r2)[0]
        if ign:
            idx = idx[idx != i]
        take = idx[:k]
        if take.size:
            out[0, i * k:i * k + take.size] = i
            out[1, i * k:i * k + take.size] = take
    return out


def read_out(path):
    with io.open(path, 'r', encoding='utf-8') as f:
        tok = f.read().split()
    e = int(tok[0])
    v = np.array([int(t) for t in tok[1:]], dtype=np.int64)
    assert v.size == 2 * e, (v.size, e)
    return v.reshape(2, e)


def parse_err(err):
    st = {}
    for ln in err.split('\n'):
        if ln.startswith('STAT '):
            for it in ln[5:].split():
                kk, vv = it.split('=')
                st[kk] = int(vv)
        elif ln.startswith('FASTOK='):
            st['fastok'] = int(ln.split('=')[1])
    cores = []
    for ln in err.split('\n'):
        if ln.startswith('CORE '):
            d = {}
            for it in ln[5:].split():
                kk, vv = it.split('=')
                d[kk] = int(vv)
            cores.append(d)
    st['cores_tbl'] = cores
    return st


def run(exe, case, out, mode, bn, xoff=0, ooff=0, spin=0):
    p = subprocess.run([exe, case, out, str(mode), str(bn), str(xoff), str(ooff), str(spin)],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    return p.returncode, parse_err(p.stderr or ''), (p.stderr or '')


def core_table(st, expect_nq_sum):
    rows = st.get('cores_tbl', [])
    ok = sum(r['ok'] for r in rows)
    work = sum(1 for r in rows if r['nq'] > 0)
    nqsum = sum(r['nq'] for r in rows)
    bits = ''.join(str(r['ok']) for r in rows)
    print('    逐核 ok = %s  (核数 %d, 有活的核 %d, ok 合计 %d, Σnq=%d)'
          % (bits, len(rows), work, ok, nqsum))
    return ok == work and nqsum == expect_nq_sum, work


# ---------------------------------------------------------------- 用例主体
def case_entry(tag, exe_ref, exe_new, rng, n, m, d, k, r, by, py, ign, dtype, half, bn):
    print('\n--- [%s] 入口快路：n=%d m=%d d=%d k=%d by=%d dtype=%s ign=%d bn=%d r=%g'
          % (tag, n, m, d, k, by, dtype, ign, bn, r))
    px = [0, n]
    if ign:
        xx = cloud(rng, max(n, m), d, half)
        x, y = xx[:n], xx[:m]
    else:
        x, y = cloud(rng, n, d, half), cloud(rng, m, d, half)
    cf = os.path.join(OUTD, '_case_%s.txt' % tag)
    xq, yq = write_case(cf, x, y, r, k, px, py, ign, dtype)
    gold = golden_naive(xq, yq, r, k, ign)
    nhit = int((gold[1] >= 0).sum())
    print('    golden：已填槽 %d / %d（截断发生: %s；有 -1 尾: %s）'
          % (nhit, m * k, nhit < m * k, nhit > 0 and bool((gold[1] < 0).any())))
    chk(0 < nhit <= m * k, 'golden 非退化（既有命中，也可能有 -1 尾）')

    # (a) 参考列（标量链）对上朴素全量扫 ⇒ 顺带证明本脚本用的 golden 口径成立
    orf = os.path.join(OUTD, '_out_%s_ref.txt' % tag)
    rc, st, err = run(exe_ref, cf, orf, 0, bn)
    if VERBOSE:
        print(err)
    if chk(rc == 0, '参考列（标量链）跑通 rc=0'):
        got_ref = read_out(orf)
        if not chk(np.array_equal(got_ref, gold), '参考列 == 朴素全量扫 golden'):
            print('      差异槽数 = %d' % int((got_ref != gold).sum()))

    # (b) 直通入口
    onf = os.path.join(OUTD, '_out_%s_new.txt' % tag)
    rc, st, err = run(exe_new, cf, onf, 1, bn)
    if VERBOSE:
        print(err)
    chk(st.get('fastok') == 1, '入口门口放行（FASTOK=1）')
    okc, work = core_table(st, m)
    chk(okc, '100%% 核 ok=1（%d 个有活的核）' % work)
    chk(st.get('hit') == work, 'hit 计数 == 有活的核数（%d）' % work)
    chk(rc == 0, '入口快路跑通 rc=0')
    if rc == 0:
        got = read_out(onf)
        if chk(np.array_equal(got, gold), '入口快路输出 == golden 逐字节'):
            pass
        else:
            print('      差异槽数 = %d' % int((got != gold).sum()))
        chk(np.array_equal(got, read_out(orf)), '入口快路输出 == 标量链输出')


def case_arm(tag, exe_ref, exe_new, rng, n, m, d, k, r, px, py, ign, dtype, half, bn, mode,
             use_gold, title):
    print('\n--- [%s] %s：n=%d m=%d d=%d k=%d bx=%d by=%d dtype=%s ign=%d bn=%d r=%g mode=%d'
          % (tag, title, n, m, d, k, len(px) - 1, len(py) - 1, dtype, ign, bn, r, mode))
    if ign:
        xx = cloud(rng, max(n, m), d, half)
        x, y = xx[:n], xx[:m]
    else:
        x, y = cloud(rng, n, d, half), cloud(rng, m, d, half)
    cf = os.path.join(OUTD, '_case_%s.txt' % tag)
    xq, yq = write_case(cf, x, y, r, k, px, py, ign, dtype)
    orf = os.path.join(OUTD, '_out_%s_ref.txt' % tag)
    rc0, st0, err0 = run(exe_ref, cf, orf, 0, bn)
    if VERBOSE:
        print(err0)
    chk(rc0 == 0, '参考列（标量链）跑通 rc=0')
    ref = read_out(orf) if rc0 == 0 else None
    nhit = int((ref[1] >= 0).sum()) if ref is not None else -1
    if ref is not None:
        print('    参考列：已填槽 %d / %d' % (nhit, m * k))
        chk(0 < nhit <= m * k, '参考输出非退化')
    if use_gold:
        gold = golden_naive(xq, yq, r, k, ign)
        if chk(np.array_equal(ref, gold), '参考列 == 朴素全量扫 golden'):
            pass
        else:
            print('      差异槽数 = %d' % int((ref != gold).sum()))

    onf = os.path.join(OUTD, '_out_%s_new.txt' % tag)
    rc, st, err = run(exe_new, cf, onf, mode, bn)
    if VERBOSE:
        print(err)
    okc, work = core_table(st, m)
    chk(okc, '100%% 核 ok=1（%d 个有活的核）' % work)
    chk(st.get('hit') == work, 'hit 计数 == 有活的核数（%d）' % work)
    chk(rc == 0, '臂跑通 rc=0')
    if rc == 0 and ref is not None:
        got = read_out(onf)
        same = np.array_equal(got, ref)
        if not chk(same, '臂输出 == 标量链输出 逐字节'):
            print('      差异槽数 = %d' % int((got != ref).sum()))
        if use_gold:
            chk(np.array_equal(got, gold), '臂输出 == gold 逐字节')


def neg_gate(exe_new, tag, cf, bn, xoff=0, ooff=0, spin=0, note=''):
    rc, st, err = run(exe_new, cf, os.path.join(OUTD, '_out_neg.txt'), 1, bn, xoff, ooff, spin)
    got = st.get('fastok')
    chk(got == 0 and rc == 3, '门口 fail-closed：%s（FASTOK=%s rc=%d）' % (note, got, rc))


# ---------------------------------------------------------------- 元数据
def meta():
    print('\n--- [M] 元数据（与父包逐字节同 / 体积 / 换行 / AICore 强转）---')
    rels = ['op_kernel/radius.cpp', 'op_kernel/radius_tiling.h',
            'op_kernel/tiling_key_radius.h', 'op_host/radius.cpp']
    keep = ['op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h', 'op_host/radius.cpp']
    tot = 0
    for rel in rels:
        a = os.path.join(ROOT, 'ops', 'radius', PKG, rel)
        b = os.path.join(ROOT, 'ops', 'radius', PARENT, rel)
        ra, rb = open(a, 'rb').read(), open(b, 'rb').read()
        tot += len(ra)
        crlf = ra.count(b'\r\n')
        chk(crlf == 0, '%s 无 CRLF（%d 处）' % (rel, crlf))
        if rel in keep:
            chk(ra == rb,
                '%s 与 %s 逐字节同（md5 %s）' % (rel, PARENT, hashlib.md5(ra).hexdigest().upper()))
        else:
            print('    [ .. ] %s %d B（父包 %d B，本包 md5 %s）'
                  % (rel, len(ra), len(rb), hashlib.md5(ra).hexdigest().upper()))
    chk(tot < 390 * 1024, '四个文件合计 %d B = %.1f KB < 390 KB' % (tot, tot / 1024.0))

    txt = read_src(os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel/radius.cpp'))
    bad = []
    for i, l in enumerate(txt.split('\n'), 1):
        code = l.split('//')[0]
        for mm in re.finditer(r'\(float\)\s*\(', code):
            tail = code[mm.end() - 1:]
            if re.search(r'\b(uint32_t|uint64_t|uint16_t|uint8_t|unsigned|size_t)\b', tail):
                bad.append(i)
    chk(not bad, '无 `(float)(<无符号表达式>)` 强转（%d 处）' % len(bad))
    chk(os.path.isfile(os.path.join(ROOT, 'ops', 'radius', PKG, 'NOTES.md')), 'NOTES.md 存在')

    # 门口口径：门里必须有 tvBx==1u，且不许再有 tvBy==1u
    chk('tvBx == 1u' in GATE_TEXT, '门口含 `tvBx == 1u`')
    chk('tvBy == 1u' not in GATE_TEXT, '门口已无 `tvBy == 1u`（v1950 放宽）')
    chk('(reinterpret_cast<uint64_t>(out) & 63ULL) == 0ULL' in GATE_TEXT, '门口保留 out&63 闸')
    chk('(reinterpret_cast<uint64_t>(x) & 31ULL) == 0ULL' in GATE_TEXT, '门口保留 x&31 闸')
    chk('(tvSpin == 0u)' in GATE_TEXT, '门口保留 tvSpin==0u 闸')
    chk('(tvN >= 64u) && (tvN <= 2048u)' in GATE_TEXT, '门口保留 n∈[64,2048] 闸')
    chk('((tvK & 7u) == 0u)' in GATE_TEXT, '门口保留 k%8 闸')
    chk('if (nq <= 16 && nq * fk <= 1024) {' in txt, '入口保留 nq<=16 ∧ nq*fk<=1024 闸')
    chk('fa.seg = (tvBx > 1u || tvBy > 1u);' in txt, '入口 fa.seg 按 (bx>1||by>1) 置位')
    # 合入 B：名字与调用点
    chk('template <int DD, bool FP16>\n__aicore__ inline bool RadiusRunSegVec(' in txt,
        '合入 B：`RadiusRunSegVec<DD, FP16>` 模板头存在')
    chk('if (a.seg && a.bx > 1 && a.by > 0 && a.n >= 256) {' in txt, '合入 B：进臂门已去 `!FP16`')
    chk('RadiusRunSegVecF32' not in '\n'.join(l.split('//')[0] for l in txt.split('\n')),
        '旧名 `RadiusRunSegVecF32` 在**代码**里已无残留（注释提到改名是允许的）')


def main():
    print('=== v1950-clean-combo 专发对拍（入口 / bn 拓扑 / fp16 分段臂）===')
    exe_ref = compose('ref', False)
    exe_new = compose('new', True)
    rng = np.random.default_rng(20261128)

    # ---- E：入口快路（判题 µs 四格是 bn=20）----
    case_entry('E1-c1like', exe_ref, exe_new, rng, n=1024, m=75, d=3, k=32, r=3,
               by=1, py=[0, 75], ign=False, dtype='f32', half=4, bn=20)
    case_entry('E2-c1like-ign', exe_ref, exe_new, rng, n=1024, m=75, d=3, k=32, r=3,
               by=1, py=[0, 75], ign=True, dtype='f32', half=4, bn=20)
    case_entry('E3-c8like', exe_ref, exe_new, rng, n=512, m=40, d=2, k=32, r=4,
               by=4, py=[0, 10, 20, 30, 40], ign=False, dtype='f16', half=8, bn=20)
    case_entry('E4-c8like-ign', exe_ref, exe_new, rng, n=512, m=40, d=2, k=32, r=4,
               by=4, py=[0, 10, 20, 30, 40], ign=True, dtype='f16', half=8, bn=20)

    # ---- E-：门口负向（必须 fail-closed）----
    print('\n--- [E-] 入口门口负向用例（必须 FASTOK=0 且不进快路）---')
    for tag, n, m, d, k, r, px, py, dtype, bk in [
        ('N1-x并非32B对齐', 256, 16, 2, 32, 4, [0, 256], [0, 16], 'f32', 20),
        ('N2-out并非64B对齐', 256, 16, 2, 32, 4, [0, 256], [0, 16], 'f32', 20),
        ('N3-spin=1', 256, 16, 2, 32, 4, [0, 256], [0, 16], 'f32', 20),
        ('N4-n=2049', 2049, 16, 2, 32, 4, [0, 2049], [0, 16], 'f32', 20),
        ('N5-k=7', 256, 16, 2, 7, 4, [0, 256], [0, 16], 'f32', 20),
        ('N6-bx=2(c2形状)', 512, 16, 2, 32, 4, [0, 256, 512], [0, 16], 'f32', 20),
    ]:
        x, y = cloud(rng, n, d, 8), cloud(rng, m, d, 8)
        cf = os.path.join(OUTD, '_case_%s.txt' % tag.split('-')[0])
        write_case(cf, x, y, r, k, px, py, False, dtype)
        xoff = 8 if tag.startswith('N1') else 0
        ooff = 8 if tag.startswith('N2') else 0
        spin = 1 if tag.startswith('N3') else 0
        neg_gate(exe_new, tag, cf, bk, xoff=xoff, ooff=ooff, spin=spin, note=tag)
    # 正向对照：同一条 n=256/k=32 的形状在合法参数下必须放行
    x, y = cloud(rng, 256, 2, 8), cloud(rng, 16, 2, 8)
    cf = os.path.join(OUTD, '_case_N0.txt')
    write_case(cf, x, y, 4, 32, [0, 256], [0, 16], False, 'f32')
    rc, st, err = run(exe_new, cf, os.path.join(OUTD, '_out_N0.txt'), 1, 20)
    chk(st.get('fastok') == 1 and rc == 0, '正向对照：同形状合法参数下 FASTOK=1 且 rc=0')

    # ---- C：cells 臂（判题 ms 三格是 bn=40）----
    case_arm('C1-c4like', exe_ref, exe_new, rng, n=16384, m=600, d=2, k=64, r=5,
             px=[0, 16384], py=[0, 600], ign=False, dtype='f32', half=64, bn=40, mode=2,
             use_gold=True, title='cells 臂')
    case_arm('C2-c5like', exe_ref, exe_new, rng, n=57344, m=520, d=3, k=64, r=3,
             px=[0, 57344], py=[0, 520], ign=False, dtype='f16', half=16, bn=40, mode=2,
             use_gold=True, title='cells 臂（fp16·D3·n 落在 c5 分箱）')

    # ---- S：`FP16 ∧ seg ∧ bx>1`（v1950 合入 B）----
    case_arm('S1-f16-bx3', exe_ref, exe_new, rng, n=4096, m=200, d=3, k=32, r=3,
             px=[0, 1300, 2700, 4096], py=[0, 110, 200], ign=False, dtype='f16', half=8,
             bn=40, mode=3, use_gold=False, title='分段向量臂 fp16 ∧ bx>1')
    case_arm('S2-f16-bx2-ign', exe_ref, exe_new, rng, n=4096, m=200, d=2, k=16, r=3,
             px=[0, 2000, 4096], py=[0, 60, 140, 200], ign=True, dtype='f16', half=16,
             bn=40, mode=3, use_gold=False, title='分段向量臂 fp16 ∧ bx>1 ∧ ignSame')

    # ---- M：元数据 ----
    meta()

    print('\n=== 汇总：%d 项失败 ===' % len(FAILS))
    for f in FAILS:
        print('  FAIL ' + f)
    print('RESULT:', 'PASS' if not FAILS else 'FAIL')
    return 0 if not FAILS else 1


if __name__ == '__main__':
    sys.exit(main())
