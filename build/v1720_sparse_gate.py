# -*- coding: utf-8 -*-
"""build/v1720_sparse_gate.py —— 判题真实稀疏密度与边界的 bn=40 本地对拍与轻量插桩门禁。

用法：
    python -X utf8 -B build\\v1720_sparse_gate.py <pkg_name> [--ref=v940-c2vec] [--bn=40] [--probe]

功能：
  1. 构造 5 个连续均匀浮点盒 [0, side)^D 的 bn=40 用例（避开 0.5 格点离散化坑）：
     - c4-sparse-h37-k64  : D=2, f32, n=20480, m=6000, k=64, r=2.0, ign=0, side=82.70
     - c4-sparse-ign-k64  : D=2, f32, n=20480, m=6000, k=64, r=2.0, ign=1, side=82.70 (y 半数取自 x，真实触发 id==i)
     - c4-sparse-zero-mix : D=2, f32, n=20480, m=4096, k=64, r=0.5, ign=0, side=82.70
     - c5-sparse-f16-k64  : D=3, f16, n=61440, m=5100, k=64, r=2.0, ign=0, side=37.15
     - c4-dense-k64       : D=2, f32, n=20480, m=4096, k=64, r=3.5, ign=0, side=82.70
  2. 两重逐字节对拍：
     - 同包 A（标量链）vs B（RADIUS_HAVE_VEC=1）；
     - 若指定 --ref=<ref_pkg>，再做 <pkg_name> B vs <ref_pkg> B 逐字节对拍；
     - 打印实测 h_min / h_med / h_mean / h_max 与 h<k 占比，以及 PASS/FAIL。
  3. 可选 --probe 模式（仅在内存中给 <pkg_name>/op_kernel/radius.cpp 副本插桩，绝不修改 ops/ 磁盘文件）：
     - 统计进入 cells 臂的核数、Σnq（校验 Σnq == m）；
     - 自动检测 hitCnt（如 v1720-partrow-q8）或 RadiusCellRows2（多 cell 融合包），
       统计并打印 tile_hits、wr==0、wr<kk 稀疏、wr==kk 稠密、标量回退次数等。
"""
import argparse
import importlib.util
import io
import os
import re
import subprocess
import sys
import tempfile
import zlib

import numpy as np

try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
AB_PATH = os.path.join(HERE, 'research', '2dtile', 'ab2dt.py')


