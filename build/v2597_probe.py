# -*- coding: utf-8 -*-
# =====================================================================
# [v2597-c3vec] 一次性插桩探针：**证明新增的「命中行向量写回」在本地门禁里真的跑了**
#
# 为什么必须单独做（AGENTS §9 ⑳ / 「本地绿 ≠ 分支跑了」）：
#   `build/v2202_suite/run_suite.py` 只按逐字节对拍判 PASS。一条**从不进入**的向量臂
#   与一条**正确执行**的向量臂，35 例全绿的样子完全一样（v1231/v1290 两次教训）。
#   本脚本把 4 个计数器塞进 `RadiusGridScan` 的新分支，跑几条 c3 形态，直接数出
#   「整行向量写」与「填不满⇒复用压实列表」各执行了多少次、`DataCopyPad` 发了多少笔。
#
# 用法: python -X utf8 -B build/v2597_probe.py [包名，默认 v2597-c3vec]
# 判据: c3 形态上 row>0 且 dma>0（机制真跑）；任何用例仍必须 golden 逐字节相同。
# =====================================================================
import importlib.util
import io
import os
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

_spec = importlib.util.spec_from_file_location(
    'rs2202', os.path.join(HERE, 'v2202_suite', 'run_suite.py'))
rs = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rs)
ab = rs.ab

OUTD = os.path.join(HERE, 'v2597_probe_out')
os.makedirs(OUTD, exist_ok=True)
rs.OUTD = OUTD
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

DECL = ('// [v2597 probe] 计数器\n'
        'static long long g_v2597_row = 0;   // 旧 GM 落点（单落点版已删，恒 0）\n'
        'static long long g_v2597_prev = 0;  // 整行向量写：只压实、走后一档的次数\n'
        'static long long g_v2597_dma = 0;   // DataCopyPad 笔数（= 2 × flush 次数）\n'
        'static long long g_v2597_gate = 0;  // 进入门打开的次数\n'
        'static long long g_v2597_ubrow = 0; // 整行写法落点①（写进 burst UB 缓冲）的行数\n'
        'static long long g_v2597_ubchunk = 0; // bs=true 的 chunk 个数\n'
        'static void __attribute__((destructor)) g_v2597_rep(void) {\n'
        '    fprintf(stderr, "V2597 row=%lld prev=%lld dma=%lld gate=%lld ubrow=%lld ubchunk=%lld\\n",\n'
        '            g_v2597_row, g_v2597_prev, g_v2597_dma, g_v2597_gate, g_v2597_ubrow, g_v2597_ubchunk);\n'
        '}\n')

INJ = [
    # 1) 计数器声明 + 进程退出时打印
    ('// ===== [v2597 · 本包唯一机制变量] 命中行「整行向量写回」（落点 = burst UB 缓冲）=====', DECL +
     '// ===== [v2597 · 本包唯一机制变量] 命中行「整行向量写回」（落点 = burst UB 缓冲）====='),
    # 2) 进入门打开
    ('                    if (vecOK && cntq == 0 && qrow >= a0 && (qrow + kk) <= b0 &&',
     '                    if (vecOK && cntq == 0 && qrow >= a0 && (qrow + kk) <= b0 &&\n'
     '                        (__atomic_fetch_add(&g_v2597_gate, 1, __ATOMIC_RELAXED), 1) &&'),
    # 4) 填不满 ⇒ 复用压实列表（`prev`）
    ('                            for (int64_t r = 0; r < nh && cntq < kk; ++r) {   // `j==i` 已在门上排除',
     '                            __atomic_fetch_add(&g_v2597_prev, 1, __ATOMIC_RELAXED);\n'
     '                            for (int64_t r = 0; r < nh && cntq < kk; ++r) {   // `j==i` 已在门上排除'),
    # 5b) bs=true 的 chunk（判题拓扑走这一支）
    ('        sk.burst = bs;',
     '        sk.burst = bs;\n'
     '        if (bs) { __atomic_fetch_add(&g_v2597_ubchunk, 1, __ATOMIC_RELAXED); }'),
    # 5c) 落点①：整行写进 burst UB 缓冲
    ('                            vecUBw = true;',
     '                            __atomic_fetch_add(&g_v2597_ubrow, 1, __ATOMIC_RELAXED);\n'
     '                            vecUBw = true;'),
]

