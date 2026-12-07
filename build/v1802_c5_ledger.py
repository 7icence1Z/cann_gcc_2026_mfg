# -*- coding: utf-8 -*-
"""v1802-c5lean 量账脚本（新建，非常设门禁）。

只做一件事：在判题拓扑 bn=40、真实 c5 形状上，把 cells 臂的每一类工作
（向量 op / lane、标量 UB 读写、GM 标量读、Gather、GatherMask、DMA、屏障）
逐项计数，并按 FACTS §17.1 的单价折算成 cycle/查询，与 222.454 us 对账。

不写 ops/、不改既有脚本、不发炮。用法：
    python -X utf8 -B build\\v1802_c5_ledger.py [包名 ...]
默认包名 = v1791-small-direct-gm。结果写到 build/_c5lean_ledger.txt。
"""
import io
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import v1720_sparse_gate as sg  # noqa: E402

ab = sg.ab
ROOT = sg.ROOT
CASE_NAME = 'c5-sparse-f16-k64'
BN = 40
REPORT = os.path.join(ROOT, 'build', '_c5lean_ledger.txt')
FREQ = 1.803e3  # MHz -> cycle/us  （FACTS L6010）
C5_US = 222.454  # v1791 判题 c5 读数

# ---------------------------------------------------------------- 计数器
LG_HEADER = r"""
struct LGStats {
    long long cells = 0;
    long long load_calls = 0, load_len = 0, bulk = 0;
    long long gath_calls = 0, gath_lanes = 0;
    long long rows_calls = 0, rows_size = 0, rows_slabs = 0, rows_al = 0;
    long long rows_loads = 0, rows_cmp = 0, rows_cmp_lanes = 0;
    long long rows_words = 0, rows_gmask = 0, rows_gmask_lanes = 0;
    long long grp_calls = 0, grp_q = 0, grp_slabs = 0, grp_al = 0, grp_loads = 0;
    long long grp_loadpt = 0, grp_loaddim = 0;
    long long grp_vec = 0, grp_vec_lanes = 0, grp_cmp = 0, grp_cmp_lanes = 0;
    long long grp_probe = 0, grp_gmask_plane = 0, grp_gmask_work = 0, grp_gmask_lanes = 0;
    long long grp_flush = 0, compacts = 0, used_sum = 0;
    long long ex_calls = 0, ex_q = 0, ex_used = 0, ex_al = 0, ex_used_max = 0;
    long long ex_vec = 0, ex_vec_lanes = 0, ex_cmp = 0, ex_gmask = 0, ex_gmask_lanes = 0;
    long long ex_tilegate = 0, ex_tile = 0, ex_rowget = 0;
    long long gs_pre = 0, gs_before_u = 0, gs_setup = 0, gs_rows = 0, gs_group = 0;
    long long gs_rr = 0, gs_c0 = 0, gs_cast = 0, cast_blocks = 0, cast_tot = 0, pad_n = 0;
    ~LGStats() {
        std::fprintf(stderr,
            "[LG] cells=%lld load_calls=%lld load_len=%lld bulk=%lld gath_calls=%lld gath_lanes=%lld\n",
            cells, load_calls, load_len, bulk, gath_calls, gath_lanes);
        std::fprintf(stderr,
            "[LG] rows_calls=%lld rows_size=%lld rows_slabs=%lld rows_al=%lld rows_loads=%lld "
            "rows_cmp=%lld rows_cmp_lanes=%lld rows_words=%lld rows_gmask=%lld rows_gmask_lanes=%lld\n",
            rows_calls, rows_size, rows_slabs, rows_al, rows_loads, rows_cmp, rows_cmp_lanes,
            rows_words, rows_gmask, rows_gmask_lanes);
        std::fprintf(stderr,
            "[LG] grp_calls=%lld grp_q=%lld grp_slabs=%lld grp_al=%lld grp_loads=%lld "
            "grp_loadpt=%lld grp_loaddim=%lld\n",
            grp_calls, grp_q, grp_slabs, grp_al, grp_loads, grp_loadpt, grp_loaddim);
        std::fprintf(stderr,
            "[LG] grp_vec=%lld grp_vec_lanes=%lld grp_cmp=%lld grp_cmp_lanes=%lld "
            "grp_probe=%lld grp_gmask_plane=%lld grp_gmask_work=%lld grp_gmask_lanes=%lld\n",
            grp_vec, grp_vec_lanes, grp_cmp, grp_cmp_lanes, grp_probe,
            grp_gmask_plane, grp_gmask_work, grp_gmask_lanes);
        std::fprintf(stderr,
            "[LG] grp_flush=%lld compacts=%lld used_sum=%lld\n",
            grp_flush, compacts, used_sum);
        std::fprintf(stderr,
            "[LG] ex_calls=%lld ex_q=%lld ex_used=%lld ex_al=%lld ex_used_max=%lld "
            "ex_vec=%lld ex_vec_lanes=%lld ex_cmp=%lld ex_gmask=%lld ex_gmask_lanes=%lld "
            "ex_tilegate=%lld ex_tile=%lld ex_rowget=%lld\n",
            ex_calls, ex_q, ex_used, ex_al, ex_used_max, ex_vec, ex_vec_lanes,
            ex_cmp, ex_gmask, ex_gmask_lanes, ex_tilegate, ex_tile, ex_rowget);
        std::fprintf(stderr,
            "[LG] gs_pre=%lld gs_before_u=%lld gs_setup=%lld gs_rows=%lld gs_group=%lld\n",
            gs_pre, gs_before_u, gs_setup, gs_rows, gs_group);
        std::fprintf(stderr, "[LG] gs_cast=%lld cast_blocks=%lld cast_tot=%lld pad_n=%lld\n",
            gs_cast, cast_blocks, cast_tot, pad_n);
    }
};
static LGStats g_lg;
"""

