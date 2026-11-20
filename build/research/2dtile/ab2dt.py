# -*- coding: utf-8 -*-
# =====================================================================
# [2dtile] v331-2dtile-fp32 的**整文件编译 + 伪 UB + 伪向量 API** 逐字节对拍
#
# 为什么需要它：tools/radius_hostsim.py 只抽 [CORE-BEGIN]..[CORE-END] 里的**标量代码**，
#   向量段虽然在 CORE 段**内**，hostsim 的 TU 却**不定义** RADIUS_HAVE_VEC
#   ⇒ 本地模拟器永远看不到向量路径。本脚本把整份 core 原样拼进 TU 并**定义**该宏，
#   用 build/research/2dtile/shim2dt.h（伪 UB + 伪向量 API）真跑向量路径。
#
# 三列：
#   col 0 = ops/radius/v325-multiplex   （基线：逐查询标量扫描，qblk=0）⇒ 语义 oracle
#   col 1 = ops/radius/v331-2dtile-fp32 （本包）
#   col 3 = ops/radius/v327-vecgate3    （第 139 炮，8/8 Pass 的向量门控）⇒ 只读，只为取流量计数
# 判据：col1 的输出与 col0 **逐 token 全等**（输出是 int64，逐 token = 逐字节）。
#
# 一条自我防护：每个用例都打印 col1 的 `dc`（GM->UB 元素数）。dc = 0 说明**向量分支根本没跑**，
#   那种"逐字节相同"是零证据（AGENTS §8.5 的坑）。所以表里专列 `vec?` 一栏。
#
# 覆盖（NOTES §6 的表就是本脚本打出来的）：
#   d = 2 / 3；n 跨整块边界 1023/1024/1025/4096/4097（另有 256/257/16385）；
#   K = 4 / 32 / 128；m < / = / > VEC_QB(32) 与 VEC_QT(256)；
#   ignSame 开/关（x 与 y 同点集）；r = 0（整段空）；"命中为空"；"命中顶满 K"；
#   probe=1 / seg=True（多批）/ fp16 —— 三种**不该被本包影响**的格（回归，dc 必须为 0）。
# 门控对冲：LAND(2/8) × {A+B, 只 A, 只 B} 六种组合各跑一遍敏感子集。
#
# 用法：python -B build/research/2dtile/ab2dt.py
#   日志写到 build/research/2dtile/ab2dt.log（UTF-8+LF）
# 退出码 0 = 全部逐字节相同且零反例。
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

# 控制台是 GBK（Windows）⇒ 日志里的 '⇒' 'µ' 之类会抛 UnicodeEncodeError。
# 这里只放宽**显示**，日志文件仍然写 UTF-8（见文件末尾 io.open(..., newline='\n')）。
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
PKG = {
    0: os.path.join(ROOT, 'ops', 'radius', 'v325-multiplex', 'op_kernel', 'radius.cpp'),
    1: os.path.join(ROOT, 'ops', 'radius', 'v331-2dtile-fp32', 'op_kernel', 'radius.cpp'),
    3: os.path.join(ROOT, 'ops', 'radius', 'v327-vecgate3', 'op_kernel', 'radius.cpp'),
    2: os.path.join(ROOT, 'ops', 'radius', 'v335-bigchunk-fp32', 'op_kernel', 'radius.cpp'),  # [v335] 新臂
}
VECCOL = {0: False, 1: True, 2: True, 3: True}
SHIM = os.path.join(HERE, 'shim2dt.h')
DRV = os.path.join(HERE, 'drv.cpp')
OUTD = os.path.join(HERE, '_out')
CASE = os.path.join(HERE, '_case.txt')
LOG = []


def log(s=''):
    print(s)
    LOG.append(s)