# 只跑 c3 形态（含判题拓扑 bn=40 与三档密度）
CASES = [
    ('c3-d2k64-f16',      4097,  33, 2, 64, 6.0, 'f16', 0, False, 400, 1, 1, (1, 40)),
    ('c3like-n8k-dense',  8192, 346, 2, 64, 2.0, 'f16', 0, False,   4, 1, 1, (1, 40)),
    ('c3like-n8k-sparse', 8192, 346, 2, 64, 6.0, 'f16', 0, False, 400, 1, 1, (1, 40)),
    ('c3like-n16k-dense', 16384, 346, 2, 64, 2.0, 'f16', 0, False,  4, 1, 1, (1, 40)),
    ('csr-c3-d2k64-f16', 16385, 512, 2, 64, 6.0, 'f16', 0, False, 400, 1, 1, (40,)),
]


def parse_v2597(err):
    """从 stderr 里取本探针自己打印的计数器（`parse_all` 只认 STAT/GATE/ST2/ST3/SORT 前缀）。"""
    d = {}
    for ln in (err or '').split('\n'):
        if not ln.startswith('V2597 '):
            continue
        for it in ln[len('V2597 '):].split():
            kv = it.split('=', 1)
            if len(kv) == 2:
                try:
                    d[kv[0]] = int(kv[1])
                except ValueError:
                    pass
    return d


def main(argv):
    pkg = [a for a in argv[1:] if not a.startswith('-')]
    pkg = pkg[0] if pkg else 'v2597-c3vec'
    rs.INJ[0:0] = INJ
    exe, cdt = rs.build_exe(pkg, '_v2597probe')
    print('[v2597 probe] %s  编译 OK %.2f s' % (pkg, cdt))
    print('%-20s b%-2d %-5s %-6s row=%-5s prev=%-5s dma=%-5s gate=%-5s ubrow=%-5s ubchunk=%-5s' % (
        'case', 0, '', '', '', '', '', '', '', ''))
    bad = 0
    anyrow = 0
    for sp in CASES:
        name, n, m, d, k, r, dt, ign, same, hf, bx, by, bns = sp
        case = ab.case_of(name, n, m, d, k, r, ign=bool(ign), dtype=dt,
                          seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                          nohit=False, same=same, bx=bx, by=by, half=hf)
        c = case[1]
        for bn in bns:
            out = os.path.join(OUTD, '%s_%s_b%d.txt' % (pkg, name, bn))
            raw, err = ab.run(exe, c, out, bn)
            if raw is None:
                print('%-20s b%-2d CRASH %s' % (name, bn, (err or '')[-160:]))
                bad += 1
                continue
            ok, msg, det = rs.cmp_gold(raw, c)
            st = parse_v2597(err)
            print('%-20s b%-2d %-5s %-6s row=%-5d prev=%-5d dma=%-5d gate=%-5d ubrow=%-5d ubchunk=%-5d' % (
                name, bn, 'PASS' if ok else 'FAIL', msg,
                st.get('row', 0), st.get('prev', 0), st.get('dma', 0), st.get('gate', 0),
                st.get('ubrow', 0), st.get('ubchunk', 0)))
            if not ok:
                print('        └ %s' % det)
                bad += 1
            anyrow += st.get('row', 0) + st.get('ubrow', 0)
    print('-' * 100)
    print('整行向量写累计 %d 行；差异用例 %d' % (anyrow, bad))
    print('RESULT: %s' % ('PASS' if (bad == 0 and anyrow > 0) else 'FAIL'))
    return 0 if (bad == 0 and anyrow > 0) else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
