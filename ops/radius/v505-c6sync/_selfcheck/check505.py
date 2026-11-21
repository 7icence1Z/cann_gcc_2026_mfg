# -*- coding: utf-8 -*-
"""v505-c6sync 的**逐槽自检**（本地 shim，不进提交面）。

为什么要单独写：`build/_suite_vec.py` 的 29 个用例里**只有 1 个**（`n16385-d2-k32`）会走本包
新加的「每 N 条查询一组同步」路径，而且它只证明「向量臂 == 标量链」。历史上
`v383`/`v384` 都是 `_suite_vec` 29/29 + `rc=0` 仍然 WA 的 ⇒ 这里补三件 `_suite_vec` 不做的事：

  ① **新路径 vs 原路径**：把 v501-thin（血统，真机 8/8 Pass）与本包的 **B 列**（都定义
     `RADIUS_HAVE_VEC`）各编一份，在 **c6 形状**（`D=2 ∧ fp32 ∧ K=32 ∧ 单批`）上逐字节对拍。
     这是"新代码 == 老代码"的直接证据，不是"新代码 == 标量链"的间接证据。
  ② **新路径真的跑了**：shim 的 `bar` 计数（`PipeBarrier` 次数）打到 stderr。c6 形状上
     v505 的 `bar` 必须**显著低于** v501；非 c6 形状上必须**逐值相同**（fail-safe 的构造性证据）。
     没有这一条，①的"逐字节相同"可能只是新路径压根没进（空跑）。
  ③ **逐槽**：比较的是两个内核落盘的**全部 `2·m·K` 个 int64**（`cmp_bytes` 逐 token），
     不是抽样、不是摘要 ⇒ 槽序错位、跨查询交错、空槽漏写都会被抓到。

一键复跑（在仓库根目录）：
    python -X utf8 -B ops\\radius\\v505-c6sync\\_selfcheck\\check505.py
退出码 0 = 全部 PASS。

边界：本脚本只证明**语义/槽序/准入**，不证明真机 µs，也不证明真机 API 名字与硬件依赖判对
（`shim2dt.h` 的 `PipeBarrier`/`SetFlag`/`WaitFlag` 都是计数空操作）。
"""
import hashlib
import io
import importlib.util
import os
import subprocess
import sys
import zlib

try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)                       # ops/radius/v505-c6sync
ROOT = os.path.abspath(os.path.join(PKG, '..', '..', '..'))
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')
K505 = os.path.join(PKG, 'op_kernel', 'radius.cpp')
K501 = os.path.join(ROOT, 'ops', 'radius', 'v501-thin', 'op_kernel', 'radius.cpp')
assert os.path.isfile(AB), AB
assert os.path.isfile(K505), K505
assert os.path.isfile(K501), K501

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

OUTD = os.path.join(HERE, '_out')
os.makedirs(OUTD, exist_ok=True)
# ab2dt 的用例文件是单一共享路径 ⇒ 按 PID 分文件，避免与并行的套件互相盖写（21:1x 踩过）
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

NB_C6 = 512          # c6 的块宽（RadiusGridScan 里 DD==2 && !FP16 && k<64 的分支）
QM = 512             # GRID_QMAX