def compose(col, land, ga_off, gb_off):
    with io.open(SHIM, 'r', encoding='utf-8') as f:
        shim = f.read()
    with io.open(DRV, 'r', encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = SIM.extract_core(PKG[col])
    fl = ['#ifndef FPGATE_LAND', '#define FPGATE_LAND %d' % land, '#endif']
    if ga_off:
        fl.append('#define GATE_A_OFF 1')
    if gb_off:
        fl.append('#define GATE_B_OFF 1')
    tag = 'c%d_L%d_%s_%s' % (col, land, 'A0' if ga_off else 'A1', 'B0' if gb_off else 'B1')
    parts = [
        '// 自动生成，勿手改（build/research/2dtile/ab2dt.py）  %s' % tag,
        SIM.PRELUDE, SIM.HELPER, SIM.HALF_REF,
        '\n'.join(fl), shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1' if VECCOL[col] else '// 基线列：不定义 RADIUS_HAVE_VEC',
        core, drv,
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


def exe_for(col, land=8, ga_off=False, gb_off=False):
    key = (col, land, ga_off, gb_off)
    if key not in EXE:
        EXE[key] = compose(col, land, ga_off, gb_off)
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
        for pre in ('STAT ', 'GATE '):
            if ln.startswith(pre):
                for it in ln[len(pre):].split():
                    k, v = it.split('=')
                    d[k] = int(v)
    return d


def cloud(rng, m, d, half=400, step=0.5):
    # half=400 ⇒ 坐标落在 [-200,200] 的 0.5 格点上（2D 共 160801 个格位）⇒ r=6.0 时单点命中率
    #   ≈ pi*36/160801 ≈ 7e-4（n=4097 ⇒ 每查询约 3 个命中 ⇒ **扫满全部 x 块、门几乎全关**）。
    #   这正是用例 4 的真实形态（命中数 << K ⇒ 永远填不满 ⇒ 一趟走完）。
    # half=4 + r=100 留给"顶满 K / 门几乎全开"的极端格。
    return (rng.integers(-half, half + 1, size=(m, d)) * step).astype(np.float32)


def toks(raw):
    return raw.split()


def cmp_bytes(a, b):
    if a is None or b is None:
        return 'CRASH'
    ta, tb = toks(a), toks(b)
    if len(ta) != len(tb):
        return 'LEN %d/%d' % (len(ta), len(tb))
    bad = sum(1 for x, y in zip(ta, tb) if x != y)
    return 'OK' if bad == 0 else 'DIFF %d tok' % bad


def case_of(name, n, m, d, k, r, ign=False, dtype='f32', seed=1, nohit=False,
            same=False, bx=1, by=1, half=400, tailhit=False):
    rng = np.random.default_rng(seed)
    gx = cloud(rng, n, d, half)
    if same:
        assert n == m, name
        gy = gx.copy()
    else:
        gy = cloud(rng, m, d, half)
        if nohit:
            gy = (gy + np.float32(1000.0)).astype(np.float32)
    if tailhit:
        # 把 x 的**最后一个点**（尾块里唯一的有效点）钉到查询 0 上 ⇒ 强制尾块开门，
        #   同时验证 FAR 填充（1e30）不会造出假命中（假命中会多写槽 ⇒ 必 DIFF）。
        gx = gx.copy()
        gx[n - 1] = gy[0]
    if bx > 1 or by > 1:
        px = [int(round(n * i / bx)) for i in range(bx + 1)]
        py = [int(round(m * i / by)) for i in range(by + 1)]
    else:
        px, py = [0, n], [0, m]
    c = REF._mk_case(gx, gy, r, k, px, py, ignore_same=ign, dtype=dtype)
    return (name, c)


def main():
    os.makedirs(OUTD, exist_ok=True)
    log('=' * 108)
    log('[2dtile] v331-2dtile-fp32 整文件编译 / 伪 UB / 伪向量 API —— 与 v325 标量输出逐字节对拍')
    log('=' * 108)
    for c in (0, 1, 3):
        p = PKG[c]
        d = io.open(p, 'rb').read()
        log('  col%d  %-52s %6d B  md5 %s  crlf %d' % (
            c, os.path.relpath(p, ROOT).replace('\\', '/'), len(d),
            hashlib.md5(d).hexdigest().upper(), d.count(b'\r\n')))
    log('  shim2dt.h md5 %s  crlf %d' % (
        hashlib.md5(io.open(SHIM, 'rb').read()).hexdigest().upper(),
        io.open(SHIM, 'rb').read().count(b'\r\n')))

    cases = []
    R = 6.0   # 稀疏命中（≈3 命中/查询）⇒ 门几乎全关、扫满全部 x 块（用例 4 的形态）
    for d in (2, 3):
        for n in (1023, 1024, 1025, 4096, 4097):
            cases.append(case_of('n%d-d%d-k8-m40' % (n, d), n, 40, d, 8, R, seed=100 + n + d))
    for k in (4, 32, 128):
        cases.append(case_of('k%d-d2-n4097-m40' % k, 4097, 40, 2, k, R, seed=200 + k))
    for m in (5, 31, 32, 33, 250, 256, 257, 520):
        cases.append(case_of('m%d-d2-n4097-k16' % m, 4097, m, 2, 16, R, seed=300 + m))
    # 稠密命中（门几乎全开 / 立刻顶满 K）—— 与上面互补的极端
    cases.append(case_of('dense-d2-n4097-m33', 4097, 33, 2, 8, 2.0, half=4, seed=350))
    cases.append(case_of('dense-d3-n1025-m257', 1025, 257, 3, 8, 2.0, half=4, seed=351))
    cases.append(case_of('ign-on-d2-n4097', 4097, 4097, 2, 16, R, ign=True, same=True, seed=401))
    cases.append(case_of('ign-off-d2-n4097', 4097, 4097, 2, 16, R, ign=False, same=True, seed=401))
    cases.append(case_of('ign-on-d3-n1025', 1025, 1025, 3, 8, R, ign=True, same=True, seed=402))
    cases.append(case_of('ign-on-d3-n4097-m257', 4097, 257, 3, 8, R, ign=True, seed=403))
    cases.append(case_of('nohit-d2-n4097-m257', 4097, 257, 2, 8, 0.5, nohit=True, seed=501))
    cases.append(case_of('nohit-d3-n1025-m33', 1025, 33, 3, 8, 0.5, nohit=True, seed=502))
    cases.append(case_of('full-k8-d2-n4097', 4097, 4097, 2, 8, 100.0, same=True, half=4, seed=601))
    cases.append(case_of('full-k128-d3-n4097', 4097, 4097, 3, 128, 100.0, same=True, half=4, seed=602))
    cases.append(case_of('full-k128-d2-n1025-m33', 1025, 33, 2, 128, 100.0, half=4, seed=603))
    cases.append(case_of('r0-d2-n4097-m40', 4097, 40, 2, 8, 0.0, seed=701))
    cases.append(case_of('r0-d3-n1025-m257', 1025, 257, 3, 8, 0.0, seed=702))
    cases.append(case_of('n16385-d2-k32-m33', 16385, 33, 2, 32, R, seed=801))
    cases.append(case_of('n16385-d3-k4-m520', 16385, 520, 3, 4, R, seed=802))
    cases.append(case_of('n256-d2-m33', 256, 33, 2, 8, R, seed=803))
    cases.append(case_of('n257-d3-k32-m300', 257, 300, 3, 32, R, seed=804))
    cases.append(case_of('n4500-d2-k32-m33', 4500, 33, 2, 32, R, seed=805))
    cases.append(case_of('tailhit-d2-n1025', 1025, 33, 2, 8, R, tailhit=True, seed=806))
    cases.append(case_of('tailhit-d3-n4097', 4097, 33, 3, 8, R, tailhit=True, seed=807))
    # 回归格：**不该**被本包影响（fp16 / 多批 seg / n<256）
    cases.append(case_of('fp16-d2-n4097-m40', 4097, 40, 2, 8, R, dtype='f16', seed=901))
    cases.append(case_of('fp16-d3-n1025-m33', 1025, 33, 3, 8, R, dtype='f16', seed=902))
    # [v331b] 补回 fp16 臂后，fp16 的 `!seg ∧ n>=256` 格**真的会进向量臂** ⇒ 加 4 条把它压住
    #   （第 140 炮只做过 8 格真机，本地此前一条 fp16 向量格都没有）
    cases.append(case_of('fp16-d3-n1025-k32-m257-ign', 1025, 257, 3, 32, R, ign=True, dtype='f16', seed=906))
    cases.append(case_of('fp16-d2-n1024-m33-k4', 1024, 33, 2, 4, R, dtype='f16', seed=907))
    cases.append(case_of('fp16-d3-n4097-m520-k8', 4097, 520, 3, 8, R, dtype='f16', seed=908))
    cases.append(case_of('fp16-d2-n4500-k128-dense', 4500, 33, 2, 128, 2.0, dtype='f16', half=4, seed=909))
    cases.append(case_of('seg-d2-bx2by2-n4097', 4097, 40, 2, 8, R, bx=2, by=2, seed=903))
    cases.append(case_of('seg-d2-bx3by2-n1025', 1025, 40, 2, 8, R, bx=3, by=2, seed=904))
    cases.append(case_of('n128-d2-m33', 128, 33, 2, 8, R, seed=905))

    NEW = int(os.environ.get('AB_NEW', '1'))   # [v335] AB_NEW=2 => 跑 v335
    ex_b, ex_n, ex_o = exe_for(0), exe_for(NEW), exe_for(3)
    log('')
    log('-' * 108)
    log('主矩阵：LAND=8 / A+B 双路门都开；bn=1 与 bn=3 各跑一遍（bn=3 走 q0=m*bid/bn 分段）')
    log('-' * 108)
    log('%-24s %6s %5s %2s %4s %4s %5s %-11s %-11s %4s' % (
        'case', 'n', 'm', 'D', 'K', 'ign', 'dtype', 'bn=1', 'bn=3', 'vec?'))
    bad_total = 0
    stats = {}
    nvec = 0
    for name, c in cases:
        r1 = r3 = None
        for bn in (1, 3):
            rb, eb = run(ex_b, c, os.path.join(OUTD, '%s.b%d.base.txt' % (name, bn)), bn)
            rn, en = run(ex_n, c, os.path.join(OUTD, '%s.b%d.new.txt' % (name, bn)), bn)
            ro, eo = run(ex_o, c, os.path.join(OUTD, '%s.b%d.v327.txt' % (name, bn)), bn)
            if bn == 1:
                r1, r3 = cmp_bytes(rb, rn), cmp_bytes(rb, ro)
                stats[name] = (parse_stat(en), parse_stat(eo))
            else:
                if cmp_bytes(rb, rn) != 'OK':
                    r1 = '%s(bn3)' % cmp_bytes(rb, rn)
            if rn is None:
                bad_total += 1
        st, _ = stats[name]
        # 「向量分支到底跑没跑」的判据：进入 RadiusVecGateScan 必先造 1024 项字节偏移表
        #   （1024 次 SetValue），而标量路径一次 SetValue 都没有 ⇒ set >= 1024 ⟺ 真的进了向量分支。
        #   （AGENTS §8.5：不先证明"这条分支跑了"，逐字节相同等于零证据。）
        vec = 'YES' if st.get('set', 0) >= 1024 else 'NO'
        if vec == 'YES':
            nvec += 1
        if r1 != 'OK':
            bad_total += 1
        log('%-24s %6d %5d %2d %4d %4d %5s %-11s %-11s %4s' % (
            name, c.x.shape[0], c.y.shape[0], c.x.shape[1], c.k, int(c.ignore_same),
            c.dtype, r1, r3 if r3 else '-', vec))
    log('')
    log('主矩阵：%d 条用例 ⇒ 反例 %d 条；其中**向量分支真跑到**（set>=1024）的 %d 条，'
        % (len(cases), bad_total, nvec))
    log('  没跑到的 %d 条是 fp16 / seg / n<256 三种**结构上不该走本路径**的回归格（它们的 set 应为 0）'
        % (len(cases) - nvec))

    log('')
    log('-' * 108)
    log('结构性工作量（桩计数器；不是 µs —— 是"搬了多少元素 / 标量读了多少次 UB / 发了多少条向量指令"）')
    log('-' * 108)
    log('%-24s %10s %10s %8s | %9s %9s | %9s %9s' % (
        'case', 'dc(v327)', 'dc(v331)', '降幅', 'get(327)', 'get(331)', 'vec(327)', 'vec(331)'))
    ratio = []
    for name, c in cases:
        st, so = stats[name]
        dn, do = so.get('dc', 0), st.get('dc', 0)
        if do == 0:
            continue
        ratio.append((name, dn / float(do)))
        log('%-24s %10d %10d %8s | %9d %9d | %9d %9d' % (
            name, dn, do, '%.2fx' % (dn / float(do)),
            so.get('get', 0), st.get('get', 0), so.get('vec', 0), st.get('vec', 0)))
    if ratio:
        rs = sorted(r for _, r in ratio)
        log('dc(v327)/dc(v331)：最小 %.2fx，中位 %.2fx，最大 %.2fx'
            '（理论比 = v327 的 VEC_QB=16 → v331 的 VEC_QT=256 ⇒ 最多 16×；'
            'mq <= 256 时 v331 只需一遍 x、v327 需 ceil(mq/16) 遍 ⇒ 比值 = ceil(mq/16)）'
            % (rs[0], rs[len(rs) // 2], rs[-1]))
    log('注意 get 一栏**两列不可直接比**：v327 的标量复核读的是 **GM**（不进 get 计数），'
        'v331 的复核读的是 **UB**（进 get 计数）⇒ get 变大正是"把 GM 读换成 UB 读"的代价，'
        '而 GM 读每次要付 ~300+ cycle 延迟、UB 读是个位数。')

    log('')
    log('-' * 108)
    log('门控双假设 OR 的**每一腿都够**：LAND(2/8) × {A+B, 只A, 只B} × 敏感子集')
    log('-' * 108)
    want = {'n1025-d2-k8-m40', 'n4097-d3-k8-m40', 'k128-d2-n4097-m40', 'm257-d2-n4097-k16',
            'ign-on-d2-n4097', 'full-k8-d2-n4097', 'nohit-d2-n4097-m257', 'n16385-d2-k32-m33'}
    sens = [x for x in cases if x[0] in want]
    log('敏感子集 %d 条：%s' % (len(sens), ', '.join(x[0] for x in sens)))
    log('')
    log('%-5s %-5s %-5s %-9s %-11s %-11s %s' % (
        'LAND', 'A门', 'B门', '逐字节', 'A_pos(7格)', 'B_pos(7格)', '说明'))
    bad_hedge = 0
    pos = {}
    live = [x for x in sens if not x[0].startswith('nohit')]
    for land in (2, 8):
        for (ga, gb) in ((False, False), (False, True), (True, False)):
            ex = exe_for(NEW, land, ga, gb)
            bad = []
            for name, c in sens:
                rb, _ = run(ex_b, c, os.path.join(OUTD, '%s.hedge.base.txt' % name), 1)
                rn, en = run(ex, c, os.path.join(OUTD, '%s.hedge.new.txt' % name), 1)
                st = parse_stat(en)
                pos[(land, ga, gb, name)] = (st.get('A_pos', 0), st.get('B_pos', 0))
                rr = cmp_bytes(rb, rn)
                if rr != 'OK':
                    bad.append('%s:%s' % (name, rr))
            bad_hedge += len(bad)
            ap = sum(pos[(land, ga, gb, n)][0] for n, _ in live)
            bp = sum(pos[(land, ga, gb, n)][1] for n, _ in live)
            log('%-5d %-5s %-5s %-9s %-11d %-11d %s' % (
                land, 'off' if ga else 'on', 'off' if gb else 'on',
                'OK %d/%d' % (len(sens) - len(bad), len(sens)), ap, bp,
                ' '.join(bad) if bad else '同字节'))
    # 不变量：A 组只在"门 A 开着"时被顶起，B 组只在"门 B 开着"时被顶起；
    #   且**单开一腿**与"双开"在各自那一组上必须给出**完全相同**的开门块数
    #   ⇒ 证明两腿互不依赖、任一腿单开都够（这就是对冲的意义）。
    log('')
    inv = 0
    for land in (2, 8):
        for nm in [n for n, _ in live]:
            a2 = pos[(land, False, False, nm)]
            aA = pos[(land, False, True, nm)]
            aB = pos[(land, True, False, nm)]
            if a2[0] != aB[0]:
                inv += 1
                log('  ⚠ LAND=%d %s: A_pos 双开 %d vs 只B %d' % (land, nm, a2[0], aB[0]))
            if a2[1] != aA[1]:
                inv += 1
                log('  ⚠ LAND=%d %s: B_pos 双开 %d vs 只A %d' % (land, nm, a2[1], aA[1]))
    log('归约计数一致性（**注意**：`*_OFF` 只跳过 `dst.p[r*LAND]=m` 那一句，不跳过归约调用 ⇒')
    log('  这一项必然一致，它只证明"归约照常跑"；真正的判据是上面那张表的**逐字节**一列）：不一致 %d 处' % inv)
    for nm in [n for n, _ in live][:2]:
        log('  例 %s：LAND=8 双开 A_pos=%d B_pos=%d' % (
            nm, pos[(8, False, False, nm)][0], pos[(8, False, False, nm)][1]))
    log('  （nohit 那格 A_pos=B_pos=0 是**正确行为**：确实一个命中都没有 ⇒ 门本该全关）')
    log('')
    log('汇总：主矩阵反例 %d 条；门控对冲反例 %d 条；归约计数不一致 %d 处（见上方说明，这一项不构成判据）。'
        % (bad_total, bad_hedge, inv))
    log('边界（老实说）：本脚本证明的是**算法与写入序与标量路径逐字节等价**；')
    log('  它**不**证明真机 API 名字/语义一定对（伪 API 是我抄的形态），也**不**给出 µs。')

    with io.open(os.path.join(HERE, 'ab2dt.log'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(LOG) + '\n')
    return 0 if (bad_total == 0 and bad_hedge == 0 and inv == 0) else 1


if __name__ == '__main__':
    sys.exit(main())
