# -*- coding: utf-8 -*-
"""v1460-gmask 的**执行计数 + 掩码字节 + 位序敏感度**测量台（只读交付包，只写 build/cb01/gmask/）。

测什么（对应 NOTES §5 预登记第 2/3/5 条）：
  ① 每格 `GatherMask` 调用数，按掩码 UB 偏移分成「解交错（本次新加）」与「压实（原有 L1277）」；
  ② 每次解交错的 `calCount` / `rsvdCnt` / 该块 `nvu` ⇒ 判 `cal == DD·nvu`、`rsvdCnt == nvu`、`ΣrsvdCnt == Σnvu`；
  ③ 首两字掩码值与**期望常量**（`DD=3`: 0x49249249 / 0x92492492 / 0x24924924；`DD=2`: 0x55555555 / 0xaaaaaaaa）逐位相等；
  ④ `Gather` 计数从 v940 的 3/块 掉到 0（证明三处 `Gather` 真的被替掉、不是没跑）；
  ⑤ `--msb`（掩码位序翻成 MSB-first）下 `A!=B` ⇒ 该批用例**真的在跑这条机制**且门禁对位序敏感；
  ⑥ `--neg`（翻转首掩码位的内核）下 `A!=B` = 负对照。

用法：
  python -B build\\cb01\\gmask\\_run_inst.py            # 全量（29 回归 + 尾块/nvu 边界 + 密度×ign）
  python -B build\\cb01\\gmask\\_run_inst.py --msb       # 位序翻面（精选子集）
  python -B build\\cb01\\gmask\\_run_inst.py --neg       # 负对照内核（精选子集）
  python -B build\\cb01\\gmask\\_run_inst.py --base      # 基线 v940（取 Gather/SetValue 对照）
"""
import importlib.util
import io
import os
import subprocess
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')
SHIM = os.path.join(HERE, 'shim_inst.h')
PKG = os.path.join(HERE, 'pkg')
OUTD = os.path.join(PKG, 'out')
KERN_INST = os.path.join(PKG, 'kern_inst.cpp')
KERN_NEG = os.path.join(PKG, 'kern_neg.cpp')
KERN_BASE = os.path.join(ROOT, 'ops', 'radius', 'v940-c2vec', 'op_kernel', 'radius.cpp')

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

ARGV = [a for a in sys.argv[1:] if a.startswith('--')]
MSB = '--msb' in ARGV
NEG = '--neg' in ARGV
BASE = '--base' in ARGV
BN40 = '--bn40' in ARGV          # 判题拓扑：40 块（AGENTS ⑳），本机默认 bn=1
BN = 40 if BN40 else 1
KERN = KERN_BASE if BASE else (KERN_NEG if NEG else KERN_INST)

# DD=3：plane 0/1/2 的首字（元素 0..31 里 j = b mod 3 的那些位）
EXP_MW0 = {3: [0x49249249, 0x92492492, 0x24924924], 2: [0x55555555, 0xaaaaaaaa]}


