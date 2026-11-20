# -*- coding: utf-8 -*-
"""fp16 两条稠密/网格路的**伪 UB 整文件对拍**（本地唯一能看见 fp16 向量臂的仪器）。

为什么需要它（写进 NOTES §1 的那句话）：
  `#define RADIUS_HAVE_VEC 1` 位于 `[CORE-BEGIN]` **之前**，而 `tools/radius_hostsim.py` 只抽
  `[CORE-BEGIN]..[CORE-END]` ⇒ hostsim 的 TU 里没有这个宏 ⇒ **整个向量段被预处理掉**。
  于是 `pre_submit.py` 的 S6/S4 对本包改动的判定方差 = **0**（它只在标量段上比）。
  本脚本把整份 core 原样拼进 TU 并**定义**该宏，用 shim2dt.h（伪 UB 池 + 伪向量 API）真跑新路径。

四列：
  col0 = `DENSEH_COL0`（默认 v347-densefp16；可设成 v348-densefp16nb2048 等）
  col1 = v340-gridgm     （g5 的基底：fp16 单批 ⇒ 门控半精度全扫 = 现行 8/8 实现）
  col2 = v346-gridfp16   （fp16 单批 n>=1024 ⇒ 网格桶）
  col3 = v344-seggm-grid （第 145 炮基底：fp16 单批 ⇒ 门控半精度全扫）

判据（硬要求）：
  (1) col0 vs col1 逐 token 全等 —— 稠密扫 == RadiusVecGateScanHalf（半径口径必须逐位相同）；
  (2) col2 vs col3 逐 token 全等 —— fp16 网格 == RadiusVecGateScanHalf；
  (3) 证明新路径**真的跑了**：col0/col2 的 ST3 `cmp`（CompareScalar）/`gmsk`（GatherMask）必须 > 0，
      而 col1/col3 同用例必须 == 0（门控臂不用这两个 API）⇒ 计数器本身就是"走没走新分支"的铁证。
  所有用例都是 **fp16 + 单批（bx=by=1 ⇒ !a.seg）**：两条新路都只在 `!seg` 上开。

用法：python -B build/research/2dtile/denseH.py
      python -B build/research/2dtile/denseH.py --bail   # 只跑 return-false 逃生口对照
      python -B build/research/2dtile/denseH.py --msb    # GatherMask 位序 MSB-first
      退出码 0 = 零反例。
"""
import io
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ab2dt as A                                          # noqa: E402

ROOT = A.ROOT
OPS = os.path.join(ROOT, 'ops', 'radius')
COL0 = os.environ.get('DENSEH_COL0', 'v347-densefp16')
PKG = {
    0: os.path.join(OPS, COL0, 'op_kernel', 'radius.cpp'),
    1: os.path.join(OPS, 'v340-gridgm', 'op_kernel', 'radius.cpp'),
    2: os.path.join(OPS, 'v346-gridfp16', 'op_kernel', 'radius.cpp'),
    3: os.path.join(OPS, 'v344-seggm-grid', 'op_kernel', 'radius.cpp'),
}
FUNC = {0: 'RadiusDenseScanHalf', 2: 'RadiusGridScanHalf'}
OUTD = os.path.join(HERE, '_out34x')
MSB = ('--msb' in sys.argv)
LOG = []
FAIL = 0


def log(s=''):
    print(s)
    LOG.append(s)


