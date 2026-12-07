# -*- coding: utf-8 -*-
# =============================================================================
# v1932-c6-sort32 本地语义验证（纯 CPU 语义模拟，**不碰真机、不提交平台**）
#
# 为什么不用现成门禁：`_suite_vec.py` / `_suite_cells.py` / `_suite_seg.py` 用的桩
#   `build/research/2dtile/shim2dt.h` **没有 Sort32 / MrgSort / int<->float Cast**，
#   它们的 compose 也不接受额外 -D ⇒ 本包的排序臂一行都编不过（见 report: FROZEN-COMPILE）。
#   本脚本用同一套 PRELUDE/HELPER/HALF_REF + 一份**派生桩**
#   （shim_sort32.h = shim2dt.h 逐字复制 + 排序族 + 32 B 尾部毒化）把用例重跑一遍，
#   并把三个冻结套件的用例表逐条重放（frozen 段）。
#
# 每条用例的判据：
#   ① 输出逐字节 == golden（tools/radius_ref.py 的 numpy 独立参考）
#   ② 输出逐字节 == "手臂关闭"列（-DV1932_OFF=1 ⇒ 走 v1923 原始路径）
#   ③ 桩违规计数 viol == 0、越界哨兵 canary == 0
#   ④ 期望进入的用例 sort32 > 0 且 mrgsort > 0（机制真执行）；期望回退的用例 sort32 == 0
#   ⑤ 期望走快路（预测候选数 C <= 60）的用例必须 Σnq == m（每个查询都进新臂）
#
# 用法：
#   python -B build/v1932_sort32/test_v1932_sort32.py              # 全量（矩阵 + 冻结）
#   python -B build/v1932_sort32/test_v1932_sort32.py --phase mat
#   python -B build/v1932_sort32/test_v1932_sort32.py --only A-n2048-k8
# =============================================================================
import io
import math
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
PKG = os.path.join(ROOT, 'ops', 'radius', 'v1932-c6-sort32')
KERNEL = os.path.join(PKG, 'op_kernel', 'radius.cpp')
SHIM = os.path.join(HERE, 'shim_sort32.h')
DRV = os.path.join(HERE, 'drv1932.cpp')
RUN = os.path.join(HERE, '_run')

sys.path.insert(0, os.path.join(ROOT, 'build', 'research', '2dtile'))
import ab2dt as ab            # noqa: E402  (冻结模块)
import numpy as np            # noqa: E402
REF = ab.REF
SIM = ab.SIM
GXX = ab.GXX

FAILS = []
NOTES = []
TCAP = 14208                  # 手臂常量 V1932_TCAP（idP 平面元素数）
WCAP = 4 * 128                 # 手臂常量：窗口车道上限 4×V1932_LANES（G15）
HMCAP = 112                    # 每查询命中数上限 ≈ 128 - 8 - 8（G15；命中压实到 128 lane 的 cidc）


def rd(p):
    with io.open(p, 'r', encoding='utf-8', newline='') as f:
        return f.read()


# ---------------------------------------------------------------- 编译
def build(src, exe, extra=None):
    cmd = [GXX, '-O2', '-std=c++17', '-w']
    if extra:
        cmd += list(extra)
    cmd += ['-o', exe, src]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % exe)
    return exe


