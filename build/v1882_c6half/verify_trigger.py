# -*- coding: utf-8 -*-
"""v1882-c6half 的**触发验证**（不是常设门禁，只证明"探针真的在 c6 形状上触发了"）。

背景：`_suite_vec.py` 的 29 条用例全部 `m <= 4097`，而本包的探针门带 `a.m >= 10000`
  ⇒ 套件里 A/B 两列**都不触发**，29/29 PASS 只等于"没误伤"，**不证明探针跑过**。
  （AGENTS §8.5 / §9 ⑳：不先证明"这条分支跑了"，逐字节相同等于零证据。）

本脚本做三件事（同一个伪 UB / 伪向量 API 脚手架，与 `_suite_vec.py` 完全同源）：
  ① c6 形状（n=5120, m=12000, D=2, fp32, k=16）喂 **v1791 父包** 与 **v1882 本包** 两列：
     · 输出必须**不同**（探针触发）；
     · 且本包的命中集 == 父包命中集**按 j < halfN 过滤**（窗口只被截短、其余逐槽同序）；
     · 且 `ST2 dcCalls`（GM->UB 的 DataCopy 调用次数 = 点块迭代次数）从 10 块/查询降到 5 块/查询；
     · bn=1 与 bn=40（判题拓扑）两遍，结论一致。
  ② 三条**不该触发**的对照（只改门里的一个字段）：k=64 / m=9000 / D=3 ⇒ 两列必须逐字节相同。
  ③ 打印 halfN 的量化：n=5120 ⇒ halfN = 2560（n/2 已 512 整除）⇒ 5 块，父包 10 块。

口径说明：本脚本只证**语义/结构性工作量**（块数、命中集），**不给 µs**；判题机读数才叫 `[VERIFIED]`。

用法： python -X utf8 -B build\v1882_c6half\verify_trigger.py
退出码 0 = 全部判据成立。
"""
import hashlib
import importlib.util
import io
import os
import subprocess
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

K_PARENT = os.path.join(ROOT, 'ops', 'radius', 'v1791-small-direct-gm', 'op_kernel', 'radius.cpp')
K_CHILD = os.path.join(ROOT, 'ops', 'radius', 'v1882-c6half', 'op_kernel', 'radius.cpp')
OUTD = os.path.join(HERE, '_out')
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())   # 不碰共享 _case.txt

