# -*- coding: utf-8 -*-
# =====================================================================
# [f2] v504-f2bucket / v504-f2count 的**整文件编译 + 伪 UB + 伪向量 API** 对拍与
#      口径计数（cand / H / moves）+ "到底进没进 F2 臂"的构造性判据
#
# 为什么必须另写一个脚本（而不是只靠 build/_suite_vec.py）：
#   `_suite_vec.py` 的 29 条用例里**一条都进不了 F2 的窄闸**（K<64、D=3、fp16、多批、n 太小）
#   ⇒ 它的 PASS 对 F2 臂是**零证据**（AGENTS §8.5 的坑：不先证明"这条分支跑了"，逐字节相同等于零证据）。
#   本脚本：① 造 c4/c5 形状的用例把 F2 臂真正跑起来；② 用桩计数器**证明**它跑了；
#          ③ 借 `v504-f2count` 的探针把 cand / H / moves 三个真机读数在 CPU 上先算出来。
#
# 五列（同一个 TU 模板，只换 kernel 源 / 宏）：
#   A = v504-f2bucket，**不定义** RADIUS_HAVE_VEC        ⇒ 逐查询标量链 = 语义 oracle
#   B = v504-f2bucket，定义                            ⇒ F2 桶臂（生产包）
#   C = v504-f2bucket，定义 + `V504_F2_OFF`            ⇒ F2 臂编掉 = 稠密全扫
#   D = v468-mixaiv，定义                              ⇒ 血统基线（证明老路一字未改：必须 C==D）
#   E = v504-f2count，定义                             ⇒ 计数探针（输出被故意改写，只读计数）
#
# 判据：
#   ① A==B 逐字节  ⇒ F2 与标量语义等价（**这是本包的主判据**）
#   ② C==D 逐字节  ⇒ 我只"加了一个带闸调用"，非闸形状的老路逐字节未变
#   ③ B 的桩计数器 set/get/gmsk 与 C 显著不同 ⇒ F2 臂**真的跑了**（不是静默 fail-closed）
#   ④ E 读出的 cand/H/moves 满足 cand<=3000 ∧ H<=1500 ⇒ 真机那一条用例"活"
#
# 用法：python -X utf8 -B build\research\f2\f2ab.py
#   AB_MSB=1 再跑一遍 `-DSHIM_GMASK_MSB=1`（走 rev32 那条路），A==B 仍须成立
# =====================================================================
import hashlib
import io
import importlib.util
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'tools'))

import numpy as np

try:
    sys.stdout.reconfigure(errors='replace')
except Exception:
    pass


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


REF = _load(os.path.join(ROOT, 'tools', 'radius_ref.py'), 'radius_ref')
SIM = _load(os.path.join(ROOT, 'tools', 'radius_hostsim.py'), 'radius_hostsim')

GXX = r'C:\mingw64\bin\g++.exe'
SHIM = os.path.join(ROOT, 'build', 'research', '2dtile', 'shim2dt.h')
DRV = os.path.join(ROOT, 'build', 'research', '2dtile', 'drv.cpp')
OUTD = os.path.join(HERE, '_out')
CASE = os.path.join(HERE, '_case.txt')
LOG = []

PKG = {
    'A': ('v504-f2bucket', True, []),
    'B': ('v504-f2bucket', False, []),
    'C': ('v504-f2bucket', False, ['V504_F2_OFF']),
    'D': ('v468-mixaiv', False, []),
    # 列 E：`compose()` 只取 `[CORE-BEGIN]..[CORE-END]`，而包里的 `#define F2_COUNT` 在这段**之前**
    #   ⇒ 必须在这里显式注入，否则 `#if F2_COUNT` 恒 0、探针被编掉（本地踩过：反例 0 但探针全 0）。
    'E': ('v504-f2count', False, ['F2_COUNT 1']),
}
KERN = {k: os.path.join(ROOT, 'ops', 'radius', v[0], 'op_kernel', 'radius.cpp') for k, v in PKG.items()}


def log(s=''):
    print(s)
    LOG.append(s)


def core_of(k):
    return SIM.extract_core(KERN[k])