# =====================================================================================
# UB 预算表（与 kernel 里 `RadiusGridScan` 的偏移累加逐行对应；改 kernel 必须同步改这里）
# =====================================================================================
def ub_layout(dd, fp16, k_small, bqn):
    """复算 RadiusGridScan 的 UB 偏移；返回 dict（字节）。k_small=True ⇒ NB=512（c6 分支）。"""
    nb = NB_C6 if (dd == 2 and not fp16 and k_small) else (2048 if dd == 2 else 2048)
    cur = 0

    def al(x):
        return (x + 63) & ~63

    lv_mk = ((nb // 8 + 32) + 31) // 32 * 32
    o_mk = cur
    cur = al(cur + lv_mk)
    o_c0 = cur; cur = al(cur + nb * 4)
    o_c1 = cur; cur = al(cur + nb * 4)
    o_c2 = cur; cur = al(cur + (nb if dd == 3 else 1) * 4)
    o_d2 = cur; cur = al(cur + nb * 4)
    o_tt = cur; cur = al(cur + nb * 4)
    o_ix = cur; cur = al(cur + nb * 4)
    o_ixb = cur; cur = al(cur + nb * 4)          # NRC_GM_PLANE == 0
    o_raw = cur; cur = al(cur + nb * dd * 4)
    o_rawh = cur; cur = al(cur + (nb * dd * 2 if fp16 else 0))
    o_qy0 = cur; cur = al(cur + QM * 4)
    o_qy1 = cur; cur = al(cur + QM * 4)
    o_qy2 = cur; cur = al(cur + (QM if dd == 3 else 1) * 4)
    o_qct = cur; cur = al(cur + QM * 4)
    o_qfl = cur; cur = al(cur + QM * 4)
    ub_end = cur
    o_w0 = al(ub_end)
    o_w1 = o_w0 + 4096 * 8
    w_end = o_w1 + 4096 * 8
    # [v505] 追加区
    bq_mask = al(lv_mk)
    bq_sel = al(nb * 4)
    o_bqmk = al(w_end)
    o_bqsel = o_bqmk + bqn * bq_mask
    bq_end = o_bqsel + bqn * bq_sel
    return dict(nb=nb, lv_mk=lv_mk, ub_end=ub_end, w_end=w_end, bq_mask=bq_mask,
                bq_sel=bq_sel, o_bqmk=o_bqmk, o_bqsel=o_bqsel, bq_end=bq_end,
                per_query=bq_mask + bq_sel, bqn=bqn)


def print_budget():
    print('== UB 预算（本脚本复算 kernel 的偏移累加；闸 = 188 KiB = 192512 B）==')
    print('  %-28s %6s %7s %8s %8s %8s %8s %9s' % (
        '形状', 'NB', 'ubEnd', 'wEnd', 'BQN', '每查询', 'BQ 区', '峰值(含BQ)'))
    rows = [
        ('c6: DD2 fp32 k<64', 2, False, True, 4),
        ('DD2 fp32 k>=64', 2, False, False, 4),
        ('DD3 fp32 k<64', 3, False, True, 1),
        ('DD2 fp16 k<64', 2, True, True, 1),
        ('DD3 fp16 k<64', 3, True, True, 1),
    ]
    out = []
    for (nm, dd, f16, ks, bqn) in rows:
        L = ub_layout(dd, f16, ks, bqn)
        peak = L['bq_end']
        out.append(L)
        print('  %-28s %6d %7d %8d %8d %8d %8d %9d  (%.1f%% of 188KiB) %s' % (
            nm, L['nb'], L['ub_end'], L['w_end'], L['bqn'], L['per_query'],
            L['bq_end'] - L['o_bqmk'], peak, 100.0 * peak / (188 * 1024),
            'OK' if peak <= 188 * 1024 else 'OVER'))
    L = out[0]
    print('  c6 明细：掩码 128 B/查询 + 压实落点 2048 B/查询 = 2176 B/查询；4 条 = %d B' % (
        L['bq_end'] - L['o_bqmk']))
    print('           峰值 %d B = 188 KiB 闸的 %.1f%%，余量 %d B；相对 192 KiB 硬件 UB 余量 %d B'
          % (L['bq_end'], 100.0 * L['bq_end'] / (188 * 1024),
             188 * 1024 - L['bq_end'], 192 * 1024 - L['bq_end']))
    print('           既有偏移（ubEnd=%d / wEnd=%d）**一个字节未动**。' % (L['ub_end'], L['w_end']))
    print('')
    return out


# =====================================================================================
# 编译三列
# =====================================================================================
def compose(kernel, tag, vec):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    # ---- 只在**本脚本的内存里**把输出缓冲钉成 32 B 对齐（不改 `drv.cpp` 一个字节）----
    #   为什么必须钉：`RadiusGridSink` 的攒批闸里有一条 `(a.o0 & 31u) == 0`，而 `drv.cpp`
    #   的 `big.data() + PAD` 是否 32 B 对齐**取决于堆地址** ⇒ 同一个用例在不同二进制里
    #   会走到「攒批」或「逐槽写 GM」两条写端路径之一，`set/sf/wait` 三个计数随之漂移
    #   （实测：同一条用例、同一份源码，v501 二进制 set=1344/sf=6，v505 二进制 set=3904/sf=8，
    #    而把 `bs` 打出来两边都是 0 ⇒ 是本脚本初版发现的**既有仪器缺陷**，与本包改动无关）。
    #   钉死后两条闸都只依赖形状 ⇒ 计数可比；顺带让攒批这条路真的被跑到（覆盖更全）。
    _p = [
        # ① 缓冲多留 2 个 PAD，吸收对齐位移
        ('    std::vector<int64_t> big((size_t)(2 * E + 2 * PAD), 424242);',
         '    std::vector<int64_t> big((size_t)(2 * E + 4 * PAD), 424242);'),
        # ② 基址上取整到 32 B
        ('    __gm__ int64_t *o0 = big.data() + PAD;',
         '    int64_t *obase = big.data() + PAD;\n'
         '    const int64_t ooff = (int64_t)((((uintptr_t)obase + 31u) & ~(uintptr_t)31u)\n'
         '                                - (uintptr_t)obase) / 8;\n'
         '    __gm__ int64_t *o0 = obase + ooff;'),
        # ③ 尾部哨兵跟着位移
        ('big[(size_t)(2 * E + PAD + t)] != 424242',
         'big[(size_t)(2 * E + PAD + ooff + t)] != 424242'),
        # ④ 回读跟着位移（否则读到的是没被写的洞）
        ('out[(size_t)t] = big[(size_t)(PAD + t)];',
         'out[(size_t)t] = big[(size_t)(PAD + ooff + t)];'),
    ]
    for _o, _n in _p:
        assert drv.count(_o) == 1, 'drv.cpp 补丁锚点没找到/不唯一：%r' % _o[:48]
        drv = drv.replace(_o, _n)
    core = ab.SIM.extract_core(kernel)
    parts = [
        '// 自动生成，勿手改（ops/radius/v505-c6sync/_selfcheck/check505.py）  %s' % tag,
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1' if vec else '// A 列：标量链',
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
    print('  编译 OK: %s' % os.path.basename(exe))
    return exe


# =====================================================================================
# 用例：全部 D=2 / fp32 / K=32（c6 形状）＋ 四个非 c6 对照
# =====================================================================================
# 字段：name, n, m, d, k, r, dtype, ign, same, half, bx, by, expect
#   expect = 'sync' → c6 形状且真的扫了：bar 必须显著低于 v501
#   expect = 'same' → 必须逐字节**且逐计数**都相同（非 c6 形状 / c6 但没进块循环）
CASES = [
    # ---- c6 形状：必须走新路径（v505 的 bar 必须显著低于 v501，且输出逐字节相同）----
    ('c6-n512-m600-r6-half40',   512, 600, 2, 32, 6.0,   'f32', False, False, 40, 1, 1, 'sync'),
    ('c6-n512-m600-dense-half12', 512, 600, 2, 32, 6.0,   'f32', False, False, 12, 1, 1, 'sync'),
    ('c6-n512-m513-topup',       512, 513, 2, 32, 100.0, 'f32', False, False, 4, 1, 1, 'sync'),
    ('c6-n512-m512-ign',         512, 512, 2, 32, 6.0,   'f32', True,  True,  12, 1, 1, 'sync'),
    ('c6-n512-m603-tail3',       512, 603, 2, 32, 6.0,   'f32', False, False, 12, 1, 1, 'sync'),
    ('c6-n700-m38-2blocks',      700, 38,  2, 32, 6.0,   'f32', False, False, 12, 1, 1, 'sync'),
    # c6 形状但 r=0 ⇒ canScan 假 ⇒ 一个块都不进：本包与 v501 必须完全一致（新路径是空跑）
    ('c6-n512-m20-r0',           512, 20,  2, 32, 0.0,   'f32', False, False, 40, 1, 1, 'same'),
    # ---- 非 c6 对照：必须逐字节、逐计数都走原路（fail-safe 的构造性证据）----
    ('ctrl-d2-k16-n4097-m40',    4097, 40, 2, 16, 6.0,   'f32', False, False, 400, 1, 1, 'same'),
    ('ctrl-d3-k32-n4097-m40',    4097, 40, 3, 32, 6.0,   'f32', False, False, 400, 1, 1, 'same'),
    ('ctrl-f16-d2-k32-n2049-m33', 2049, 33, 2, 32, 6.0,  'f16', False, False, 400, 1, 1, 'same'),
    ('ctrl-seg-d2-k32-n512-m600', 512, 600, 2, 32, 6.0,  'f32', False, False, 12, 2, 2, 'same'),
]


def stat(err):
    """把 drv 的 `STAT`/`ST2`/`ST3` 三行计数读成 dict（`bar` 在 ST2 上）。"""
    d = {}
    for ln in (err or '').split('\n'):
        for pre in ('STAT ', 'ST2 ', 'ST3 '):
            if ln.startswith(pre):
                for it in ln[len(pre):].split():
                    if '=' in it:
                        k, v = it.split('=')
                        d[k] = int(v)
    return d


def main():
    print('=' * 100)
    print('[v505-c6sync] 逐槽自检：新路径(v505 B) vs 原路径(v501 B) vs 标量链(v505 A)')
    print('=' * 100)
    for p, tag in ((K501, 'v501-thin'), (K505, 'v505-c6sync')):
        raw = io.open(p, 'rb').read()
        print('  %-12s %7d B  md5 %s' % (tag, len(raw), hashlib.md5(raw).hexdigest().upper()))
    print('')
    bud = print_budget()

    exA = compose(K505, 'v505_A', False)
    exB = compose(K505, 'v505_B', True)
    exA51 = compose(K501, 'v501_A', False)
    exB51 = compose(K501, 'v501_B', True)

    print('')
    print('== 用例（%d 个）：输出 = 全部 2·m·K 个 int64，逐 token 比较 ==' % len(CASES))
    print('  %-28s %-10s %-10s %-10s %-7s %-7s %s' % (
        '用例', 'v505B==A', 'v505B==v501B', 'v501B==501A', 'bar501', 'bar505', 'bar 比'))
    bad = 0
    for (name, n, m, d, k, r, dt, ign, same, half, bx, by, expect) in CASES:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed,
                            same=same, half=half, bx=bx, by=by)
        f = os.path.join(OUTD, '%s.%s.txt' % (name, '%s'))
        rA, eA = ab.run(exA, c, f % 'A')
        rB, eB = ab.run(exB, c, f % 'B')
        pA, eP = ab.run(exA51, c, f % 'A51')
        pB, eP2 = ab.run(exB51, c, f % 'B51')
        ab_ = ab.cmp_bytes(rB, rA)                    # 新路径（向量） vs 标量链
        b51 = ab.cmp_bytes(rB, pB)                    # 新路径 vs 原路径（同一列 B）
        c51 = ab.cmp_bytes(pB, pA)                    # 原路径自洽性
        s501 = stat(eP2)
        s505 = stat(eB)
        bar501 = s501.get('bar', -1)
        bar505 = s505.get('bar', -1)
        ratio = (float(bar505) / float(bar501)) if bar501 > 0 else float('nan')
        ok = (ab_ == 'OK') and (b51 == 'OK') and (c51 == 'OK')
        # 构造性：GatherMask / CompareScalar / 标量读写的**次数**必须不变
        #   （同步少了，但干的活一点没少 —— 否则 A==B 可能只是空跑）
        same_cnt = all(s505.get(x) == s501.get(x) for x in ('gmsk', 'cmp', 'set', 'dc', 'vec'))
        if expect == 'sync':
            # 新路径必须真的跑了：每查询 2 个屏障 → 每组 2 个 ⇒ bar 至少降到 0.45 倍
            ok = ok and same_cnt and (bar505 < bar501) and (ratio < 0.45)
        else:
            # fail-safe：必须连计数都一致（bar/gmsk/cmp/vec/set/dc 全相等）
            ok = ok and same_cnt and (bar505 == bar501)
        if not ok:
            bad += 1
        print('  %-28s %-10s %-10s %-10s %-7d %-7d %.3f  %s' % (
            name, ab_, b51, c51, bar501, bar505, ratio, 'OK' if ok else 'FAIL'))
        if not ok:
            print('      expect=%s same_cnt=%s' % (expect, same_cnt))
            print('      ST501=%s\n      ST505=%s' % (s501, s505))

    print('')
    print('RESULT: %s   (%d 个用例不满足 / 共 %d)' % (
        'PASS' if bad == 0 else 'FAIL', bad, len(CASES)))
    if bad == 0:
        print('  读法：c6 行的 `bar` 比 = 每查询同步组数之比（v505 把 2 个屏障/查询压成 2 个/4 查询）；')
        print('        ctrl 行的 `bar`/`gmsk`/`cmp` 逐值相同 ⇒ 非 c6 形状一个字节都没被本包碰过。')
    return 0 if bad == 0 else 1


sys.exit(main())