def compose(col, src=None, tag=None):
    shim = io.open(A.SHIM, encoding='utf-8').read()
    drv = io.open(A.DRV, encoding='utf-8').read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = A.SIM.extract_core(src or PKG[col])
    tag = tag or ('c%d' % col)
    parts = [
        '// auto: build/research/2dtile/denseH.py :: %s' % tag,
        A.SIM.PRELUDE, A.SIM.HELPER, A.SIM.HALF_REF,
        '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
        '#define SHIM_GMASK_MSB 1' if MSB else '// default: LSB-first',
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
        core, drv,
    ]
    tu = os.path.join(HERE, '_tu_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(HERE, '_%s.exe' % tag)
    # -ffp-contract=off：真机 AIV 的 Muls/Add 是两条指令、不做 FMA 融合；
    #   x86 上默认 fast 会把标量的 t0*t0 + t1*t1 缩成 FMA ⇒ 末位不同 ⇒ 边界点可能翻。
    p = subprocess.run([A.GXX, '-O2', '-std=c++17', '-w', '-ffp-contract=off',
                        '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('compile failed: %s' % tag)
    return exe


def pstat(err):
    d = {}
    for ln in (err or '').split('\n'):
        for pre in ('STAT ', 'ST2 ', 'ST3 ', 'GATE '):
            if ln.startswith(pre):
                for it in ln[len(pre):].split():
                    if '=' in it:
                        k, v = it.split('=', 1)
                        try:
                            d[k] = int(v)
                        except ValueError:
                            pass
    return d


CASES = []
NMAP = {}


def add(name, n, m, d, k, r, **kw):
    NMAP[name] = n
    CASES.append(A.case_of(name, n, m, d, k, r,
                           dtype=kw.pop('dtype', 'f16'), **kw))


def build_cases():
    # ---- 门限两侧（n < 1024 ⇒ 新路**不该**进；n >= 1024 ⇒ 必须进）----
    add('h01-n256-below', 256, 8, 2, 8, 6.0)
    add('h02-n1023-below', 1023, 8, 2, 8, 6.0)
    add('h03-n1024-exact', 1024, 8, 2, 8, 6.0)
    add('h04-n1025-exact+1', 1025, 8, 2, 8, 6.0)
    # ---- 块边界（v347 NB=4096/2944、v348/网格 NB=2048）----
    add('h05-n2048-gridblk', 2048, 40, 2, 8, 6.0)
    add('h06-n2049-gridblk+1', 2049, 40, 2, 8, 6.0)
    add('h07-n4096-denseblk', 4096, 40, 2, 8, 6.0)
    add('h08-n4097-denseblk+1', 4097, 40, 2, 8, 6.0)
    add('h09-n8192-d3', 8192, 40, 3, 8, 6.0)
    add('h10-n8193-d3', 8193, 40, 3, 8, 6.0)
    add('h11-n16385-d2-m520', 16385, 520, 2, 8, 6.0)      # m > QM(512) ⇒ 两轮 qbase
    add('h12-n16385-d3-m40', 16385, 40, 3, 4, 6.0)
    # ---- 语义核 ----
    add('h13-nohit', 2048, 40, 2, 8, 6.0, nohit=True, half=4)
    add('h14-sameset-noign', 2048, 40, 2, 8, 6.0, same=False)
    add('h15-sameset-ign', 1024, 1024, 2, 8, 6.0, same=True, ign=True)
    add('h16-r0-empty', 2048, 16, 2, 8, 0.0)
    add('h17-k1', 2048, 16, 2, 1, 6.0)
    add('h18-k32-d3', 4096, 16, 3, 32, 6.0)
    add('h19-m1', 2048, 1, 2, 8, 6.0)
    add('h20-many-topkful', 2048, 2048, 2, 8, 100.0, half=4, same=True, ign=False)
    add('h21-tailhit-n1025', 1025, 8, 2, 8, 6.0, tailhit=True)
    add('h22-tailhit-n4097-d3', 4097, 8, 3, 8, 6.0, tailhit=True)
    add('h23-n65537-d2', 65537, 8, 2, 8, 6.0)
    add('h24-n2049-d3-k4-m8', 2049, 8, 3, 4, 6.0)


def main():
    bail_mode = '--bail' in sys.argv
    os.makedirs(OUTD, exist_ok=True)
    global FAIL
    log('=' * 104)
    log('[34x] fp16 dense/grid vs gated-scalar witness :: shim UB full-file A/B')
    log('      col0 %s / col1 v340(witness) / col2 v346-grid / col3 v344(witness)'
        % COL0.split('-')[0])
    if MSB:
        log('      [--msb] GatherMask bit order forced MSB-first')
    log('=' * 104)

    if bail_mode:
        # 逃生口覆盖：把 `return false;` 钉在实际工作之前（只改 tmp 副本，不动包），
        #   然后验证"退回门控半精度全扫"的输出与基线**逐字节相同**。
        exe = {1: compose(1), 3: compose(3)}
        for col in (0, 2):
            fname = COL0 if col == 0 else 'v346-gridfp16'
            src = io.open(PKG[col], encoding='utf-8', newline='').read()
            k = src.index('__aicore__ inline bool %s(' % FUNC[col])
            j = src.index('{', k) + 1
            src = (src[:j] +
                   '\n    return false;   // [TEST] force bail to gated scalar\n' +
                   src[j:])
            tmp = os.path.join(HERE, '_bail_%s.cpp' % fname)
            with io.open(tmp, 'w', encoding='utf-8', newline='\n') as f:
                f.write(src)
            ex = compose(col, src=tmp, tag='bail_%s' % fname)
            bad = 0
            for nm, c in CASES:
                if not any(t in nm for t in ('h11', 'h07', 'h13', 'h04')):
                    continue
                o1 = os.path.join(OUTD, 'b_%s_%d.txt' % (nm, col))
                r1, e1 = A.run(ex, c, o1, bn=1)
                ob = os.path.join(OUTD, 'bb_%s_%d.txt' % (nm, col))
                rb, _ = A.run(exe[1 if col == 0 else 3], c, ob, bn=1)
                st = pstat(e1)
                res = A.cmp_bytes(r1, rb)
                ok = (res == 'OK') and st.get('cmp', 0) <= 2 and st.get('gmsk', 0) <= 2
                if not ok:
                    bad += 1
                log('  [bail %-14s] %-22s %-10s cmp=%d gmsk=%d'
                    % (FUNC[col], nm, res, st.get('cmp', 0), st.get('gmsk', 0)))
            log('  -> %s bail counterexamples = %d' % (fname, bad))
            FAIL += bad
        log('')
        log('counterexamples total = %d' % FAIL)
        return 0 if FAIL == 0 else 1

    exe = {c: compose(c) for c in (0, 1, 2, 3)}
    log('four columns compiled')
    log('')

    rec = {}
    log('%-24s %-7s %-7s | %-14s %-14s | %s' % (
        'case', 'tokens', 'tokens/8', 'col0-vs-col1', 'col2-vs-col3',
        'cmp0/gmsk0 cmp2/gmsk2 dc0/dc2/dc1[base0?]'))
    log('-' * 118)
    for nm, c in CASES:
        outs, sts = {}, {}
        for col in (0, 1, 2, 3):
            o = os.path.join(OUTD, '%s_%d.txt' % (nm, col))
            raw, err = A.run(exe[col], c, o, bn=1)
            outs[col] = raw
            sts[col] = pstat(err)
        r01 = A.cmp_bytes(outs[0], outs[1])
        r23 = A.cmp_bytes(outs[2], outs[3])
        cmp0, gm0 = sts[0].get('cmp', 0), sts[0].get('gmsk', 0)
        cmp2, gm2 = sts[2].get('cmp', 0), sts[2].get('gmsk', 0)
        base_zero = (sts[1].get('cmp', 0) == 0 and sts[1].get('gmsk', 0) == 0 and
                     sts[3].get('cmp', 0) == 0 and sts[3].get('gmsk', 0) == 0)
        n_ = len(A.toks(outs[1] or b'')) // 2
        rec[nm] = {'n': NMAP[nm], 'dc1': sts[1].get('dc', 0),
                   'dc2': sts[2].get('dc', 0), 'cmp0': cmp0}
        bad = (r01 != 'OK') or (r23 != 'OK')
        FAIL += 1 if bad else 0
        log('%-24s %-7d %-7d | %-14s %-14s | %6d/%-6d %6d/%-6d %d/%d/%d %s%s'
            % (nm, n_, max(1, n_ // 8), r01, r23, cmp0, gm0, cmp2, gm2,
               sts[0].get('dc', 0), sts[2].get('dc', 0), sts[1].get('dc', 0),
               'YES' if base_zero else 'NO!', '' if not bad else '   <<< COUNTEREXAMPLE'))
    log('')
    # ---- 关键证据：新路必须真的进过 ----
    z0 = [nm for nm, r in rec.items() if r['n'] >= 1024 and r['cmp0'] == 0]
    z2 = [nm for nm, r in rec.items() if r['n'] >= 1024 and r['dc2'] == r['dc1']]
    log('[evidence] col0 (%s) cases with n>=1024 but cmp==0 (new path NOT taken) = %d %s'
        % (FUNC[0], len(z0), z0))
    log('[evidence] col2 (v346 grid) cases whose dc equals baseline (grid took its own '
        'bailout, non-zero evidence) = %d %s' % (len(z2), z2))
    log('')
    # ---- bn=3 子集（多核切分）----
    log('[bn=3] multi-core q-range subset:')
    for nm, c in CASES:
        if not any(t in nm for t in ('h07', 'h11', 'h13', 'h23')):
            continue
        outs, sts = {}, {}
        for col in (0, 1, 2, 3):
            o = os.path.join(OUTD, 'b3_%s_%d.txt' % (nm, col))
            raw, err = A.run(exe[col], c, o, bn=3)
            outs[col] = raw
            sts[col] = pstat(err)
        r01 = A.cmp_bytes(outs[0], outs[1])
        r23 = A.cmp_bytes(outs[2], outs[3])
        bad = (r01 != 'OK') or (r23 != 'OK')
        FAIL += 1 if bad else 0
        log('  %-24s bn=3  %-14s %-14s cmp0=%d cmp2=%d%s'
            % (nm, r01, r23, sts[0].get('cmp', 0), sts[2].get('cmp', 0),
               '' if not bad else '   <<< COUNTEREXAMPLE'))
    log('')
    log('counterexamples total = %d' % FAIL)
    with io.open(os.path.join(HERE, 'denseH.log'), 'w',
                 encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(LOG) + '\n')
    return 0 if FAIL == 0 else 1


if __name__ == '__main__':
    build_cases()
    sys.exit(main())