ANCHORS = [
    # (func, anchor, inserted, tag, mode)  mode: post=锚点语句之后 / pre=锚点语句之前
    ('RadiusCellLoad', 'int bulk = len & ~(FP16 ? 15 : 7);',
     ' ++g_lg.load_calls; g_lg.load_len += len; g_lg.bulk += bulk;', 'load', 'post'),
    ('RadiusCellLoad', 'for (int d=0; d<DD; ++d) { Gather(u.plane(d), u.raw, u.stride, 4u*d, (uint32_t)bulk); }',
     ' g_lg.gath_calls += DD; g_lg.gath_lanes += (long long)bulk*DD;', 'gath', 'post'),
    ('RadiusCellRows', 'RadiusCellLoad<DD,FP16>(u, a.y, epoch+st, len);',
     ' ++g_lg.rows_loads;', 'rows_load', 'post'),
    ('RadiusCellRows', 'int al = (len+63)&~63;',
     ' ++g_lg.rows_slabs; g_lg.rows_al += al;', 'rows_slab', 'post'),
    ('RadiusCellRows', 'CompareScalar(u.cut(2*d), u.plane(d), cuts[d][bin[d]], CMPMODE::LT, al);',
     ' ++g_lg.rows_cmp; g_lg.rows_cmp_lanes += al;', 'rows_cmp0', 'post'),
    ('RadiusCellRows', 'CompareScalar(u.cut(2*d+1), u.plane(d), cuts[d][bin[d]+1], CMPMODE::LT, al);',
     ' ++g_lg.rows_cmp; g_lg.rows_cmp_lanes += al;', 'rows_cmp1', 'post'),
    ('RadiusCellRows', 'for (int w=0; w<(len+63)/64; ++w) {',
     ' g_lg.rows_words += (len+63)/64;', 'rows_words', 'pre'),
    ('RadiusCellRows', 'GatherMask(u.hits, u.stride.ReinterpretCast<int32_t>(), words, true, (uint32_t)len, {1,1,0,0}, count);',
     ' ++g_lg.rows_gmask; g_lg.rows_gmask_lanes += len;', 'rows_gmask', 'post'),
    ('RadiusCellGroup', 'RadiusLoadPoint<DD,FP16>(a.y,epoch+u.rows.GetValue(first+q),p[0],p[1],p[2]);',
     ' ++g_lg.grp_loadpt; g_lg.grp_loaddim += DD;', 'grp_loadpt', 'post'),
    ('RadiusCellGroup', 'int al = (len+63)&~63;',
     ' ++g_lg.grp_slabs; g_lg.grp_al += al;', 'grp_slab', 'post'),
    ('RadiusCellGroup', 'RadiusCellLoad<DD,FP16>(u,a.x,st,len);',
     ' ++g_lg.grp_loads;', 'grp_load', 'post'),
    ('RadiusCellGroup', 'Maxs(v,u.plane(d),lo[d],al);',
     ' ++g_lg.grp_vec; g_lg.grp_vec_lanes += al;', 'grp_maxs', 'post'),
    ('RadiusCellGroup', 'Mins(v,v,hi[d],al);',
     ' ++g_lg.grp_vec; g_lg.grp_vec_lanes += al;', 'grp_mins', 'post'),
    ('RadiusCellGroup', 'Sub(u.work,u.plane(d),v,al);',
     ' ++g_lg.grp_vec; g_lg.grp_vec_lanes += al;', 'grp_sub', 'post'),
    ('RadiusCellGroup', 'Mul(v,u.work,u.work,al);',
     ' ++g_lg.grp_vec; g_lg.grp_vec_lanes += al;', 'grp_mul', 'post'),
    ('RadiusCellGroup', 'Add(u.dist,u.dist,v,al);',
     ' ++g_lg.grp_vec; g_lg.grp_vec_lanes += al;', 'grp_add', 'post'),
    ('RadiusCellGroup', 'Adds(u.work,u.serial,(float)st,al);',
     ' ++g_lg.grp_vec; g_lg.grp_vec_lanes += al;', 'grp_serial', 'post'),
    ('RadiusCellGroup', 'CompareScalar(u.mask,u.dist,a.r2,CMPMODE::LE,al);',
     ' ++g_lg.grp_cmp; g_lg.grp_cmp_lanes += al;', 'grp_cmp', 'post'),
    ('RadiusCellGroup', 'if (used > u.packet) {',
     ' ++g_lg.grp_probe;', 'grp_probe', 'post'),
    ('RadiusCellGroup', 'auto dest = u.packed(d)[used].ReinterpretCast<int32_t>();',
     ' ++g_lg.grp_gmask_plane; g_lg.grp_gmask_lanes += len;', 'grp_gmask_plane', 'post'),
    ('RadiusCellGroup', 'GatherMask(u.packed(3)[used].ReinterpretCast<int32_t>(),u.work.ReinterpretCast<int32_t>(),',
     '++g_lg.grp_gmask_work; g_lg.grp_gmask_lanes += len;\n            ', 'grp_gmask_work', 'pre'),
    ('RadiusCellGroup', 'if (!RadiusCellExact<DD>(a,u,epoch,first,nq,used,false))',
     ' ++g_lg.grp_flush;', 'grp_flush0', 'post'),
    ('RadiusCellGroup', 'if (!RadiusCellExact<DD>(a,u,epoch,first,nq,used,true))',
     ' ++g_lg.grp_flush;', 'grp_flush1', 'post'),
    ('RadiusCellGroup', 'int end = used+(int)count;',
     ' ++g_lg.compacts; g_lg.used_sum += (long long)end;', 'grp_end', 'post'),
    ('RadiusCellExact', 'const int al = (used+63)&~63;',
     ' ++g_lg.ex_calls; g_lg.ex_q += nq; g_lg.ex_used += used; g_lg.ex_al += al;'
     ' if (used > g_lg.ex_used_max) { g_lg.ex_used_max = used; }', 'ex_head', 'post'),
    ('RadiusCellExact', 'Adds(v, u.packed(d), -u.ys.GetValue(d*512+q), al);',
     ' ++g_lg.ex_vec; g_lg.ex_vec_lanes += al;', 'ex_adds', 'post'),
    ('RadiusCellExact', 'Mul(v,v,v,al);',
     ' ++g_lg.ex_vec; g_lg.ex_vec_lanes += al;', 'ex_mul', 'post'),
    ('RadiusCellExact', 'Add(u.dist,u.dist,v,al);',
     ' ++g_lg.ex_vec; g_lg.ex_vec_lanes += al;', 'ex_add', 'post'),
    ('RadiusCellExact', 'CompareScalar(u.mask,u.dist,a.r2,CMPMODE::LE,al);',
     ' ++g_lg.ex_vec; g_lg.ex_vec_lanes += al; ++g_lg.ex_cmp;', 'ex_cmp', 'post'),
    ('RadiusCellExact', 'uint64_t nh = 0;',
     ' ++g_lg.ex_gmask; g_lg.ex_gmask_lanes += used;', 'ex_gmask', 'post'),
    ('RadiusCellExact', 'if (canTile && count == 0 && ((int)nh >= kk || isLast)) {',
     ' ++g_lg.ex_tilegate;', 'ex_tilegate', 'post'),
    ('RadiusCellExact', 'hitQq[hitCnt] = qq;',
     ' ++g_lg.ex_tile;', 'ex_tile', 'post'),
    ('RadiusCellExact', 'int64_t i = epoch + u.rows.GetValue(first+q);',
     ' ++g_lg.ex_rowget;', 'ex_rowget', 'post'),
    ('RadiusCellExact', 'Cast(u.o0tie, u.i32tie, RoundMode::CAST_NONE, tot);',
     ' g_lg.gs_c0 = g_n_get+g_n_set;', 'ex_cast_pre', 'pre'),
    ('RadiusCellExact', 'Cast(u.o1tie, u.cvtie, RoundMode::CAST_NONE, tot);',
     ' g_lg.gs_cast += (g_n_get+g_n_set) - g_lg.gs_c0; ++g_lg.cast_blocks;'
     ' g_lg.cast_tot += tot;', 'ex_cast', 'post'),
    ('RadiusCellExact', 'for (int j = wr; j < wr8; ++j) {',
     ' g_lg.pad_n += (long long)(wr8-wr);', 'ex_pad', 'pre'),
    ('RadiusQueryCells', 'RadiusCellUB u;',
     ' ++g_lg.cells; g_lg.gs_before_u += (g_n_get+g_n_set) - g_lg.gs_rr; g_lg.gs_rr = g_n_get+g_n_set;',
     'cells', 'post'),
    ('RadiusQueryCells', 'for (int cell=0; cell<nc; ++cell) {',
     ' g_lg.gs_setup += (g_n_get+g_n_set) - g_lg.gs_rr; g_lg.gs_rr = g_n_get+g_n_set;',
     'qc_setup', 'pre'),
    ('RadiusQueryCells', 'int size=RadiusCellRows<DD,FP16>(a,u,epoch,length,bin,width,cuts);',
     ' ++g_lg.rows_calls; g_lg.rows_size += size; g_lg.gs_rows += (g_n_get+g_n_set)-g_lg.gs_rr;'
     ' g_lg.gs_rr = g_n_get+g_n_set;', 'rows_call', 'post'),
    ('RadiusQueryCells', 'int size=RadiusCellRows<DD,FP16>(a,u,epoch,length,bin,width,cuts);',
     ' g_lg.gs_rr = g_n_get+g_n_set;', 'rows_call_pre', 'pre'),
    ('RadiusQueryCells', 'RadiusCellGroup<DD,FP16>(a,u,epoch,first,size-first<512 ? size-first : 512);',
     ' ++g_lg.grp_calls; g_lg.grp_q += (size-first<512 ? size-first : 512);'
     ' g_lg.gs_group += (g_n_get+g_n_set)-g_lg.gs_rr; g_lg.gs_rr = g_n_get+g_n_set;',
     'grp_call', 'post'),
    ('RadiusQueryCells', 'RadiusCellGroup<DD,FP16>(a,u,epoch,first,size-first<512 ? size-first : 512);',
     ' g_lg.gs_rr = g_n_get+g_n_set;', 'grp_call_pre', 'pre'),
    ('RadiusQueryCells', '', ' g_lg.gs_pre += (g_n_get+g_n_set) - g_lg.gs_rr; g_lg.gs_rr = g_n_get+g_n_set;',
     'qc_head', 'head'),
    ('RadiusRunRange', '', ' g_lg.gs_rr = g_n_get+g_n_set;', 'rr_head', 'head'),
]