def _load_ab2dt():
    spec = importlib.util.spec_from_file_location('ab2dt', AB_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ab = _load_ab2dt()


# 5 个覆盖判题真实稀疏密度与边界的测试用例
# (name, d, dtype, n, m, k, r, ign, side, copy_half_from_x)
CASES = [
    ('c4-sparse-h37-k64',  2, 'f32', 20480, 6000, 64, 2.0, False, 82.70, False),
    ('c4-sparse-ign-k64',  2, 'f32', 20480, 6000, 64, 2.0, True,  82.70, True),
    ('c4-sparse-zero-mix', 2, 'f32', 20480, 4096, 64, 0.5, False, 82.70, False),
    ('c5-sparse-f16-k64',  3, 'f16', 61440, 5100, 64, 2.0, False, 37.15, False),
    ('c4-dense-k64',       2, 'f32', 20480, 4096, 64, 3.5, False, 82.70, False),
]


def mk_case(name, d, dtype, n, m, k, r, ign, side, copy_half_from_x):
    seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 17
    rng = np.random.default_rng(seed)
    gx = (rng.random((n, d)) * side).astype(np.float32)
    gy = (rng.random((m, d)) * side).astype(np.float32)
    if copy_half_from_x:
        # 令 y 的偶数行直接取自 x 同下标行，确保真实触发 id == i
        lim = min(n, m)
        gy[0:lim:2] = gx[0:lim:2]
    if dtype == 'f16':
        # radius_ref.dump_case 要求 fp16 坐标必须可精确表示
        gx = gx.astype(np.float16).astype(np.float32)
        gy = gy.astype(np.float16).astype(np.float32)
    return ab.REF._mk_case(gx, gy, r, k, [0, n], [0, m], ignore_same=ign, dtype=dtype)


def hits_per_query(c, chunk=128):
    """按内核同一 fp32 谓词 Σ_d(x_d - y_d)^2 <= r^2 统计逐查询真实命中数。"""
    dt = np.float16 if c.dtype == 'f16' else np.float32
    x = c.x.astype(dt).astype(np.float32)
    y = c.y.astype(dt).astype(np.float32)
    r2 = np.float32(c.r) * np.float32(c.r)
    m, n = y.shape[0], x.shape[0]
    out = np.zeros(m, dtype=np.int64)
    for s in range(0, m, chunk):
        e = min(m, s + chunk)
        yy = y[s:e]
        dist = np.zeros((e - s, n), dtype=np.float32)
        for dim in range(x.shape[1]):
            v = yy[:, dim:dim + 1] - x[None, :, dim]
            v = v * v
            dist = dist + v if dim else v
        hit = (dist <= r2)
        if c.ignore_same:
            rows = np.arange(s, e)
            valid = rows < n
            if np.any(valid):
                hit[np.nonzero(valid)[0], rows[valid]] = False
        out[s:e] = hit.sum(axis=1)
    return out


# ------------------------------------------------------------------ 内存插桩（--probe）
SG_PROBE_HEADER = r"""
struct SGProbeStats {
    long long cores_cells = 0;
    long long grp_calls = 0;
    long long sum_nq = 0;
    long long rows1_calls = 0;
    long long rows2_calls = 0;
    long long exact_calls = 0;
    long long q_eval = 0;
    long long tile_hits = 0;
    long long wr_zero = 0;
    long long wr_sparse = 0;
    long long wr_dense = 0;
    long long scalar_fallback = 0;
    ~SGProbeStats() {
        std::fprintf(stderr,
            "[SG] cores_cells=%lld grp_calls=%lld sum_nq=%lld rows1=%lld rows2=%lld "
            "exact=%lld q_eval=%lld tile_hits=%lld wr0=%lld wr_sparse=%lld wr_dense=%lld scalar_fb=%lld\n",
            cores_cells, grp_calls, sum_nq, rows1_calls, rows2_calls,
            exact_calls, q_eval, tile_hits, wr_zero, wr_sparse, wr_dense, scalar_fallback);
    }
};
static SGProbeStats g_sg;
"""


def _find_func_span(src, func_name):
    """定位函数定义体 { ... } 的起止索引 (body_open, body_close)，找不到返回 None。"""
    pat = re.compile(r'\b' + re.escape(func_name) + r'\s*\([^;{]*\)\s*\{', re.S)
    m = pat.search(src)
    if not m:
        return None
    start = m.end() - 1  # 指向 '{'
    depth = 0
    i = start
    n = len(src)
    in_str = False
    in_line_cmt = False
    in_blk_cmt = False
    while i < n:
        ch = src[i]
        nxt = src[i + 1] if i + 1 < n else ''
        if in_line_cmt:
            if ch == '\n':
                in_line_cmt = False
        elif in_blk_cmt:
            if ch == '*' and nxt == '/':
                in_blk_cmt = False
                i += 1
        elif in_str:
            if ch == '\\':
                i += 1
            elif ch == '"':
                in_str = False
        else:
            if ch == '/' and nxt == '/':
                in_line_cmt = True
                i += 1
            elif ch == '/' and nxt == '*':
                in_blk_cmt = True
                i += 1
            elif ch == '"':
                in_str = True
            elif ch == '{':
                depth += 1
            elif ch == '}':
                depth -= 1
                if depth == 0:
                    return (start, i)
        i += 1
    return None


def instrument_core(core):
    """在内存中给 radius.cpp 的 core 段做轻量插桩，返回 (instrumented_core, meta_dict)。"""
    has_hitcnt = ('hitCnt' in core)
    has_rows2 = ('RadiusCellRows2' in core)
    hooks = []

    # 1. 进入 cells 臂的核数（在 RadiusQueryCells 里的 RadiusCellUB u; 之后）
    anchor_ub = 'RadiusCellUB u;'
    if core.count(anchor_ub) == 1:
        core = core.replace(anchor_ub, anchor_ub + ' ++g_sg.cores_cells;', 1)
        hooks.append('cores_cells')

    # 2. RadiusCellGroup 入口统计 grp_calls 与 Σnq
    span_grp = _find_func_span(core, 'RadiusCellGroup')
    if span_grp is not None:
        o, _ = span_grp
        core = core[:o + 1] + ' ++g_sg.grp_calls; g_sg.sum_nq += (long long)nq;' + core[o + 1:]
        hooks.append('sum_nq')

    # 3. RadiusCellRows / RadiusCellRows2 统计
    span_r1 = _find_func_span(core, 'RadiusCellRows')
    if span_r1 is not None:
        o, _ = span_r1
        core = core[:o + 1] + ' ++g_sg.rows1_calls;' + core[o + 1:]
        hooks.append('rows1')
    if has_rows2:
        span_r2 = _find_func_span(core, 'RadiusCellRows2')
        if span_r2 is not None:
            o, _ = span_r2
            core = core[:o + 1] + ' ++g_sg.rows2_calls;' + core[o + 1:]
            hooks.append('rows2')

    # 4. RadiusCellExact 内部精细插桩（仅作用于 RadiusCellExact 函数体内）
    span_ex = _find_func_span(core, 'RadiusCellExact')
    if span_ex is not None:
        o, c = span_ex
        body = core[o:c + 1]

        # 4a. 函数调用计数
        body = '{ ++g_sg.exact_calls;' + body[1:]
        hooks.append('exact_calls')

        # 4b. GatherMask 压实后统计 q_eval 与 wr==0（nh==0）
        pat_gm = re.compile(
            r'(GatherMask\s*\(\s*u\.hits[^;]*,\s*([A-Za-z_]\w*)\s*\)\s*;)',
            re.S,
        )
        gm_hits = [0]

        def _repl_gm(m):
            gm_hits[0] += 1
            nh_var = m.group(2)
            return m.group(1) + (
                ' { ++g_sg.q_eval; if ((int)(%s) == 0) { ++g_sg.wr_zero; } }' % nh_var
            )

        body = pat_gm.sub(_repl_gm, body)
        if gm_hits[0] > 0:
            hooks.append('q_eval/wr0(%d)' % gm_hits[0])

        # 4c. DataCopyPad(g1, ...) 统计 tile_hits、wr_sparse (0<wr<kk)、wr_dense (wr==kk)
        pat_dma = re.compile(
            r'(DataCopyPad\s*\(\s*g1\s*,[^,]+,\s*\{\s*1\s*,\s*([^,}]+)[^;]*\)\s*;)',
            re.S,
        )
        dma_hits = [0]

        def _repl_dma(m):
            dma_hits[0] += 1
            bytes_expr = m.group(2).strip()
            return m.group(1) + (
                ' { uint32_t _sg_wr = (uint32_t)(%s) / 8u; ++g_sg.tile_hits;'
                ' if (_sg_wr >= (uint32_t)a.k) { ++g_sg.wr_dense; }'
                ' else if (_sg_wr > 0u) { ++g_sg.wr_sparse; } }' % bytes_expr
            )

        body = pat_dma.sub(_repl_dma, body)
        if dma_hits[0] == 0:
            # 回退匹配：若 DataCopyExtParams 通过局部变量传入
            pat_dma2 = re.compile(r'(DataCopyPad\s*\(\s*g1\s*,[^;]*\)\s*;)', re.S)
            body, cnt2 = pat_dma2.subn(r'\1 { ++g_sg.tile_hits; }', body)
            dma_hits[0] = cnt2
        if dma_hits[0] > 0:
            hooks.append('dma_fast(%d)' % dma_hits[0])

        # 4d. 标量回退循环（for (int j=0; j<(int)nh && count<a.k; ++j) { ... }）
        pat_sf = re.compile(
            r'(for\s*\(\s*int\s+(\w+)\s*=\s*0\s*;\s*\2\s*<[^;]*&&[^;]*<\s*a\.k\s*;\s*\+\+\2\s*\)\s*\{)',
            re.S,
        )
        sf_hits = [0]

        def _repl_sf(m):
            sf_hits[0] += 1
            jvar = m.group(2)
            return m.group(1) + (' if (%s == 0) { ++g_sg.scalar_fallback; }' % jvar)

        body = pat_sf.sub(_repl_sf, body)
        if sf_hits[0] > 0:
            hooks.append('scalar_fb(%d)' % sf_hits[0])

        core = core[:o] + body + core[c + 1:]

    meta = dict(has_hitcnt=has_hitcnt, has_rows2=has_rows2, hooks=hooks)
    return core, meta


def parse_probe(err):
    for ln in (err or '').splitlines():
        ln = ln.strip()
        if ln.startswith('[SG] '):
            kv = {}
            for tok in ln[5:].split():
                if '=' in tok:
                    k, v = tok.split('=', 1)
                    try:
                        kv[k] = int(v)
                    except ValueError:
                        kv[k] = v
            return kv
    return None


def compose(pkg_name, vec, tag, workdir, probe=False):
    kernel = os.path.join(ROOT, 'ops', 'radius', pkg_name, 'op_kernel', 'radius.cpp')
    if not os.path.isfile(kernel):
        raise SystemExit('找不到内核文件: %s' % kernel)
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(kernel)
    meta = None
    if probe:
        core, meta = instrument_core(core)

    parts = [
        '// 自动生成，勿手改（build/v1720_sparse_gate.py） %s %s' % (pkg_name, tag),
        ab.SIM.PRELUDE,
        ab.SIM.HELPER,
        ab.SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        SG_PROBE_HEADER if probe else '',
        '#define RADIUS_HAVE_VEC 1' if vec else '// A 列：标量链',
        core,
        drv,
    ]
    safe_pkg = re.sub(r'[^A-Za-z0-9_.-]+', '_', pkg_name)
    tu = os.path.join(workdir, '_tu_%s_%s.cpp' % (safe_pkg, tag))
    exe = os.path.join(workdir, '_%s_%s.exe' % (safe_pkg, tag))
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    p = subprocess.run(
        [ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
        capture_output=True, text=True, encoding='utf-8', errors='replace',
    )
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s %s' % (pkg_name, tag))
    return exe, meta


def first_diff_offset(a, b):
    lim = min(len(a), len(b))
    for i in range(lim):
        if a[i] != b[i]:
            return i
    return lim


def main():
    ap = argparse.ArgumentParser(
        description='判题真实稀疏密度与边界的 bn=40 本地对拍与插桩脚本',
    )
    ap.add_argument('pkg_name', help='待测包名（ops/radius/<pkg_name>）')
    ap.add_argument('--ref', default=None, help='可选参考包名（如 v940-c2vec），做 B vs ref-B 逐字节对拍')
    ap.add_argument('--bn', type=int, default=40, help='模拟 blockDim（默认 40）')
    ap.add_argument('--probe', action='store_true', help='内存轻量插桩统计 cells 臂与快速路径触发次数')
    args = ap.parse_args()

    pkg = args.pkg_name
    ref_pkg = args.ref
    bn = args.bn
    probe = args.probe

    print('== v1720_sparse_gate · pkg=%s%s · bn=%d%s ==' % (
        pkg,
        (' · ref=%s' % ref_pkg) if ref_pkg else '',
        bn,
        ' · PROBE' if probe else '',
    ))

    with tempfile.TemporaryDirectory(prefix='v1720_sg_') as workdir:
        ab.CASE = os.path.join(workdir, '_case_%d.txt' % os.getpid())

        exA, _ = compose(pkg, False, 'A', workdir, probe=False)
        exB, meta = compose(pkg, True, 'B', workdir, probe=probe)
        print('  编译 OK: %s (A/B%s)' % (pkg, '+probe' if probe else ''))
        if probe and meta is not None:
            print('  插桩特征: hitCnt=%s  RadiusCellRows2=%s  hooks=[%s]' % (
                meta['has_hitcnt'], meta['has_rows2'], ', '.join(meta['hooks']),
            ))

        exRefB = None
        if ref_pkg:
            exRefB, _ = compose(ref_pkg, True, 'RefB', workdir, probe=False)
            print('  编译 OK: %s (Ref-B)' % ref_pkg)

        print('')
        bad = 0
        for (name, d, dt, n, m, k, r, ign, side, copy_half) in CASES:
            c = mk_case(name, d, dt, n, m, k, r, ign, side, copy_half)
            h = hits_per_query(c)
            h_min = int(h.min())
            h_med = float(np.median(h))
            h_mean = float(h.mean())
            h_max = int(h.max())
            lt_k_pct = 100.0 * float((h < k).sum()) / float(m)
            z_cnt = int((h == 0).sum())

            oA = os.path.join(workdir, '%s.A.txt' % name)
            oB = os.path.join(workdir, '%s.B.txt' % name)
            rA, eA = ab.run(exA, c, oA, bn)
            rB, eB = ab.run(exB, c, oB, bn)

            rRef = None
            eRef = ''
            if exRefB is not None:
                oR = os.path.join(workdir, '%s.RefB.txt' % name)
                rRef, eRef = ab.run(exRefB, c, oR, bn)

            if rA is None or rB is None or (exRefB is not None and rRef is None):
                print('  %-20s FAIL (运行崩溃 A=%s B=%s Ref=%s)' % (
                    name, (eA or '')[:60], (eB or '')[:60], (eRef or '')[:60],
                ))
                bad += 1
                continue

            ok_ab = (rA == rB)
            ok_ref = True if exRefB is None else (rB == rRef)
            ok = ok_ab and ok_ref
            if not ok:
                bad += 1

            status = 'PASS' if ok else 'FAIL'
            diff_notes = []
            if not ok_ab:
                diff_notes.append('A!=B@%d' % first_diff_offset(rA, rB))
            if not ok_ref:
                diff_notes.append('B!=Ref@%d' % first_diff_offset(rB, rRef))
            extra = ('  [' + ', '.join(diff_notes) + ']') if diff_notes else ''

            ref_col = ('  B==Ref:%-5s' % ok_ref) if exRefB is not None else ''
            print('  %-20s %s  A==B:%-5s%s | h: min=%3d med=%5.1f mean=%6.2f max=%3d | h<k:%5.1f%% (h=0:%d)%s' % (
                name, status, ok_ab, ref_col, h_min, h_med, h_mean, h_max, lt_k_pct, z_cnt, extra,
            ))

            if probe:
                st = parse_probe(eB)
                if st is None:
                    print('    [PROBE] 未捕获到 [SG] 统计输出')
                else:
                    nq_ok = (st.get('sum_nq', -1) == m)
                    r2_str = ('  rows2=%d' % st.get('rows2', 0)) if (meta and meta['has_rows2']) else ''
                    print('    [PROBE] cells_cores=%d/%d  Σnq=%d/%d(%s)  grp=%d  exact=%d%s' % (
                        st.get('cores_cells', 0), bn,
                        st.get('sum_nq', 0), m, 'OK' if nq_ok else 'MISMATCH',
                        st.get('grp_calls', 0), st.get('exact', 0), r2_str,
                    ))
                    print('            q_eval=%d  tile_hits=%d  wr==0:%d  wr<kk:%d  wr==kk:%d  scalar_fb=%d' % (
                        st.get('q_eval', 0), st.get('tile_hits', 0),
                        st.get('wr0', 0), st.get('wr_sparse', 0),
                        st.get('wr_dense', 0), st.get('scalar_fb', 0),
                    ))

        print('')
        print('RESULT: %s  (%d/%d PASS)' % ('PASS' if bad == 0 else 'FAIL', len(CASES) - bad, len(CASES)))
        return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