NB = 512            # v1791 的 c6 档 NB（DD==2 && !FP16 && k<64）
LOG = []
N, M = 5120, 12000  # 探针预登记形状（n 落在 c6 的 [4097,8192) 内；m 过 m>=10000 门）
HALFN = (N // 2) & ~(NB - 1)                    # = 2560（512 已整除，对齐不截）
BLK_P = (N + NB - 1) // NB                      # = 10
BLK_C = (HALFN + NB - 1) // NB                  # = 5


def log(s=''):
    print(s)
    LOG.append(s)


def compose(kernel, tag):
    with io.open(ab.SHIM, 'r', encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, 'r', encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(kernel)
    parts = [
        '// 自动生成，勿手改（build/v1882_c6half/verify_trigger.py）  %s' % tag,
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
        core, drv,
    ]
    tu = os.path.join(OUTD, '_tu_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s.exe' % tag)
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % tag)
    return exe


def run(exe, case, out, bn):
    raw, err = ab.run(exe, case, out, bn)
    d = {}
    for ln in err.split('\n'):
        for pre in ('STAT ', 'ST2 '):
            if ln.startswith(pre):
                for it in ln[len(pre):].split():
                    if '=' in it:
                        k, v = it.split('=')
                        try:
                            d[k] = int(v)
                        except ValueError:
                            pass
    return raw, d


def rows(raw):
    """输出文本 = E + 2 行 int64：第 1 行 = 查询号 vi（空槽 -1），第 2 行 = 点号 vj（空槽 -1）。"""
    t = raw.split()
    e = int(t[0])
    vi = [int(x) for x in t[1:1 + e]]
    vj = [int(x) for x in t[1 + e:1 + 2 * e]]
    return vi, vj


def hits(vj, k, m):
    """逐查询的非空点号列表（扫描序 = j 升序，first-K 截断已在核内完成）。"""
    return [[j for j in vj[q * k:(q + 1) * k] if j >= 0] for q in range(m)]


def chunks(m, bn, qm=512):
    """GM->UB 点块搬运的"查询块"数：每核 ceil(m_core / QM)，QM = GRID_QMAX = 512。"""
    tot = 0
    for bid in range(bn):
        q0 = m * bid // bn
        q1 = m * (bid + 1) // bn
        if q0 < q1:
            tot += (q1 - q0 + qm - 1) // qm
    return tot


def main():
    log('=' * 100)
    log('[v1882-c6half] 触发验证：n=%d m=%d D=2 fp32 k=16 (c6 预登记形状)  halfN=%d  NB=%d'
        % (N, M, HALFN, NB))
    log('=' * 100)
    for p, tag in ((K_PARENT, 'v1791 父包'), (K_CHILD, 'v1882 本包')):
        d = io.open(p, 'rb').read()
        log('  %-10s %s  %d B  md5 %s  crlf %d' % (
            tag, os.path.relpath(p, ROOT).replace('\\', '/'), len(d),
            hashlib.md5(d).hexdigest().upper(), d.count(b'\r\n')))
    log('')

    exP = compose(K_PARENT, 'parent')
    exC = compose(K_CHILD, 'child')
    log('编译 OK: parent / child')
    log('')

    def mk(name, n, m, d, k, half=400, r=6.0, dt='f32'):
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        return ab.case_of(name, n, m, d, k, r, ign=False, dtype=dt, seed=seed, half=half)

    cases = [
        # (用例, 期望本包触发?)   case_of 返回 (name, case) ⇒ 取 [1]
        ('c6-shape', mk('c6-shape-n5120-m12000-d2-k16', N, M, 2, 16)[1], True),
        ('ctl-k64', mk('ctl-k64-n5120-m12000-d2', N, M, 2, 64)[1], False),
        ('ctl-m9000', mk('ctl-m9000-n5120-d2-k16', N, 9000, 2, 16)[1], False),
        ('ctl-d3', mk('ctl-d3-n5120-m12000-k16', N, M, 3, 16)[1], False),
    ]

    bad = 0
    log('%-11s %-4s %-5s %-13s %-8s %-14s %-9s %-6s' % (
        'case', 'bn', 'trig?', 'dcCalls P/C', 'blk/chk', 'max j P/C', 'out==out', 'verdict'))
    for name, c, want in cases:
        for bn in ((1, 40) if want else (1,)):
            rP, stP = run(exP, c, os.path.join(OUTD, '%s.b%d.P.txt' % (name, bn)), bn)
            rC, stC = run(exC, c, os.path.join(OUTD, '%s.b%d.C.txt' % (name, bn)), bn)
            if rP is None or rC is None:
                log('  %-9s %-4d 运行失败' % (name, bn))
                bad += 1
                continue
            _, vjP = rows(rP)
            _, vjC = rows(rC)
            dcP, dcC = stP.get('dcCalls', -1), stC.get('dcCalls', -1)
            # 点块迭代 = 每个 QM=512 的查询块里过一遍点轴 ⇒ dcCalls = 查询块数 × ceil(hi/NB)。
            dd = c.x.shape[1]
            nb = 512 if (dd == 2 and c.dtype == 'f32' and c.k < 64) else 2048   # GrdChunk<>::NB
            hiP = N
            hiC = HALFN if want else N
            blkP = (hiP + nb - 1) // nb
            blkC = (hiC + nb - 1) // nb
            mm = len(c.y)                      # 本用例的查询数（ctl-m9000 的 m != 12000）
            nchunk = chunks(mm, bn)
            expP, expC = nchunk * blkP, nchunk * blkC
            same = (rP == rC)
            hP, hC = hits(vjP, c.k, mm), hits(vjC, c.k, mm)
            mjP, mjC = max(vjP), max(vjC)
            # "窗口只截短不换序"：本包逐查询命中集 == 父包命中集里 j < halfN 的那一段
            filt_ok = all(hC[i] == [j for j in hP[i] if j < HALFN] for i in range(mm))
            nclipped = sum(1 for i in range(mm) if len(hC[i]) != len(hP[i]))
            if want:
                ok = (not same) and filt_ok and (dcP == expP) and (dcC == expC) \
                     and (expC * 2 == expP) and (mjC < HALFN) and (mjP >= HALFN)
            else:
                ok = same and (dcP == expP) and (dcC == expC) and (dcP == dcC)
                filt_ok = True
            bad += 0 if ok else 1
            log('%-11s %-4d %-5s %-13s %-9s %-14s %-9s %-6s' % (
                name, bn, 'YES' if same is False else 'no',
                '%d/%d' % (dcP, dcC), '%d/%d' % (blkP, blkC),
                '%d/%d' % (mjP, mjC), str(same), 'OK' if ok else 'FAIL'))
            if want:
                log('            ↳ 命中集(按 j<%d 过滤后)逐查询相同 = %s；被截短查询 %d/%d 条；'
                    '本包 max j = %d < %d = halfN'
                    % (HALFN, filt_ok, nclipped, M, mjC, HALFN))

    log('')
    log('判据：')
    log('  1) c6 形状：两列输出**不同**（探针触发）；且本包命中集 == 父包命中集按 j<halfN 过滤'
        '（逐查询 %d 条全同）' % M)
    log('     ⇒ 唯一差异就是"点窗右端被截到 [0, %d)"，扫描顺序/掩码/写序一字未动。' % HALFN)
    log('  2) 点块迭代：父包 %d 块/查询块（ceil(%d/%d)）→ 本包 %d 块/查询块（ceil(%d/%d)）'
        '；m=%d 在 bn=1 下 = %d 个 QM=512 查询块 ⇒ GM->UB 点搬运 %d → %d 次（%.2f×）'
        % (BLK_P, N, NB, BLK_C, HALFN, NB, M, chunks(M, 1),
           chunks(M, 1) * BLK_P, chunks(M, 1) * BLK_C, BLK_C / float(BLK_P)))
    log('  3) 对照（k=64 / m=9000 / D=3）：两列逐字节相同、dcCalls 不变 ⇒ 门没有误伤其他形状。')
    log('')
    log('RESULT: %s（反例 %d 条）' % ('PASS' if bad == 0 else 'FAIL', bad))
    log('边界：本脚本只证"探针在 c6 形状上触发 + 窗口只截短不换序"，**不给 µs**；')
    log('      判题机上 c6 预期 WA（只读 time_us），与 v833-probe-notexact 同口径。')
    with io.open(os.path.join(HERE, 'verify_trigger.log'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(LOG) + '\n')
    return 0 if bad == 0 else 1


sys.exit(main())
