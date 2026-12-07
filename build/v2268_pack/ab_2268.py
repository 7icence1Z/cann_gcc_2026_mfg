# -*- coding: utf-8 -*-
"""v2268-c2rev-c4soa 的 A/B + 活体计数（本机只有 CPU shim ⇒ 只证语义与"新分支真的跑了"）。

做法（不改任何冻结文件、不改上传的 kernel）：
  ① 用 v2202_suite 自己的 `build_exe` 编两发 exe：v2265（基线）与 v2268（新包）；
  ② 只给**新包**那发往 `run_suite.INJ` 追加两条插桩（锚点是新包独有的注释行），
     计数器声明追加到 `run_suite.DECL`，打印追加到 `run_suite.DUMP`；
  ③ 同一 fixture 跑两发，**逐字节**对拍输出文件（这是"旧路零回归"的硬证据）；
  ④ 打印 `soa_base`（过基础门的格）/`soa_batch`（快路批次数）/`spok`/`poolg`。
"""
import importlib.util
import io
import os
import sys
import zlib

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SUITE = os.path.join(ROOT, 'build', 'v2202_suite')
sys.path.insert(0, SUITE)


def load_suite():
    spec = importlib.util.spec_from_file_location('v2202_suite_rs', os.path.join(SUITE, 'run_suite.py'))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


rs = load_suite()
ab = rs.ab

CASES = [
    ('ab-c4-ign0', 24576, 25600, 2, 64, 6.0, 'f32', 0, False, 400, 1, 1, (40,)),
    ('ab-c4-ign1', 24576, 25600, 2, 64, 6.0, 'f32', 1, False, 400, 1, 1, (40,)),
    ('ab-c5-ign0', 57344, 5120, 3, 64, 6.0, 'f16', 0, False, 400, 1, 1, (40,)),
    ('ab-c5-ign1', 57344, 5120, 3, 64, 6.0, 'f16', 1, False, 400, 1, 1, (40,)),
    ('ab-c4-bn8', 24576, 25600, 2, 64, 6.0, 'f32', 0, False, 400, 1, 1, (8,)),
]

GLOB = ('static long long g_v2268_base = 0; static long long g_v2268_batch = 0; '
        'static long long g_v2268_cell = 0; static long long g_v2268_tot = 0; '
        'static long long g_v2268_batchtot = 0;\n')
INJ_ADD = [
    # 候选格总数 / 过基础门的格数 / 真进快路的格数
    ('            const bool soaOK = soaBase && (!postS);',
     '            __atomic_fetch_add(&g_v2268_tot, 1, __ATOMIC_RELAXED);\n'
     '            __atomic_fetch_add(&g_v2268_base, soaBase ? 1 : 0, __ATOMIC_RELAXED);\n'
     '            const bool soaOK = soaBase && (!postS);\n'
     '            __atomic_fetch_add(&g_v2268_cell, soaOK ? 1 : 0, __ATOMIC_RELAXED);'),
    # 快路批体执行次数（每批一次：证明新代码真的跑了）
    ('                        Cast(u.row64(), u.row32, RoundMode::CAST_NONE, (uint32_t)(nb * 64));',
     '                        __atomic_fetch_add(&g_v2268_batch, 1, __ATOMIC_RELAXED);\n'
     '                        Cast(u.row64(), u.row32, RoundMode::CAST_NONE, (uint32_t)(nb * 64));'),
]
DUMP_ADD = ('\nnamespace { struct V2268Dump { ~V2268Dump() {\n'
            '    fprintf(stderr, "ST2 soa_cand=%lld soa_base=%lld soa_cell=%lld soa_batch=%lld\\n",\n'
            '        g_v2268_tot, g_v2268_base, g_v2268_cell, g_v2268_batch);\n'
            '} } g_v2268_dump; }\n')


def run_all(pkg, tag, outdir):
    exe, cdt = rs.build_exe(pkg, tag)
    res = {}
    for spec in CASES:
        name, n, m, d, k, r, dt, ign, same, hf, bx, by, bns = spec
        c = ab.case_of(name, n, m, d, k, r, ign=bool(ign), dtype=dt,
                       seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                       nohit=False, same=same, bx=bx, by=by, half=hf)[1]
        for bn in bns:
            out = os.path.join(outdir, '%s_%s_b%d.txt' % (pkg, name, bn))
            raw, err = ab.run(exe, c, out, bn)
            kv = rs.parse_all(err)
            res[(name, bn)] = (raw is None, out, kv)
    return res, cdt


def main():
    outdir = os.path.join(ROOT, 'build', 'v2268_pack', '_ab')
    os.makedirs(outdir, exist_ok=True)
    a, cdtA = run_all('v2265-c5-postS-ign', '_abA', outdir)
    print('基线 v2265 编译 %.2f s' % cdtA)
    # 只给新包加插桩
    rs.DECL = GLOB + rs.DECL if not rs.DECL.startswith('static long long g_v2268') else rs.DECL
    rs.INJ = rs.INJ + INJ_ADD
    rs.DUMP = rs.DUMP + DUMP_ADD
    b, cdtB = run_all('v2268-c2rev-c4soa', '_abB', outdir)
    print('新包 v2268 编译 %.2f s' % cdtB)
    print('-' * 100)
    nbad = 0
    for spec in CASES:
        name, _, _, _, _, _, _, ign, _, _, _, _, bns = spec
        for bn in bns:
            ca, oa, kva = a[(name, bn)]
            cb, ob, kvb = b[(name, bn)]
            ok = (not ca) and (not cb)
            same_bytes = None
            if ok:
                ba = io.open(oa, 'rb').read()
                bb = io.open(ob, 'rb').read()
                same_bytes = (ba == bb)
                ok = same_bytes
            if not ok:
                nbad += 1
            print('%-12s b%-2d  ign=%d  A/B %s  spokA/B=%d/%d poolgA/B=%d/%d '
                  'cand=%d 快路格=%d 落回旧路=%d 批次=%d'
                  % (name, bn, ign, 'SAME' if same_bytes else 'DIFF',
                     kva.get('spok', 0), kvb.get('spok', 0),
                     kva.get('poolg', 0), kvb.get('poolg', 0),
                     kvb.get('soa_cand', 0), kvb.get('soa_cell', 0),
                     kvb.get('soa_cand', 0) - kvb.get('soa_cell', 0),
                     kvb.get('soa_batch', 0)))
    print('-' * 100)
    print('RESULT: %s  （逐字节对拍 %d 个 fixture x bn，DIFF %d 个）'
          % ('PASS' if nbad == 0 else 'FAIL', sum(len(s[12]) for s in CASES), nbad))
    return 0 if nbad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