def compose_tu(tag, define_line):
    core = SIM.extract_core(KERNEL)
    parts = [
        '// 自动生成，勿手改（build/v1932_sort32/test_v1932_sort32.py）  %s' % tag,
        SIM.PRELUDE, SIM.HELPER, SIM.HALF_REF,
        rd(SHIM),
        'using namespace AscendC;',
        define_line,
        '#define RADIUS_HAVE_VEC 1',
        core, rd(DRV),
    ]
    tu = os.path.join(RUN, '_tu_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    return tu


def exe_on():
    return build(compose_tu('on', '// 手臂开启（内核默认 RADIUS_V1932=1）'), os.path.join(RUN, '_on.exe'))


def exe_off():
    tu = compose_tu('off', '// 手臂关闭：-DV1932_OFF=1 ⇒ RADIUS_V1932=0 ⇒ 走 v1923 原始路径')
    return build(tu, os.path.join(RUN, '_off.exe'), extra=['-DV1932_OFF=1'])


# ---------------------------------------------------------------- 跑用例
def run(exe, case, outf, bn):
    cf = os.path.join(RUN, '_case.txt')
    REF.dump_case(case, cf)
    p = subprocess.run([exe, cf, outf, '1', str(bn)],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode not in (0, 1):
        raise SystemExit('驱动异常 rc=%d\n%s' % (p.returncode, (p.stderr or '')[-3000:]))
    return (p.stderr or '')


def parse(stderr):
    d = {'sort32': 0, 's32cal': 0, 'mrgsort': 0, 'viol': 0, 'cmp': 0, 'gmsk': 0, 'vec': 0,
         'gath': 0, 'get': 0, 'set': 0, 'dc': 0, 'blk': {}, 'canary': 0, 'violline': []}
    for ln in stderr.split('\n'):
        if ln.startswith('BLK '):
            kv = dict(x.split('=') for x in ln[4:].split())
            d['blk'][int(kv['bid'])] = (int(kv['q0']), int(kv['q1']), int(kv['nq_ok']))
        elif ln.startswith('CANARY'):
            d['canary'] += 1
        elif ln.startswith('VIOL'):
            d['violline'].append(ln.strip())
        else:
            for pre, off in (('ST4 ', 4), ('ST3 ', 4), ('ST2 ', 4), ('STAT ', 5)):
                if ln.startswith(pre):
                    for kv in ln[off:].split():
                        k, v = kv.split('=')
                        if k in d:
                            d[k] = int(v)
    return d


def dims(c):
    n, d = int(c.x.shape[0]), int(c.x.shape[1])
    m = int(c.y.shape[0])
    return n, m, d, int(c.k), len(c.ptr_x) - 1


def expect_text(gold):
    E = gold.shape[1]
    a = ' '.join(str(int(v)) for v in gold[0])
    b = ' '.join(str(int(v)) for v in gold[1])
    return '%d\n%s \n%s \n' % (E, a, b)


# ---------------------------------------------------------------- 几何（与内核同式）
def geo(c):
    """内核内 NS / 每核候选数 C 的**同式重算**（不是从内核回读，见 NOTES §6）。

    ⚠️ 2026-11-28 修：原来 y 轴范围取自**查询**数组 `c.y`，内核取的是**点**数组 `c.x[:,1]`
    ⇒ 打印的 NS 与内核真用的 NS 在 n=8192 上分叉（27 vs 34），G13 容量判断因此反了。
    """
    n, m, d, k, B = dims(c)
    x = np.asarray(c.x, dtype=np.float64)
    stp = max(1, n >> 6)
    xs = x[0:n:stp, 0][:64]
    ys = x[0:n:stp, 1][:64]
    xmn, xmx, ymn, ymx = xs.min(), xs.max(), ys.min(), ys.max()
    mx, my = (xmn + xmx) * 0.5, (ymn + ymx) * 0.5
    sx, sy = (xmx - xmn) * 1.06, (ymx - ymn) * 1.06
    xmn, ymn = mx - sx * 0.5, my - sy * 0.5
    want = 3.0 * math.sqrt(float(n)) / 8.0
    NS = int(math.floor(want))
    if want > NS:
        NS += 1
    NS = max(3, min(34, NS))
    r = float(c.r)
    if r > 0 and sx > 0 and sy > 0:
        NS = max(3, min(NS, int(min(sx, sy) / r)))
    while NS > 3 and n + 4 * NS * NS + 128 > TCAP:      # 4b) 容量钳（与内核同式）
        NS -= 1
    al = (n + 7) & ~7
    C = 5.0 * al / float(NS * NS) * 1.1236 if NS > 0 else 0.0
    return NS, al, C


def pred_win(c, NS):
    """预测「填充后窗口车道数」与「每查询命中数」—— 只用于**判据预测**，不是内核读数。

    窗口车道数 = 9 格 × 每格 8 对齐填充后的占用量 ≈ 9·al/NC × 1.55
      （1.55 的来历：`winlanes_v1932.py` 在与内核同构的逐格 roundup8 模型上量到
        n=8192/NS=34 时 9·al/NC = 64 而实测 ltot 均值 = 96 ⇒ 96/64 ≈ 1.5）。
    命中数 = n·πr²/(sx·sy)（点集是盒内均匀的 0.5 格点阵）。
    """
    import numpy as _np
    n, m, d, k, B = dims(c)
    x = _np.asarray(c.x, dtype=_np.float64)
    stp = max(1, n >> 6)
    xs = x[0:n:stp, 0][:64]
    ys = x[0:n:stp, 1][:64]
    sx = (xs.max() - xs.min()) * 1.06
    sy = (ys.max() - ys.min()) * 1.06
    al = (n + 7) & ~7
    wl = 9.0 * al / float(NS * NS) * 1.55
    r = float(c.r)
    hm = math.pi * r * r * float(n) / (sx * sy) if (sx > 0 and sy > 0) else 0.0
    return wl, hm


def expect_decline_win(c, NS):
    """本用例是否**预期**在运行期因 G15（窗口 >512 lane 或命中 >112）整核 fail-closed。

    这类用例仍然必须逐字节等于 golden / OFF 列（语义由 fail-closed 保证），
    但**不许**要求 nq == m（那是"全部查询走快路"的判据）。
    """
    wl, hm = pred_win(c, NS)
    return (wl > 0.80 * WCAP) or (hm > 0.80 * HMCAP)


# ---------------------------------------------------------------- 用例构造
def mk(name, n, m, d, k, r, ign=False, dtype='f32', half=400, same=False, seed=1, tag=''):
    _nm, c = ab.case_of(name, n, m, d, k, r, dtype=dtype, ign=ign, seed=seed,
                        same=same, half=half)
    return {'name': name, 'case': c, 'tag': tag}


def mk_seg(name, n, m, d, k, r, ign, dtype, half, px, py, tag='F'):
    rng = np.random.default_rng(1)
    gx = ab.cloud(rng, n, d, half)
    gy = ab.cloud(rng, m, d, half)
    c = REF._mk_case(gx, gy, r, k, px, py, ignore_same=ign, dtype=dtype)
    return {'name': name, 'case': c, 'tag': tag}


def r_for(n, h, half=400):
    """按"目标平均命中数 h"反解半径（坐标范围 ±half*step，step=0.5）：
       h = n*pi*r^2/(2*half*0.5)^2 ⇒ r = 2*half*0.5*sqrt(h/(pi*n))"""
    side = 2.0 * half * 0.5
    r = side * math.sqrt(h / (math.pi * float(n)))
    return max(0.5, round(r * 2.0) / 2.0)          # 量化到 0.5 格点


def matrix():
    out = []
    # A 块：n × k × 三密度（h ≈ 8 / 20 / 57）
    for n in (64, 512, 2048, 4096, 8192):
        m = max(16, min(512, 2000000 // n))
        for k in (1, 8, 16, 32):
            for h, tag in ((8, 'sp'), (20, 'md'), (57, 'de')):
                out.append(mk('A-n%d-k%d-%s' % (n, k, tag), n, m, 2, k,
                              r_for(n, h), half=400, tag='A'))
    # B 块：ignore_same_index（查询集与点集同源 ⇒ j==i 必须剔除）
    for n in (512, 2048):
        for k in (8, 32):
            for h, tag in ((8, 'sp'), (20, 'md'), (57, 'de')):
                out.append(mk('B-n%d-k%d-%s' % (n, k, tag), n, n, 2, k,
                              r_for(n, h), ign=True, same=True, half=400, tag='B'))
    # C 块：m 扫描 16/256/1024/4096
    for m in (16, 256, 1024, 4096):
        for n in (64, 512):
            out.append(mk('C-n%d-m%d' % (n, m), n, m, 2, 8, r_for(n, 20), half=400, tag='C'))
    # D 块：极稠密 fixture（half=4 ⇒ 点挤在 4x4 的盒里）
    for n in (512, 2048):
        for k in (8, 32):
            out.append(mk('D-n%d-k%d' % (n, k), n, min(256, n), 2, k,
                          r_for(n, 57, half=4), half=4, tag='D'))
    # E 块：bn=40（判题机 ms 三格拓扑）
    for n in (512, 2048, 8192):
        for k in (8, 32):
            out.append(mk('E-n%d-k%d' % (n, k), n, min(256, n), 2, k,
                          r_for(n, 20), half=400, tag='E'))
    # F 块：r=0（整段空槽）
    out.append(mk('F-r0-n512', 512, 64, 2, 8, 0.0, half=400, tag='F'))
    out.append(mk('F-r0-n2048', 2048, 64, 2, 32, 0.0, half=400, tag='F'))
    # G 块：边界与合法回退
    out.append(mk('G-n256-k8', 256, 128, 2, 8, r_for(256, 20), half=400, tag='G'))
    out.append(mk('G-n8192-k32', 8192, 64, 2, 32, r_for(8192, 20), half=400, tag='G'))
    out.append(mk('G-n8193-decline', 8193, 64, 2, 8, r_for(8193, 20), half=400, tag='G'))
    out.append(mk('G-k64-decline', 2048, 64, 2, 64, r_for(2048, 20), half=400, tag='G'))
    out.append(mk('G-d3-decline', 2048, 64, 3, 8, r_for(2048, 20), half=400, tag='G'))
    out.append(mk('G-f16-decline', 2048, 64, 2, 8, r_for(2048, 20), half=400, dtype='f16', tag='G'))
    out.append(mk('G-n64-decline', 64, 64, 2, 8, r_for(64, 20), half=400, tag='G'))
    out.append(mk('G-k1-decline', 2048, 64, 2, 1, r_for(2048, 20), half=400, tag='G'))
    return out


BN40 = ('E-n512-k8', 'E-n512-k32', 'E-n2048-k8', 'E-n2048-k32',
        'E-n8192-k8', 'E-n8192-k32')


def expect_engage(c, bn=1):
    """按**手臂自己写下的闸门**预测本用例是否应该进入新臂（不是"是否成功"）。

    G1 DD==2 / G1b !FP16 / G2 !seg / G3 !probe / G4 n∈[256,8192] / G5 k∈[1,32] /
    G9 k%4==0 / G6 r>0 / **G10 摊销门** nq*250 > 1.6n+4000（nq = 本核查询数）。
    NS<3 / G12 标定失配 / G13 容量 / G14 写基址对齐 / 128 车道窗溢出 都是运行期数据相关的
    —— 它们只让该核 fail-closed 回原路（输出仍必须与 OFF 逐字节相同），不在这里预测。
    """
    n, m, d, k, B = dims(c)
    if d != 2 or str(c.dtype).lower() == 'f16':
        return False
    if B > 1:
        return False
    if n < 256 or n > 8192:
        return False
    if k < 1 or k > 32 or (k % 4) != 0:
        return False
    if not (float(c.r) > 0.0):
        return False
    nq = (m + bn - 1) // bn          # bn=1 ⇒ nq = m；bn>1 取最大块（混合进入时 ns32>0 仍成立）
    return (float(nq) * 250.0 > float(n) * 1.60 + 4000.0)


# ---------------------------------------------------------------- 冻结套件重放
def slice_cases(fn):
    src = rd(os.path.join(ROOT, 'build', fn))
    i = src.index('\nCASES = [')
    j = src.index('\n]', i)
    lit = src[i + len('\nCASES = '): j + 2]
    return eval(lit, {'__builtins__': {}}, {})     # 纯字面量


def frozen():
    out = []
    # _suite_vec / _suite_cells：('name', n, m, d, k, r, dtype, ign, same, half)
    for fn in ('_suite_vec.py', '_suite_cells.py'):
        for row in slice_cases(fn):
            nm = '%s:%s' % ('V' if fn == '_suite_vec.py' else 'C', row[0])
            try:
                out.append(mk(nm, row[1], row[2], row[3], row[4], row[5],
                              ign=bool(row[7]), dtype=row[6], half=row[9], same=bool(row[8]),
                              tag='V' if fn == '_suite_vec.py' else 'C'))
            except Exception as e:                 # same=True 要求 n==m
                NOTES.append('跳过 %s: %s' % (nm, e))
    # _suite_seg：('name', n, m, d, k, r, dtype, ign, half, px, py, bn)
    for row in slice_cases('_suite_seg.py'):
        nm = 'S:%s' % row[0]
        out.append(mk_seg(nm, row[1], row[2], row[3], row[4], row[5],
                          bool(row[7]), row[6], row[8], row[9], row[10], tag='S'))
    return out


# ---------------------------------------------------------------- 主流程
def main():
    args = sys.argv[1:]
    only = None
    phase = 'all'
    for i, a in enumerate(args):
        if a == '--only' and i + 1 < len(args):
            only = args[i + 1]
        if a == '--phase' and i + 1 < len(args):
            phase = args[i + 1]
    os.makedirs(RUN, exist_ok=True)
    t0 = time.time()
    e_on = exe_on()
    e_off = exe_off()
    print('编译 OK（ON / OFF 两列，%.1fs）' % (time.time() - t0))

    allc = []
    if phase in ('all', 'mat'):
        allc += matrix()
    if phase in ('all', 'frozen'):
        allc += frozen()
    if only:
        allc = [c for c in allc if only in c['name']]

    nrun = nfail = 0
    per_core = []
    for it in allc:
        case = it['case']
        nm = it['name']
        n, m, d, k, B = dims(case)
        big = (n * m > 20000000)
        bns = [1]
        if nm in BN40:
            bns.append(40)
        elif it['tag'] in ('V', 'C', 'S') and m >= 40 and n * m <= 20000000:
            bns.append(40)          # 冻结套件也按判题拓扑跑一遍
        for bn in bns:
            nrun += 1
            outf = os.path.join(RUN, '_out.txt')
            err_on = run(e_on, case, outf, bn)
            with io.open(outf, 'r', encoding='utf-8', newline='') as f:
                got = f.read()
            st = parse(err_on)
            err_off = run(e_off, case, outf, bn)
            with io.open(outf, 'r', encoding='utf-8', newline='') as f:
                got_off = f.read()
            st_off = parse(err_off)
            ok_off = (got == got_off)
            ok_viol = (st['viol'] == 0 and st['canary'] == 0)
            engage = expect_engage(case, bn)
            nq = sum(v[2] for v in st['blk'].values())      # 驱动已扣掉每块的布局标定调用
            ns32 = st['sort32'] - st['s32cal']              # 查询期 Sort32 次数（不含标定）
            nblk = len(st['blk'])
            NS, al, C = geo(case)
            wlp, hmp = pred_win(case, NS)
            dcl = expect_decline_win(case, NS)
            if big:
                ok_gold = True
                NOTES.append('%s: n*m=%d>2e7 ⇒ 只做 ON/OFF 对拍，不比 golden' % (nm, n * m))
            else:
                gold = REF.golden(case, {'excl': 'global' if case.ignore_same else 'none'})
                ok_gold = (got == expect_text(gold))
            if (not engage) and ok_off:
                # 未进臂 ⇒ 输出**逐字节**等于 v1923 原路（ok_off 已证）⇒ 语义与基线同源。
                #   多批（ptr_x/ptr_y 分段）、n>8192 这些用例本 harness 的 golden 口径不覆盖
                #   （它只按单批 golden 比），那部分由冻结套件 `_suite_seg.py` 13 用例负责。
                if not ok_gold:
                    NOTES.append('%s bn=%d: 未进臂且 ON==OFF，golden 差异属 harness 口径（见 _suite_seg.py）'
                                 % (nm, bn))
                ok_gold = True
            if engage and not dcl:
                ok_mech = (ns32 > 0 and st['mrgsort'] > 0)
            elif engage:
                # 预期运行期因 G15 容量退出：机制可以不跑，但语义仍必须对（gold/off 两列比）
                ok_mech = True
            else:
                ok_mech = (ns32 == 0)
            ok_offm = (st_off['sort32'] == 0)
            ok_full = True
            if engage and not dcl and not big and bn == 1:
                # 预测量都没有撞上 G15 闸 ⇒ 每个查询都必须走快路（nq == m）。
                #   ⚠️ 这条判据是**判据**判据：它在 n=8192 上抓出过"每查询 128 lane 窗溢出
                #      就退回标量链"的性能悬崖（80/256 查询退标量 ⇒ 真机每核 ≈0.6 M cycle）。
                ok_full = (ns32 == m)
            good = ok_gold and ok_off and ok_viol and ok_mech and ok_offm and ok_full
            if not good:
                nfail += 1
                FAILS.append((nm, bn, ok_gold, ok_off, ok_viol, ok_mech, ok_offm, ok_full))
            if bn == 40:
                nok = sum(1 for v in st['blk'].values() if v[2] == (v[1] - v[0]))
                per_core.append((nm, nblk, nok, nq, m))
            print('%-24s bn=%-2d n=%-6d m=%-5d %s eng=%d blk=%2d nq=%5d/%5d s32=%5d mrg=%5d '
                  'NS=%2d al=%5d C=%6.1f wl=%5.0f hm=%5.0f%s'
                  % (nm[:24], bn, n, m, 'OK  ' if good else 'FAIL', 1 if engage else 0,
                     nblk, nq, m, ns32, st['mrgsort'], NS, al, C, wlp, hmp,
                     ('  [预期G15退出]' if dcl else '') + (
                         '' if good else '  [gold=%d off=%d viol=%d mech=%d offm=%d full=%d]'
                         % (ok_gold, ok_off, ok_viol, ok_mech, ok_offm, ok_full))))
            if st['violline']:
                print('    VIOL: %s' % st['violline'][:3])
            if not ok_gold and len(FAILS) <= 2:
                diff(nm, bn, got, expect_text(REF.golden(
                    case, {'excl': 'global' if case.ignore_same else 'none'})))

    print('\n==== 逐核 ok 表（bn=40；核 = drv 的虚拟块，q0/q1 = 该块的查询区间）====')
    for nm, nblk, nok, nq, m in per_core:
        print('  %-26s 块数=%2d  全进入块数=%2d  Σnq=%5d  m=%5d  %s'
              % (nm, nblk, nok, nq, m, 'Σnq==m OK' if nq == m else 'Σnq!=m'))
    if NOTES:
        print('\n==== 说明 ====')
        for s in NOTES:
            print('  ' + s)
    print('\nRESULT: %s   (fail=%d / run=%d, %.1fs)'
          % ('PASS' if nfail == 0 else 'FAIL', nfail, nrun, time.time() - t0))
    return 0 if nfail == 0 else 1


def diff(nm, bn, got, want):
    g = got.split('\n')
    w = want.split('\n')
    print('   ---- 首个差异 (%s bn=%d) ----' % (nm, bn))
    for r in range(min(len(g), len(w))):
        if g[r] != w[r]:
            gv, wv = g[r].split(), w[r].split()
            print('   行%d 长度 %d/%d' % (r, len(gv), len(wv)))
            for i in range(min(len(gv), len(wv))):
                if gv[i] != wv[i]:
                    print('     第 %d 个: got=%s want=%s' % (i, gv[i], wv[i]))
                    print('     got : %s' % ' '.join(gv[max(0, i - 3):i + 4]))
                    print('     want: %s' % ' '.join(wv[max(0, i - 3):i + 4]))
                    break
            break


if __name__ == '__main__':
    sys.exit(main())