def instrument(core):
    hooks = []
    for func, anchor, text, tag, mode in ANCHORS:
        span = sg._find_func_span(core, func)
        if span is None:
            raise SystemExit('找不到函数 %s' % func)
        o, c = span
        body = core[o:c + 1]
        if mode == 'head':
            brace = body.find('{')
            if brace < 0:
                raise SystemExit('函数无左花括号 %s' % func)
            body = body[:brace + 1] + text + body[brace + 1:]
            core = core[:o] + body + core[c + 1:]
            hooks.append('%s head' % tag)
            continue
        n = body.count(anchor)
        if n == 0:
            raise SystemExit('锚点丢失 [%s] %s -> %s' % (tag, func, anchor[:60]))
        rep = text + anchor if mode == 'pre' else anchor + text
        body = body.replace(anchor, rep)
        core = core[:o] + body + core[c + 1:]
        hooks.append('%s x%d' % (tag, n))
    return core, dict(hooks=hooks)


def parse_lg(err):
    kv = {}
    for ln in (err or '').splitlines():
        ln = ln.strip()
        if ln.startswith('[LG] '):
            for tok in ln[5:].split():
                if '=' in tok:
                    k, v = tok.split('=', 1)
                    try:
                        kv[k] = int(v)
                    except ValueError:
                        kv[k] = v
    return kv