def compose(k, msb=False):
    with io.open(SHIM, 'r', encoding='utf-8') as f:
        shim = f.read()
    with io.open(DRV, 'r', encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    pkg, novec, defs = PKG[k]
    fl = list(defs)
    if msb:
        fl.append('SHIM_GMASK_MSB 1')
    tag = 'f2_%s%s' % (k, '_msb' if msb else '')
    parts = [
        '// 自动生成，勿手改（build/research/f2/f2ab.py）  %s' % tag,
        SIM.PRELUDE, SIM.HELPER, SIM.HALF_REF,
        '\n'.join('#define %s' % d for d in fl),
        shim,
        'using namespace AscendC;',
        '// 列 A 不定义 RADIUS_HAVE_VEC（标量 oracle）' if novec else '#define RADIUS_HAVE_VEC 1',
        core_of(k), drv,
    ]
    tu = os.path.join(HERE, '_tu_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(HERE, '_%s.exe' % tag)
    p = subprocess.run([GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % tag)
    return exe


EXE = {}


def exe_for(k, msb=False):
    key = (k, msb)
    if key not in EXE:
        EXE[key] = compose(k, msb)
    return EXE[key]


def run(exe, case, out, bn=1, qblk=0, probe=0, bhead=0):
    REF.dump_case(case, CASE)
    p = subprocess.run([exe, CASE, out, '1', str(bn), str(qblk), str(probe), str(bhead)],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    err = (p.stderr or '').strip()
    if p.returncode != 0:
        return None, err
    with io.open(out, 'rb') as f:
        raw = f.read()
    return raw, err


def parse_stat(err):
    d = {}
    for ln in err.split('\n'):
        for pre in ('STAT ', 'ST2 ', 'ST3 ', 'GATE '):
            if ln.startswith(pre):
                for it in ln[len(pre):].split():
                    if '=' in it:
                        kk, vv = it.split('=')
                        d[kk] = int(vv)
    return d


def cloud(rng, m, d, half=400, step=0.5):
    return (rng.integers(-half, half + 1, size=(m, d)) * step).astype(np.float32)


def cmp_bytes(a, b):
    if a is None or b is None:
        return 'CRASH'
    ta, tb = a.split(), b.split()
    if len(ta) != len(tb):
        return 'LEN %d/%d' % (len(ta), len(tb))
    bad = sum(1 for x, y in zip(ta, tb) if x != y)
    return 'OK' if bad == 0 else 'DIFF %d tok' % bad


def case_of(name, n, m, d, k, r, ign=False, dtype='f32', seed=1, same=False,
            bx=1, by=1, half=400):
    rng = np.random.default_rng(seed)
    gx = cloud(rng, n, d, half)
    if same:
        # 查询点取前 m 个样本点（m <= n）⇒ `ignore_same_index` 一定会剔掉一个**真命中**，
        #   而 pytorch 那套「同点集」用例只在 m == n 时成立，这里放宽成子集。
        assert m <= n, 'same=True 需要 m <= n'
        gy = gx[:m].copy()
    else:
        gy = cloud(rng, m, d, half)
    if bx > 1 or by > 1:
        px = [int(round(n * i / bx)) for i in range(bx + 1)]
        py = [int(round(m * i / by)) for i in range(by + 1)]
    else:
        px, py = [0, n], [0, m]
    c = REF._mk_case(gx, gy, r, k, px, py, ignore_same=ign, dtype=dtype)
    return (name, dict(n=n, m=m, d=d, k=k, r=r, ign=ign, dtype=dtype), c)


def probe_read(raw, m, k):
    """从计数探针列读出 (cand, H, moves, ns, fired) —— 见 kernel 里的落盘编码。

    编码：row0[K*i+0] = -(cand+2)、row1[K*i+0] = moves、row0[K*i+1] = H、row1[K*i+1] = ns。
      用 `-(cand+2)` 而不是 `-(cand+1)`：基线的空槽本来就写 `-1`，而 cand=0 时 `-(0+1)` 也是 `-1`
      ⇒ 两者分不开。`<= -2` 才唯一标识"探针写过"，`>= -1` 一律当"没触发、读数作废"。
    """
    t = raw.split()
    E = int(t[0])
    o0 = [int(x) for x in t[1:1 + E]]
    o1 = [int(x) for x in t[1 + E:1 + 2 * E]]
    tri = []
    for i in range(m):
        v = o0[i * k + 0]
        if v <= -2:
            tri.append((-v - 2, o0[i * k + 1], o1[i * k + 0], o1[i * k + 1], 1))
        else:
            tri.append((0, 0, 0, 0, 0))
    return tri


def main():
    os.makedirs(OUTD, exist_ok=True)
    msb = os.environ.get('AB_MSB', '0') == '1'
    log('=' * 112)
    log('[f2] 一维桶索引（v504-f2bucket）+ 计数探针（v504-f2count）—— c4/c5 形状 / 五列对拍 / 口径计数')
    log('=' * 112)
    for k in ('A', 'B', 'C', 'D', 'E'):
        p = KERN[k]
        d = io.open(p, 'rb').read()
        log('  列 %s  %-52s %6d B  md5 %s' % (
            k, os.path.relpath(p, ROOT).replace('\\', '/'), len(d),
            hashlib.md5(d).hexdigest().upper()))
    log('  shim2dt.h md5 %s   SHIM_GMASK_MSB=%d' % (
        hashlib.md5(io.open(SHIM, 'rb').read()).hexdigest().upper(), 1 if msb else 0))

    cases = []
    # ---- c4/c5 形状族：单批 / D=2 / fp32 / K=64 或 128 / n=5700（真正的 2 维云）----
    for r in (1.0, 6.0, 30.0, 100.0):
        cases.append(case_of('c4like-r%g-n5700-m256-k64' % r, 5700, 256, 2, 64, r, seed=1100 + int(r)))
    cases.append(case_of('c4like-dense-n5700-m256-k64', 5700, 256, 2, 64, 100.0, half=4, seed=1110))
    cases.append(case_of('c4like-ign-n5700', 5700, 1024, 2, 64, 6.0, ign=True, same=True, seed=1120))
    cases.append(case_of('c4like-ignoff-n5700', 5700, 1024, 2, 64, 6.0, ign=False, same=True, seed=1120))
    cases.append(case_of('c4like-k128-n5700-m256', 5700, 256, 2, 128, 30.0, seed=1130))
    cases.append(case_of('c4like-k512-n5700-m64', 5700, 64, 2, 512, 100.0, half=4, seed=1140))
    # ---- 加分块边界：n 跨 2048 / m 跨 nq(=32 @K=64) / n 贴 UB 预算 ----
    cases.append(case_of('bnd-n2048-m33-k64', 2048, 33, 2, 64, 6.0, seed=1200))
    cases.append(case_of('bnd-n2049-m33-k64', 2049, 33, 2, 64, 6.0, seed=1201))
    cases.append(case_of('bnd-n4095-m65-k64', 4095, 65, 2, 64, 6.0, seed=1202))
    cases.append(case_of('bnd-n10900-m33-k64', 10900, 33, 2, 64, 6.0, seed=1203))
    # ---- 全空 / 顶满 K ----
    cases.append(case_of('nohit-n5700-k64', 5700, 33, 2, 64, 0.1, seed=1300))
    cases.append(case_of('fullk-n5700-k64', 5700, 512, 2, 64, 400.0, same=True, half=4, seed=1301))
    # ---- fail-safe 形状（必须原路、逐字节不变）----
    cases.append(case_of('fs-n16385-k64', 16385, 33, 2, 64, 6.0, seed=1400))
    cases.append(case_of('fs-n11000-ubbail', 11000, 33, 2, 64, 6.0, seed=1407))
    cases.append(case_of('fs-n200-k64', 200, 33, 2, 64, 6.0, seed=1401))
    cases.append(case_of('fs-k32', 5700, 33, 2, 32, 6.0, seed=1402))
    cases.append(case_of('fs-d3-k64', 5700, 33, 3, 64, 6.0, seed=1403))
    cases.append(case_of('fs-f16-k64', 5700, 33, 2, 64, 6.0, dtype='f16', seed=1404))
    cases.append(case_of('fs-seg-bx2', 5700, 40, 2, 64, 6.0, bx=2, by=2, seed=1405))
    cases.append(case_of('fs-r0', 5700, 33, 2, 64, 0.0, seed=1406))

    exA, exB, exC, exD, exE = (exe_for(k, msb) for k in ('A', 'B', 'C', 'D', 'E'))
    log('')
    log('-' * 112)
    log('%-28s %6s %5s %4s %4s | %-9s %-9s %6s %6s %7s %7s' % (
        'case', 'n', 'm', 'K', 'r', 'A==B', 'C==D', 'ns', 'probe', 'set_B-set_C', 'gmsk_B-C'))
    log('-' * 112)
    bad = 0
    nz = 0
    fired = 0
    for name, meta, c in cases:
        rb, eb = run(exB, c, os.path.join(OUTD, '%s.B.txt' % name))
        ra, _ = run(exA, c, os.path.join(OUTD, '%s.A.txt' % name))
        rc, ec_ = run(exC, c, os.path.join(OUTD, '%s.C.txt' % name))
        rd, _ = run(exD, c, os.path.join(OUTD, '%s.D.txt' % name))
        re_, _ = run(exE, c, os.path.join(OUTD, '%s.E.txt' % name))
        ab = cmp_bytes(ra, rb)
        cd = cmp_bytes(rc, rd)
        stb = parse_stat(eb)
        stc = parse_stat(ec_)
        tri = probe_read(re_, meta['m'], meta['k']) if re_ else []
        nf = sum(t[4] for t in tri)
        nsm = tri[0][3] if tri and tri[0][4] else 0
        # 「F2 臂真的跑了」的判据：桩计数器 gmsk（GatherMask 调用数）与 set（标量 UB 写）显著不同。
        #   F2 臂每核多 2048 次 jf 标量填 + 每桶每块 4 次 GatherMask ⇒ 两项都远大于稠密全扫；
        #   fail-safe 形状上两项必须**逐个相同**（那时两个二进制走同一条老路）。
        isrun = (stb.get('gmsk', 0) != stc.get('gmsk', 0)) or \
                (stb.get('set', 0) - stc.get('set', 0) > 1000)
        if ab != 'OK':
            bad += 1
            log('  !! %-25s A!=B  %s' % (name, ab))
        if cd != 'OK':
            bad += 1
            log('  !! %-25s C!=D  %s' % (name, cd))
        if isrun:
            fired += 1
        else:
            nz += 1
        log('%-28s %6d %5d %4d %4g | %-9s %-9s %6s %6d %7d %7d  %s' % (
            name, meta['n'], meta['m'], meta['k'], meta['r'], ab, cd,
            str(nsm) if nsm else '-', nf,
            stb.get('set', 0) - stc.get('set', 0), stb.get('gmsk', 0) - stc.get('gmsk', 0),
            'F2' if isrun else 'dense/scalar'))

    log('')
    log('-' * 112)
    log('口径计数（列 E = v504-f2count 探针；cand/H/moves 都是**算法真值**，与真机读数同一含义）')
    log('  真机 devlab 判据：整行作废的阈值是 cand>3000 或 H>1500（见 REPORT §7）')
    log('-' * 112)
    log('%-28s %8s %8s %8s %8s %6s %8s | %6s' % (
        'case', 'cand均', 'cand最大', 'H均', 'H最大', 'ns', 'moves均', 'cand/n'))
    gates = []
    for name, meta, c in cases:
        re_, _ = run(exE, c, os.path.join(OUTD, '%s.E.txt' % name))
        tri = probe_read(re_, meta['m'], meta['k']) if re_ else []
        live_tri = [t for t in tri if t[4]]
        if not live_tri:
            log('%-28s %8s | 探针未触发（F2 臂没进去；row0[0] >= 0 ⇒ 该行保持基线输出，读数作废）' % (
                name, '-'))
            continue
        cm = sum(t[0] for t in live_tri) / float(len(live_tri))
        cx = max(t[0] for t in live_tri)
        hm = sum(t[1] for t in live_tri) / float(len(live_tri))
        hx = max(t[1] for t in live_tri)
        mm = sum(t[2] for t in live_tri) / float(len(live_tri))
        nsm = live_tri[0][3]
        alive = '活' if (cx <= 3000 and hx <= 1500) else '死'
        gates.append((name, alive, cm / float(meta['n'])))
        log('%-28s %8.0f %8d %8.1f %8d %6d %8.1f | %6.3f  %s%s' % (
            name, cm, cx, hm, hx, nsm, mm, cm / float(meta['n']), alive,
            '' if len(live_tri) == len(tri) else '  （只有 %d/%d 行触发）' % (len(live_tri), len(tri))))
    log('')
    log('汇总：反例 %d 条；F2 臂真跑到 %d 条 / 原路 %d 条（共 %d）。' % (bad, fired, nz, len(cases)))
    if gates:
        log('      探针判活的用例 %d / %d 条；cand/n 中位 %.3f' % (
            sum(1 for g in gates if g[1] == '活'), len(gates),
            sorted(g[2] for g in gates)[len(gates) // 2]))
    log('边界（老实说）：本脚本证的是**算法与写入序跟标量路径逐字节等价**、以及 cand/H/moves 的**算法真值**；')
    log('  它**不**证明真机 API 名字/语义一定对（伪 API 是抄的形态），也**不**给 µs。')
    with io.open(os.path.join(HERE, 'f2ab.log'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(LOG) + '\n')
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