def compose(vec, tag, kern=None):
    with io.open(SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(kern or KERN)
    parts = ['// 自动生成，别手改（build/cb01/gmask/_run_inst.py）%s vec=%s' % (tag, vec)]
    if MSB:
        parts.append('#define SHIM_GMASK_MSB 1')
    parts += [ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF, shim,
              'using namespace AscendC;',
              '#define RADIUS_HAVE_VEC 1' if vec else '// 标量链列', core, drv]
    tu = os.path.join(OUTD, '_tu_%s_%s.cpp' % (tag, 'V' if vec else 'S'))
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s_%s.exe' % (tag, 'V' if vec else 'S'))
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s vec=%s' % (tag, vec))
    return exe


def parse(err):
    inst, gms, dls, blks, stat = None, [], [], [], {}
    for ln in (err or '').split('\n'):
        ln = ln.strip()
        if ln.startswith('[INST]'):
            inst = dict(kv.split('=') for kv in ln[6:].split())
        elif ln.startswith('[GM]'):
            gms.append(dict(kv.split('=') for kv in ln[4:].split()))
        elif ln.startswith('[DL]'):
            dls.append(dict(kv.split('=') for kv in ln[4:].split()))
        elif ln.startswith('[BLK]'):
            blks.append(dict(kv.split('=') for kv in ln[5:].split()))
        elif ln.startswith('STAT ') or ln.startswith('ST2 '):
            for it in ln.split()[1:]:
                k, v = it.split('=')
                stat[k] = int(v)
    return inst, gms, dls, blks, stat


REG = [
    ('n256-d2-k8',         256,   33,  2, 8,  6.0,  'f32', False, False, 400),
    ('n257-d3-k32',        257,   97,  3, 32, 6.0,  'f32', False, False, 400),
    ('n1025-d2-k8',        1025,  33,  2, 8,  6.0,  'f32', False, False, 400),
    ('n1025-d3-k8',        1025,  33,  3, 8,  6.0,  'f32', False, False, 400),
    ('n1025-d3-f16-k32',   1025,  97,  3, 32, 6.0,  'f16', False, False, 400),
    ('n2048-d2-k8',        2048,  33,  2, 8,  6.0,  'f32', False, False, 400),
    ('n2049-d2-k16',       2049,  33,  2, 16, 6.0,  'f32', False, False, 400),
    ('n4097-d2-k8',        4097,  40,  2, 8,  6.0,  'f32', False, False, 400),
    ('n4097-d3-k8',        4097,  40,  3, 8,  6.0,  'f32', False, False, 400),
    ('n4097-d2-f16-k8',    4097,  40,  2, 8,  6.0,  'f16', False, False, 400),
    ('n4097-d3-k64',       4097,  40,  3, 64, 6.0,  'f32', False, False, 400),
    ('n16385-d2-k32',      16385, 33,  2, 32, 6.0,  'f32', False, False, 400),
    ('dense-d2-n4097',     4097,  33,  2, 8,  2.0,  'f32', False, False, 4),
    ('dense-d3-n1025',     1025,  97,  3, 8,  2.0,  'f32', False, False, 4),
    ('dense-f16-d2-n4097', 4097,  33,  2, 8,  2.0,  'f16', False, False, 4),
    ('fullk8-d2-n4097',    4097,  4097, 2, 8, 100.0, 'f32', False, True,  4),
    ('fullk64-d3-n1025',   1025,  1025, 3, 64, 100.0, 'f32', False, True,  4),
    ('r0-d2-n4097',        4097,  40,  2, 8,  0.0,  'f32', False, False, 400),
    ('r0-d3-n1025',        1025,  97,  3, 8,  0.0,  'f32', False, False, 400),
    ('ign-d2-n1025',       1025,  1025, 2, 16, 6.0, 'f32', True,  True,  400),
    ('ign-d3-n1025-f16',   1025,  1025, 3, 8,  6.0, 'f16', True,  True,  400),
    ('f16-d3-n4097-k32',   4097,  97,  3, 32, 6.0,  'f16', False, False, 400),
    ('f16-d2-n2049-k4',    2049,  33,  2, 4,  6.0,  'f16', False, False, 400),
    ('sparse-k64-d2-n2049',  2049, 33, 2, 64, 6.0,  'f32', False, False, 400),
    ('sparse-k128-d2-n2049', 2049, 33, 2, 128, 6.0, 'f32', False, False, 400),
    ('m75-k64-d2-n256',    256,  75,  2, 64, 6.0,  'f32', False, False, 400),
    ('m75-k128-d2-n256',   256,  75,  2, 128, 6.0, 'f32', False, False, 400),
    ('packmix-d2-n4097',   4097, 33,  2, 16, 6.0, 'f32', False, False, 200),
    ('packofl-d2-n4097',   4097, 33,  2, 16, 6.0, 'f32', False, False, 100),
]

TAIL_N = [4095, 4096, 4097, 4098, 4103, 4159, 4160, 4161, 4544, 4545]
TAIL = []
for _dd in (2, 3):
    for _n in TAIL_N:
        TAIL.append(('T:n%d-d%d' % (_n, _dd), _n, 33, _dd, 8, 6.0, 'f32', False, False, 400))
TAIL.append(('T:f16-n4097-d2', 4097, 33, 2, 8, 6.0, 'f16', False, False, 400))
TAIL.append(('T:f16-n4161-d3', 4161, 33, 3, 8, 6.0, 'f16', False, False, 400))

DENS = []
for _r in (0.0, 0.1, 0.126, 2.0, 21.0, 25.0, 40.0):
    DENS.append(('D:r%.3f-d2' % _r, 4097, 33, 2, 8, _r, 'f32', False, False, 400))
    DENS.append(('D:r%.3f-d3' % _r, 4097, 33, 3, 8, _r, 'f32', False, False, 400))
DENS.append(('D:ign-r0.1-d2', 4097, 4097, 2, 8, 0.1, 'f32', True, True, 400))
DENS.append(('D:ign-r2.0-d3', 4097, 4097, 3, 8, 2.0, 'f32', True, True, 400))
DENS.append(('D:ign-r21.0-d2', 4097, 4097, 2, 8, 21.0, 'f32', True, True, 400))

# ===== [REPRICE] 判题形状 × bn=40：块数 / rot / NB 档 / 每块 nvu（只读测量，不改交付包）=====
#   c1/c7 = D3 m75 n448（同 shape 只差 dtype）· c2 = D2 fp32 多批 · c8 = D2 fp16 by>1
#   c3 = D2 fp16 K>=64 n16384 m≈1500 · c6 = D2 fp32 k16 n6113（NB=512 档）
#   JT = 判题拓扑下的「qbase tile 乘数」验证（m/40 = 525 > QM=512 ⇒ 2 tiles）
JUDGE = [
    ('J1-c1-n448-m75-d3-k32-f32',   448,   75, 3, 32, 6.0, 'f32', 1, 1, 400),
    ('J2-c2-n448-m20-d2-k32-f32-b4', 448,  20, 2, 32, 6.0, 'f32', 4, 4, 400),
    ('J2b-c2-bx4by1',               448,   20, 2, 32, 6.0, 'f32', 4, 1, 400),
    ('J3-c3-n16384-m1500-d2-k64-f16', 16384, 1500, 2, 64, 6.0, 'f16', 1, 1, 400),
    ('J6-c6-n6113-m4336-d2-k16-f32', 6113, 4336, 2, 16, 6.0, 'f32', 1, 1, 400),
    ('J7-c7-n448-m75-d3-k32-f16',   448,   75, 3, 32, 6.0, 'f16', 1, 1, 400),
    ('J8-c8-n448-m20-d2-k32-f16-by4', 448,  20, 2, 32, 6.0, 'f16', 1, 4, 400),
    ('JT-tile-n2048-m21000-d2-k16', 2048, 21000, 2, 16, 6.0, 'f32', 1, 1, 400),
]

PICK = ['n4097-d2-k8', 'n4097-d3-k8', 'n4097-d2-f16-k8', 'n1025-d3-f16-k32',
        'fullk8-d2-n4097', 'r0-d2-n4097', 'T:n4097-d3', 'T:n4161-d2',
        'T:n4095-d2', 'T:n4160-d3', 'D:r0.126-d3',
        'D:r21.000-d2', 'D:r21.000-d3', 'D:r40.000-d2', 'D:ign-r21.0-d2']


F_GHZ = 1.800            # cycle/µs：c1 3.75×4248 = 15930 cycle ≡ 8.850 µs（AGENTS §0.1，[DERIVED]）
P_GM = {'32elem': 1.0 / 32.0, 'lane': 0.163, 'same': 1.19}   # 每「被扫过的 float」的 cycle 价


def _ded(x, d):
    """单块节省 = DD 次 Gather 的价 − DD 次 GatherMask 的价（后者扫 DD·nvu 元素/次）。"""
    gath = d * 1.19 * x
    return {t: gath - d * d * x * p for t, p in P_GM.items()}


def _period(a):
    L = len(a)
    for p in range(1, min(L, 600) + 1):
        if L % p == 0 and all(a[i] == a[i % p] for i in range(L)):
            return p
    return L


def judge_main():
    if not BASE and not os.path.exists(KERN_INST):
        raise SystemExit('缺 %s（先跑 _mk_inst.py）' % KERN_INST)
    exV = compose(True, 'judge_bn%d' % BN)
    exS = compose(False, 'judge_bn%d' % BN)
    print('== 判题形状 × bn=%d  内核=%s  时钟=%.3f cycle/µs =='
          % (BN, os.path.basename(os.path.dirname(os.path.dirname(KERN))), F_GHZ * 1000))
    print('%-32s %-5s %4s %5s %6s %5s %-26s %s'
          % ('case', 'A==B', 'gath', 'blk', 'blk/核', 'NB', '每核 nvu 序列(1..k)', '解交错调用/块'))
    nbad = 0
    RES = []
    for (name, n, m, d, k, r, dt, bx, by, half) in JUDGE:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = ab.case_of(name, n, m, d, k, r, dtype=dt, seed=seed, bx=bx, by=by, half=half)
        sfx = name.replace(':', '_').replace('.', 'p')
        oV = os.path.join(OUTD, 'judge.%s.V.txt' % sfx)
        oS = os.path.join(OUTD, 'judge.%s.S.txt' % sfx)
        rV, eV = ab.run(exV, c, oV, BN)
        rS, eS = ab.run(exS, c, oS, BN)      # 标量链列：A==B 判语义
        if rV is None or rS is None:
            print('%-32s 运行失败 V=%s S=%s' % (name, eV, eS))
            nbad += 1
            continue
        same_bytes = (rV == rS)
        inst, gms, dls, blks, stat = parse(eV)
        nb = sorted(set(int(b['nb']) for b in blks))
        nv = [int(b['nvu']) for b in blks]
        call = len(dls) / float(len(blks)) if blks else 0.0
        ok = bool(blks) and all(int(g['cal']) == d * int(g['nvu']) and int(g['sel']) == int(g['nvu']) for g in dls)
        ok = ok and len(dls) == len(blks) * d
        p = _period(nv) if nv else 0
        pat = '/'.join(str(x) for x in nv[:p]) if nv else '-'
        print('%-32s %-5s %4s %5d %6.2f %5s %-26s %.1f%s'
              % (name, same_bytes, stat.get('gath', '?'), len(blks), len(blks) / float(BN),
                 ','.join(str(x) for x in nb), pat[:26], call, '' if ok else '  **BAD**'))
        if not ok or not same_bytes:
            nbad += 1
        acc = {t: 0.0 for t in P_GM}
        for x in nv:
            s = _ded(x, d)
            for t in acc:
                acc[t] += s[t]
        per = {t: acc[t] / BN for t in acc}
        RES.append((name, n, m, d, by, by > 1, len(blks) / float(BN), nb, per))
        print('%-32s   每核节省(cycle) 32elem/cycle=%.0f  lane价=%.0f  同价=%.0f   ⇒ µs: %.2f / %.2f / %.2f'
              % ('', per['32elem'], per['lane'], per['same'],
                 per['32elem'] / (F_GHZ * 1000), per['lane'] / (F_GHZ * 1000), per['same'] / (F_GHZ * 1000)))
    print('')
    print('%-32s %5s %5s %-16s %s' % ('case', 'blk/核', 'NB', 'µs 节省@32elem', '@lane / @same'))
    for (name, n, m, d, by, seg, bpc, nb, per) in RES:
        print('%-32s %5.2f %5s %-16.3f %.3f / %.3f'
              % (name, bpc, ','.join(str(x) for x in nb), per['32elem'] / (F_GHZ * 1000),
                 per['lane'] / (F_GHZ * 1000), per['same'] / (F_GHZ * 1000)))
    print('RESULT: %s (异常 %d/%d)' % ('OK' if nbad == 0 else '**BAD**', nbad, len(JUDGE)))
    return 0 if nbad == 0 else 1


def main():
    if '--judge' in ARGV:
        return judge_main()
    if MSB or NEG or BN40:
        picked = set(PICK)
        cases = [c for c in (REG + TAIL + DENS) if c[0] in picked]
    else:
        cases = REG + TAIL + DENS
    tag = ('base' if BASE else ('neg' if NEG else 'deliv')) + ('_msb' if MSB else '') + ('_bn40' if BN40 else '')
    exV = compose(True, tag)
    exS = compose(False, tag)
    print('== %s  内核=%s  用例=%d  掩码位序=%s =='
          % (tag, os.path.basename(os.path.dirname(os.path.dirname(KERN))), len(cases),
             'MSB-first(翻面)' if MSB else 'LSB-first(文档口径)'))
    print('%-22s %-5s %4s %4s %4s %-40s %-32s %s'
          % ('case', 'A==B', 'gath', 'blk', 'dl', 'dl: cal==DD*nvu / sel==nvu', 'mw0 (期望)', 'set'))
    nbad, narm = 0, 0
    S = {'dl': 0, 'sel': 0, 'nvu': 0, 'set': 0, 'gath': 0, 'blk': 0}
    for (name, n, m, d, k, r, dt, ign, same, half) in cases:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed, same=same, half=half)
        sfx = name.replace(':', '_').replace('.', 'p')
        oV = os.path.join(OUTD, '%s.%s.V.txt' % (tag, sfx))
        oS = os.path.join(OUTD, '%s.%s.S.txt' % (tag, sfx))
        rV, eV = ab.run(exV, c, oV, BN)
        rS, eS = ab.run(exS, c, oS, BN)
        if rV is None or rS is None:
            print('%-22s 运行失败 V=%s S=%s' % (name, eV, eS))
            nbad += 1
            continue
        same_bytes = (rV == rS)
        if not same_bytes:
            nbad += 1
        inst, gms, dls, blks, stat = parse(eV)
        mskoff = int(inst['mskoff']) if inst else -1
        nwt = int(inst['nwtot']) if inst else 0
        # 只认「解交错掩码槽」的精确地址集合：压缩实(S L1277) 的掩码槽在别的偏移，
        #   本用例里 oMK 未必是 0，用 >= 过滤会把压实调用混进来（早先踩过）。
        slots = set(mskoff + p * nwt * 4 for p in range(d)) if mskoff >= 0 else set()
        dl_gm = [g for g in gms if int(g['moff']) in slots]
        if dls:
            narm += 1
        ok = True
        if not BASE:                       # 基线包没有解交错插桩点，不做这批判据
            for g in dls:
                dd, nvu = int(g['dd']), int(g['nvu'])
                if int(g['cal']) != dd * nvu or int(g['sel']) != nvu:
                    ok = False
            if len(dls) != len(blks) * d:
                ok = False
            if sum(int(g['sel']) for g in dls) != d * sum(int(b['nvu']) for b in blks):
                ok = False
        # 掩码首字按 plane 排好（GM 记录顺序 = 调用顺序）
        got = [(int(g['moff']) - mskoff) // max(1, nwt * 4) if nwt else 0 for g in dl_gm]
        got = [(p, int(g['mw0'], 16)) for p, g in zip(got, dl_gm)]
        mw_ok = False
        if got:
            # 每个 block 内 plane 顺序固定，期望序列 = blk*[pl0,pl1(,pl2)]
            want = []
            for _ in range(len(blks)):
                for p in range(d):
                    want.append((p, EXP_MW0[d][p]))
            mw_ok = (len(got) == len(want)) and all(a == b for a, b in zip(got, want))
        if got and not mw_ok:
            ok = False
        if not ok:
            nbad += 1
        nv = '/'.join(b['nvu'] for b in blks)
        S['dl'] += len(dls); S['blk'] += len(blks)
        S['sel'] += sum(int(g['sel']) for g in dls)
        S['nvu'] += sum(int(b['nvu']) for b in blks)
        S['set'] += int(inst['set']) if inst else 0
        S['gath'] += stat.get('gath', -1)
        print('%-22s %-5s %4s %4d %4d %-40s %-32s %s'
              % (name, same_bytes, stat.get('gath', '?'), len(blks), len(dls),
                 ('%s | nvu=%s' % ('OK' if ok else '**BAD**', nv[:28])),
                 ('OK' if mw_ok else ('**BAD**' if got else '-')) + (' %x' % got[0][1] if got else ''),
                 (inst or {}).get('set', '?')))
    print('')
    print('汇总: 用例=%d  真跑解交错=%d  块=%d  解交错调用=%d  Σsel=%d  Σnvu=%d  Gather=%d  SetValue=%d'
          % (len(cases), narm, S['blk'], S['dl'], S['sel'], S['nvu'], S['gath'], S['set']))
    print('RESULT: %s  (不一致/异常 %d / %d)' % ('PASS' if nbad == 0 else 'FAIL', nbad, len(cases)))
    return 0 if nbad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