def parse_all(err):
    """ab.parse_stat 只认 `STAT ` 前缀 ⇒ ST2/ST3 会静默丢字段，这里自己全收。"""
    kv = {}
    for ln in (err or '').splitlines():
        ln = ln.strip()
        for pre in ('STAT ', 'ST2 ', 'ST3 '):
            if ln.startswith(pre):
                for tok in ln[len(pre):].split():
                    if '=' in tok:
                        k, v = tok.split('=', 1)
                        try:
                            kv[k] = int(v)
                        except ValueError:
                            kv[k] = v
    return kv


def op_price(al):
    """单个向量 op 的 cycle 价（FACTS §17.1 现行口径）。"""
    return max(73.0, 0.036 * al)


def main():
    pkgs = sys.argv[1:] or ['v1791-small-direct-gm']
    case_t = [c for c in sg.CASES if c[0] == CASE_NAME][0]
    case = sg.mk_case(*case_t)
    m = case_t[4]
    n = case_t[3]

    out = []
    out.append('# v1802-c5lean 量账（bn=%d, case=%s: n=%d m=%d D=%d k=%d fp16, h=%.2f）'
               % (BN, CASE_NAME, n, m, case_t[1], case_t[5], case_t[8]))
    out.append('# 单价：向量 op = max(73, 0.036*al)；Gather = 1.19/lane；'
               'GatherMask = 1/32 per lane（另加 73 地板）；UB 标量 7.4；GM 标量读 73；屏障 1.04')
    out.append('# 频率 %.3f GHz（FACTS L6010）；v1791 判题 c5 = %.3f us' % (FREQ / 1e3, C5_US))

    work = tempfile.mkdtemp(prefix='c5lean_')
    for pkg in pkgs:
        sg.SG_PROBE_HEADER = LG_HEADER
        sg.instrument_core = instrument
        exe, meta = sg.compose(pkg, True, 'lg', work, probe=True)
        outf = os.path.join(work, '_out_%s.txt' % pkg)
        raw, err = ab.run(exe, case, outf, bn=BN)
        if raw is None:
            out.append('## %s  CRASH: %s' % (pkg, err[:400]))
            continue
        st = parse_all(err)
        lg = parse_lg(err)
        if not lg:
            out.append('## %s  无 [LG] 输出' % pkg)
            continue
        out.extend(render(pkg, meta, st, lg, m, BN))
    io.open(REPORT, 'w', encoding='utf-8', newline='\n').write('\n'.join(out) + '\n')
    print('wrote %s (%d lines)' % (REPORT, len(out)))


def render(pkg, meta, st, lg, m, bn):
    nq_core = m / float(bn)          # 每核查询数
    nload_core = lg['load_calls'] / float(bn)
    out = []
    out.append('')
    out.append('## %s   hooks=%s' % (pkg, ','.join(meta['hooks'])))
    out.append('')
    out.append('| 计数器 | 核内合计 | 每核 | 每查询 |')
    out.append('|---|---:|---:|---:|')
    keys = ['cells', 'load_calls', 'bulk', 'gath_calls', 'gath_lanes',
            'rows_calls', 'rows_size', 'rows_slabs', 'rows_al', 'rows_cmp',
            'rows_words', 'rows_gmask', 'grp_calls', 'grp_q', 'grp_slabs', 'grp_al',
            'grp_loadpt', 'grp_loaddim', 'grp_vec', 'grp_cmp', 'grp_probe',
            'grp_gmask_plane', 'grp_gmask_work', 'grp_flush', 'compacts', 'used_sum',
            'ex_calls', 'ex_q', 'ex_used', 'ex_used_max', 'ex_vec', 'ex_gmask',
            'ex_tilegate', 'ex_tile', 'ex_rowget',
            'gs_pre', 'gs_before_u', 'gs_setup', 'gs_rows', 'gs_group',
            'gs_cast', 'cast_blocks', 'cast_tot', 'pad_n']
    for k in keys:
        v = lg.get(k, 0)
        out.append('| %s | %d | %.1f | %.3f |' % (k, v, v / float(bn), v / float(m)))
    out.append('')
    # 校验
    out.append('**校验**：Σnq(grp_q) = %d，m = %d ⇒ %s'
               % (lg['grp_q'], m, 'OK' if lg['grp_q'] == m else 'MISMATCH'))
    out.append('**每核**：cells=%.1f loads=%.1f rows_calls=%.2f exact_calls=%.2f '
               'q/核=%.2f al(Group)/slab=%.1f'
               % (lg['cells'] / bn, nload_core, lg['rows_calls'] / bn,
                  lg['ex_calls'] / bn, nq_core,
                  lg['grp_al'] / max(1, lg['grp_slabs'])))
    out.append('**shim 计次**：vec=%d get=%d set=%d bar=%d gath=%d gmsk=%d cmp=%d '
               'gmGet=%d dcElem=%d dcCalls=%d'
               % (st.get('vec', 0), st.get('get', 0), st.get('set', 0), st.get('bar', 0),
                  st.get('gath', 0), st.get('gmsk', 0), st.get('cmp', 0),
                  st.get('getGM', 0), st.get('dc', 0), st.get('dcCalls', 0)))
    out.append('')

    # ---- 逐项 cycle 账
    def per_q(cycles):
        return cycles / float(m)

    def per_c(cycles):
        return cycles / float(bn)

    gal = lg['grp_al'] / max(1, lg['grp_slabs'])       # 点扫描 slab 的 al
    ral = lg['rows_al'] / max(1, lg['rows_slabs'])
    eal = lg['ex_al'] / max(1, lg['ex_calls'])
    items = []

    # ① 解交错 Gather（每 slab DD 次，每次 bulk lane）
    g_cyc = lg['gath_lanes'] * 1.19
    items.append(('① 解交错 Gather(1.19/lane)', lg['gath_calls'], lg['gath_lanes'], g_cyc))
    # ② 点扫描盒距离向量 op（Group）
    gv = lg['grp_vec'] * op_price(gal)
    items.append(('② 盒距离向量 op(Group)', lg['grp_vec'], lg['grp_vec_lanes'], gv))
    # ③ Group CompareScalar
    gc = lg['grp_cmp'] * op_price(gal)
    items.append(('③ 盒距离 CompareScalar', lg['grp_cmp'], lg['grp_cmp_lanes'], gc))
    # ④ Group GatherMask（3 平面 + 1 serial 压实 + 探针）
    gm_lanes = lg['grp_gmask_lanes']
    gmc = (lg['grp_gmask_plane'] + lg['grp_gmask_work']) * 73.0 + gm_lanes / 32.0
    items.append(('④ Group 压实 GatherMask', lg['grp_gmask_plane'] + lg['grp_gmask_work'],
                  gm_lanes, gmc))
    items.append(('④b Group 探针 GatherMask', lg['grp_probe'], 0, lg['grp_probe'] * 73.0))
    # ⑤ Rows
    rc = lg['rows_cmp'] * op_price(ral) + lg['rows_gmask'] * 73.0 \
        + lg['rows_gmask_lanes'] / 32.0 + lg['rows_words'] * 15.5
    items.append(('⑤ RadiusCellRows(给定+压实+字扫)', lg['rows_cmp'] + lg['rows_gmask'],
                  lg['rows_cmp_lanes'], rc))
    # ⑥ RadiusCellExact 向量 + 压实
    ec = lg['ex_vec'] * op_price(eal) + lg['ex_gmask'] * 73.0 + lg['ex_gmask_lanes'] / 32.0
    items.append(('⑥ RadiusCellExact 向量+压实', lg['ex_vec'] + lg['ex_gmask'],
                  lg['ex_vec_lanes'], ec))
    # ⑦ GM 标量读（Group 每查询 DD 次、Exact rows 读、Rows 的 GetValue(row)）
    gm_reads = lg['grp_loaddim'] + lg['ex_rowget'] * 1
    items.append(('⑦ GM 标量读(73/次, Group 坐标 + rows 取行)', gm_reads, 0, gm_reads * 73.0))
    # ⑧ UB 标量读写（shim get/set 计次；扣掉 Cast(int64<-int32) 的桩内逐元素展开）
    gs_all = st.get('get', 0) + st.get('set', 0)
    gs_real = gs_all - lg['gs_cast']
    ub = gs_real * 7.4
    items.append(('⑧ UB 标量 get/set(7.4)【已扣桩内 Cast 展开】', gs_real, 0, ub))
    # ⑧b 3 条 Cast(int64<-int32) 整行展宽（真机 = 3 条向量指令/q0 块）
    cast_ops = lg['cast_blocks'] * 3
    items.append(('⑧b Exact 3x Cast 展宽(真机向量指令)', cast_ops, lg['cast_tot'] * 2,
                  cast_ops * op_price(512.0)))
    # ⑨ DMA
    dc = st.get('dc', 0)
    items.append(('⑨ DMA 元素(UB 231.5 B/cyc ⇒ 0.0173 cyc/元素)', st.get('dcCalls', 0), dc,
                  dc * 4.0 / 231.5 + st.get('dcCalls', 0) * 20.0))
    # ⑩ 屏障
    items.append(('⑩ PipeBarrier(1.04)', st.get('bar', 0), 0, st.get('bar', 0) * 1.04))

    tot = sum(i[3] for i in items)
    items.sort(key=lambda x: -x[3])
    out.append('### 逐项 cycle 账（按占比排序）')
    out.append('')
    out.append('| 项 | 次数/核 | lane/核 | cycle/核 | cycle/查询 | 占模型 |')
    out.append('|---|---:|---:|---:|---:|---:|')
    for name, cnt, lanes, cyc in items:
        out.append('| %s | %.1f | %.0f | %.0f | %.0f | %.1f%% |'
                   % (name, cnt / float(bn), lanes / float(bn), cyc / bn, per_q(cyc),
                      100.0 * cyc / tot if tot else 0.0))
    out.append('| **模型合计** | | | %.0f | %.0f | 100%% |'
               % (tot / bn, per_q(tot)))
    meas = C5_US * FREQ  # cycle/核
    out.append('')
    out.append('**对账**：判题 c5 %.3f us × %.1f cycle/us = **%.0f cycle/核**；'
               '模型合计 %.0f ⇒ 残差 %+.1f%%（模型/实测）'
               % (C5_US, FREQ, meas, tot / bn, 100.0 * (tot / bn / meas - 1.0)))
    out.append('**每查询实测**：%.0f cycle（%.0f/%.0f=%.2f 查询/核）'
               % (meas / (m / float(bn)), meas, m, m / float(bn)))
    return out


if __name__ == '__main__':
    main()
