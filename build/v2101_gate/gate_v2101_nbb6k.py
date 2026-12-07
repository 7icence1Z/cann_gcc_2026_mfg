# -*- coding: utf-8 -*-
# =====================================================================
# [v2101-us4-nbb6k] 专项对拍门禁 —— `NBB` 4096 → 6144（唯一变量，只在 `RadiusSmallDirect` 里）
#
# 本包要证的一件**具体**事：
#     `Tb = min(4, NBB / as)`，`as = ceil256(ceil64(n))`
#     父包 NBB=4096：as=1280 ⇒ Tb=3、as=1536 ⇒ Tb=2
#     本包 NBB=6144：as=1280 ⇒ Tb=4、as=1536 ⇒ Tb=4
#   ⇒ 当每核 `nq = 4` 时，父包要跑 2 批（3+1 / 2+2），本包压成 **1 批**
#   ⇒ 少付一整遍「6 道距离屏障 + 压实三段 + 掩码屏障」。
#
# 门禁怎么证明它（**逐项都是执行计数，不是模型外推**）：
#   ① `#ifdef V2093_QVPROBE` 的内核计数器（`RadiusSmallDirect` 批循环末尾）两列**都**打开：
#        qvb = 压实段发射轮数（= 批循环迭代次数）、qvm = 其中 rem>=2 的轮数、qvq = 覆盖查询数
#      ⇒ `qvb == hit`（每个兑现核只批 1 次）就是"压成单批"的直接读数；父包同一用例的 `qvb` 必须更大。
#   ② 独立 Python 模型（`model()`）复算每个核的批数并与插桩逐行对账（`qvb == sim`）
#      ⇒ 插桩与公式互为校验，任一侧漂了都判错（不是"两边都算同一个错"）。
#   ③ 语义：B 列（复刻入口快路 + `RadiusSmallDirect`）必须逐字节 ≡ 判题 golden（`tools/radius_ref.py`
#      window=full 朴素全扫），且 ≡ 父包的 B 列；A 列（生产臂 `RadiusRunRange`）也必须 ≡ 父包。
#
# 覆盖形状（m=75 是 c1/c7 判题形状；k=32；bn=19/20 是 µs 四格的真机块数）：
#   * 任务指定的"早晨"小 n：D=3 n∈{400,448,500}（fp32/fp16 × ign0/1）、D=2 n∈{600,700,768}
#   * **靶心** as∈{1280,1536}：n∈{1280,1536}（D2/D3/fp16/ign1）× bn∈{19,20,40}，n∈{1300,1500,1537}
#   * 对照（本包不改其批数）：n=1024（Tb=4 已满）、n=1792/2048（Tb 仍 3）
#   * 闸外 fail-closed：n>2048 / k>64 / r=0 / bx>1 / bn=1（nq=75>16）
#   * k 维：n=1536 上 k∈{8,64}
#
# ⚠️ 只证语义 + 执行计数：µs 省多少本地一个字都证明不了（无 NPU）。
# 用法：python -X utf8 -B build/v2101_gate/gate_v2101_nbb6k.py    （退出码 0 = 全过）
# =====================================================================
import hashlib
import importlib.util
import io
import os
import re
import subprocess
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
V2094G = os.path.join(ROOT, 'build', 'v2094_gate')

CHILD_DIR = os.path.join(ROOT, 'ops', 'radius', 'v2101-us4-nbb6k')
PARENT_DIR = os.path.join(ROOT, 'ops', 'radius', 'v2098-us4-break6')


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


G = _load(os.path.join(V2094G, 'gate_v2094_us4.py'), 'g2094')

G.HERE = HERE
G.PKG = {'child': os.path.join(CHILD_DIR, 'op_kernel', 'radius.cpp'),
         'parent': os.path.join(PARENT_DIR, 'op_kernel', 'radius.cpp')}
G.OUTD = os.path.join(HERE, '_out')
G.EXE = {k: os.path.join(HERE, '_drv2101_%s.exe' % k) for k in G.PKG}
G.TU = {k: os.path.join(HERE, '_tu2101_%s.cpp' % k) for k in G.PKG}
G.CASE = os.path.join(HERE, '_case2101_%d.txt' % os.getpid())
# 与 v2098 同一套本地桩：shim2dt.h 逐字 + `HardEvent` 补 MTE2_S/S_MTE2/MTE3_MTE2
G.SHIM = os.path.join(ROOT, 'build', 'v2098_us4', 'shim2098.h')
G.DRV = os.path.join(V2094G, 'drv2094.cpp')
LOG_TXT = os.path.join(HERE, '_log_gate_v2101.txt')
log = G.log


# --------------------------------------------------------------------------
# TU 组装：逐字照抄 base `compose()`，**唯一差别** = `V2093_QVPROBE` 两列都定义
#   （父包的批数也要读得到 ⇒ 否则"本包批数更少"就没有对照读数）
# --------------------------------------------------------------------------
def compose(which):
    with io.open(G.SHIM, 'r', encoding='utf-8') as f:
        shim = f.read()
    with io.open(G.SORTSTUB, 'r', encoding='utf-8') as f:
        sortstub = f.read()
    with io.open(G.DRV, 'r', encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = G.SIM.extract_core(G.PKG[which])
    parts = [
        '// 自动生成，勿手改（build/v2101_gate/gate_v2101_nbb6k.py）',
        G.SIM.PRELUDE, G.SIM.HELPER, G.SIM.HALF_REF,
        shim, sortstub,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
        '#define V2093_QVPROBE 1',          # [v2101] 两列都开，父包批数也要读数
        '#define V2094_CSRHIT 1',
        'long long g_v2094_csr_hit = 0;',
        core, drv,
    ]
    with io.open(G.TU[which], 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    with io.open(G.TU[which], 'r', encoding='utf-8') as f:
        tu = f.read()
    anchor = ('        SetFlag<HardEvent::MTE3_V>(0);        // 下一批 `Duplicate(row32)`/`Cast(row64)` 前必须等 MTE3 读完\n'
              '        WaitFlag<HardEvent::MTE3_V>(0);\n'
              '    }\n'
              '    PipeBarrier<PIPE_ALL>();\n'
              '    return true;\n'
              '}\n')
    assert tu.count(anchor) == 1, 'RadiusGlobalCSR 的 `return true` 锚点命中 %d 次' % tu.count(anchor)
    tu = tu.replace(anchor, anchor.replace(
        '    return true;\n}\n',
        '    { extern long long g_v2094_csr_hit; ++g_v2094_csr_hit; }\n'
        '    return true;\n}\n'))
    with io.open(G.TU[which], 'w', encoding='utf-8', newline='\n') as f:
        f.write(tu)
    p = subprocess.run([G.GXX, '-O2', '-std=c++17', '-w', '-o', G.EXE[which], G.TU[which]],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % G.EXE[which])


# --------------------------------------------------------------------------
# 独立模型：与内核 `Tb = min(4, NBB/as)` + `rem = min(Tb, nq - q0)` 同式
# --------------------------------------------------------------------------
def model(n, nbb):
    al = (n + 63) & ~63
    a_s = (al + 255) & ~255
    return al, a_s, min(4, nbb // a_s)


def sim_batches(n, m, bn, nbb):
    """返回 (as, Tb, 批数, rem>=2 的批数, 覆盖查询数) —— 只对 `k % 8 == 0` 的入口（无外扩）。"""
    _al, a_s, Tb = model(n, nbb)
    qvb = qvm = qvq = 0
    for b in range(bn):
        q0 = m * b // bn
        q1 = m * (b + 1) // bn
        nq = q1 - q0
        if nq <= 0:
            continue
        nb = (nq + Tb - 1) // Tb
        qvb += nb
        qvq += nq
        for t in range(nb):
            if min(Tb, nq - t * Tb) >= 2:
                qvm += 1
    return a_s, Tb, qvb, qvm, qvq


# --------------------------------------------------------------------------
# 用例表： (name, case, bn 列表, expect, single)
#   expect = 'engage'  ⇒ 直扫臂兑现（hit == eff、fb == 0、B ≡ G）
#   single = True      ⇒ 该形状上本包必须"每兑现核只批 1 次"，且 bn<=20 时父包批数更大
# --------------------------------------------------------------------------
def build_cases():
    C = []

    def add(nm, n, m, d, k, r, bns, expect, single=False, ign=False, dtype='f32', bx=1, by=1, px=None):
        seed = (zlib.crc32(nm.encode('utf-8')) & 0xFFFF) + 7
        C.append((nm, G.mk(n, m, d, k, r, bx, by, ign=ign, dtype=dtype, seed=seed, px=px),
                  tuple(bns), expect, single))

    # ---- ① 任务指定的"早晨"形状（这批 as <= 1024，Tb 早已封顶 4；本包与父包应逐字相同）----
    for n in (400, 448, 500):
        for dt in ('f32', 'f16'):
            for ign in (False, True):
                add('a-d3-n%-4d-%s-ign%d' % (n, dt, 1 if ign else 0),
                    n, 75, 3, 32, 6.0, (19, 20), 'engage', False, ign=ign, dtype=dt)
    for n in (600, 700, 768):
        add('a-d2-n%-4d' % n, n, 75, 2, 32, 6.0, (19, 20), 'engage', False)

    # ---- ② 靶心：as ∈ {1280, 1536}（本包把 Tb 由 3/2 抬到 4 的唯一区间）----
    for n in (1280, 1536):
        add('b-d3-n%-4d' % n, n, 75, 3, 32, 6.0, (19, 20, 40), 'engage', True)
        add('b-d2-n%-4d' % n, n, 75, 2, 32, 6.0, (19,), 'engage', True)
        add('b-f16-n%-4d' % n, n, 75, 3, 32, 6.0, (19,), 'engage', True, dtype='f16')
        add('b-ign-n%-4d' % n, n, 75, 3, 32, 6.0, (19,), 'engage', True, ign=True)
    #   as=1536 但 n 不是 256 的倍数（掩码尾部 `tl` 不足 6144 bit）
    for n in (1300, 1500):
        add('b-tail-n%d' % n, n, 75, 3, 32, 6.0, (19,), 'engage', True)
    #   as 从 1536 跳到 1792 的那一格（Tb 回落到 3，不算 single）
    add('b-jump-n1537', 1537, 75, 3, 32, 6.0, (19,), 'engage', False)
    #   k 维：批数与 k 无关，但 `tot8 = nq*kk8` / 尾部处理随 k 变
    for k in (8, 64):
        add('b-k%-2d-n1536' % k, 1536, 75, 3, k, 6.0, (19,), 'engage', True)
    #   nq = 7~8（bn=10）：as=1536 父 4 批→子 2 批；as=2048 父 4 批→子 3 批
    #   （Tb 3 vs 2 的那一档也必须有语义读数；`tl = 3*2048 = 6144 bit` 正好压满新掩码）
    for n in (1536, 2048):
        add('b-nq8-n%-4d' % n, n, 75, 3, 32, 6.0, (10,), 'engage', False)

    # ---- ③ 对照：本包不该改变这些形状的批数 ----
    add('c-n1024-tb4', 1024, 75, 2, 32, 6.0, (19,), 'engage', False)   # as=1024 ⇒ 父子都 Tb=4
    add('c-n1792-tb3', 1792, 75, 2, 32, 6.0, (19,), 'engage', False)   # as=1792 ⇒ 父子都 3/2
    add('c-n2048-tb3', 2048, 75, 2, 32, 6.0, (19,), 'engage', False)   # tl 恰 6144 bit = 新掩码上限

    # ---- ④ 闸外 fail-closed（B 列必须回落到 A 列）----
    add('d-n4096', 4096, 75, 2, 32, 6.0, (19,), 'decline', False)
    add('d-k128', 1536, 75, 2, 128, 6.0, (19,), 'decline', False)
    add('d-r0', 1536, 75, 3, 32, 0.0, (19,), 'decline', False)
    add('d-bn1', 1536, 75, 3, 32, 6.0, (1,), 'decline', False)          # nq=75 > 16
    add('d-bx2', 1536, 75, 2, 32, 6.0, (19,), 'decline', False, bx=2, px=[0, 768, 1536])
    return C


def main():
    def done(rc):
        with io.open(LOG_TXT, 'w', encoding='utf-8', newline='\n') as f:
            f.write('\n'.join(G.LOG) + '\n')
        return rc

    os.makedirs(G.OUTD, exist_ok=True)
    log('=' * 132)
    log('[v2101-us4-nbb6k] 唯一变量：`NBB` 4096 → 6144（`RadiusSmallDirect` 内），目标 = 让 `as∈{1280,1536}` 的 `Tb` 升到 4')
    log('  A = RadiusRunRange（生产臂）   B = 复刻入口快路 + RadiusSmallDirect（decline ⇒ 回落 A）')
    log('  G = radius_ref window=full（朴素全扫 [0,N)、升序、全局 j = 判题 golden）')
    log('  插桩 qvb/qvm/qvq = 内核批循环的执行计数（两列都开 `-DV2093_QVPROBE`）⇒ 单批是可读出来的，不是推的')
    log('=' * 132)
    compose('child')
    compose('parent')
    log('  编译 OK: %s | %s' % (os.path.basename(G.EXE['child']), os.path.basename(G.EXE['parent'])))
    log('')
    hdr = '%-18s %-3s %-5s %-3s %-3s %-4s %-4s %-4s %-3s %-4s %-7s %-7s %-7s %s'
    log(hdr % ('case', 'bn', 'as', 'TbC', 'TbP', 'qvbC', 'qvbP', 'hit', 'fb', 'skip',
               'A==Ap', 'B==Bp', 'B==G', 'verdict'))
    log('-' * 132)
    bad = 0
    rows = 0
    n_single = 0
    for (name, c, bns, expect, single) in build_cases():
        m_ = len(c.y)
        n_ = len(c.x)                     # `radius_ref.CASE` 只有 x/y，没有 n 字段
        gold = G.gold_text(c)
        for bn in bns:
            eff = sum(1 for b in range(bn) if m_ * b // bn < m_ * (b + 1) // bn)
            rawA, stA = G.run('child', 0, (name, c), bn)
            rawB, stB = G.run('child', 1, (name, c), bn)
            rawAp, stAp = G.run('parent', 0, (name, c), bn)
            rawBp, stBp = G.run('parent', 1, (name, c), bn)
            _al, a_s, TbC = model(n_, 6144)
            _al2, _as2, TbP = model(n_, 4096)
            rows += 1
            why = []
            rBG = G.cmp_tok(rawB, gold)          # 驱动落盘与 golden 格式不同，按 token 比（同 base 门禁）
            if rawA != rawAp:
                why.append('A≠Ap')
            if rawB != rawBp:
                why.append('B≠Bp')
            if stB.get('hit', 0) + stB.get('fb', 0) + stB.get('skip', 0) != bn:
                why.append('核账 hit+fb+skip=%d≠bn=%d'
                           % (stB.get('hit', 0) + stB.get('fb', 0) + stB.get('skip', 0), bn))
            if expect == 'engage':
                if rBG != 'OK':
                    why.append('B≠G(%s)' % rBG)
                if stB.get('fb', -1) != 0:
                    why.append('fb=%d' % stB.get('fb', -1))
                if stB.get('hit', -1) != eff:
                    why.append('hit=%d≠%d' % (stB.get('hit', -1), eff))
                if stB.get('skip', -1) != 0:
                    why.append('skip=%d' % stB.get('skip', -1))
                if stB.get('qvb', 0) <= 0:
                    why.append('qvb=0（批循环没跑 ⇒ 零证据）')
                if stB.get('qvm', 0) <= 0:
                    why.append('qvm=0（rem>=2 的真批一次没跑）')
                if stB.get('qvq', -1) != m_:
                    why.append('qvq=%d≠m=%d' % (stB.get('qvq', -1), m_))
                # 模型 vs 插桩（两列各对一遍）
                s_as, s_Tb, s_qvb, s_qvm, s_qvq = sim_batches(n_, m_, bn, 6144)
                if (s_as, s_Tb, s_qvb, s_qvm, s_qvq) != (a_s, TbC, stB.get('qvb'), stB.get('qvm'), stB.get('qvq')):
                    why.append('child 模型/插桩不一致 模型=(%d,%d,%d,%d,%d) 插桩=(%d,%d,%d,%d,%d)'
                               % (s_as, s_Tb, s_qvb, s_qvm, s_qvq, a_s, TbC,
                                  stB.get('qvb', -1), stB.get('qvm', -1), stB.get('qvq', -1)))
                s_as, s_Tb, s_qvb, s_qvm, s_qvq = sim_batches(n_, m_, bn, 4096)
                if (s_as, s_Tb, s_qvb, s_qvm, s_qvq) != (_as2, TbP, stBp.get('qvb'), stBp.get('qvm'), stBp.get('qvq')):
                    why.append('parent 模型/插桩不一致 模型=(%d,%d,%d,%d,%d) 插桩=(%d,%d,%d,%d,%d)'
                               % (s_as, s_Tb, s_qvb, s_qvm, s_qvq, _as2, TbP,
                                  stBp.get('qvb', -1), stBp.get('qvm', -1), stBp.get('qvq', -1)))
                if single:
                    n_single += 1
                    if stB.get('qvb') != stB.get('hit'):
                        why.append('未压成单批：qvb=%d ≠ hit=%d' % (stB.get('qvb', -1), stB.get('hit', -1)))
                    if bn <= 20 and stBp.get('qvb', 0) <= stB.get('qvb', 0):
                        why.append('父包批数未更大：qvbP=%d ≤ qvbC=%d' % (stBp.get('qvb', -1), stB.get('qvb', -1)))
            else:
                if stB.get('hit', -1) != 0:
                    why.append('hit=%d≠0' % stB.get('hit', -1))
                if stB.get('fb', -1) != eff:
                    why.append('fb=%d≠%d' % (stB.get('fb', -1), eff))
                if rawB != rawA:
                    why.append('decline 未回落 A')
                if stB.get('qvb', -1) != 0 or stBp.get('qvb', -1) != 0:
                    why.append('闸外仍跑批 qvbC=%d qvbP=%d' % (stB.get('qvb', -1), stBp.get('qvb', -1)))
            if why:
                bad += 1
            log(hdr % (name, str(bn), str(a_s), str(TbC), str(TbP),
                       str(stB.get('qvb', -1)), str(stBp.get('qvb', -1)),
                       str(stB.get('hit', -1)), str(stB.get('fb', -1)), str(stB.get('skip', -1)),
                       'OK' if rawA == rawAp else 'DIFF', 'OK' if rawB == rawBp else 'DIFF',
                       rBG,
                       'PASS' if not why else 'FAIL: ' + '; '.join(why)[:70]))
    log('-' * 132)
    log('  %d 行（形状×块数）；其中 single 断言 %d 行' % (rows, n_single))
    bad += src_audit()
    bad += asm_section()
    if bad == 0:
        log('RESULT: PASS   （A≡父A、B≡父B、B≡G、engage 全兑现、decline 全 fail-closed、'
            '插桩证明 as∈{1280,1536} 压成单批且与独立模型逐行对账；`NBB` 是唯一变量）')
        return done(0)
    log('RESULT: FAIL   (%d 项)' % bad)
    return done(1)


# --------------------------------------------------------------------------
# 源码审计：`NBB` 是**唯一**变量，且只活在 `RadiusSmallDirect` 里
# --------------------------------------------------------------------------
def src_audit():
    log('')
    log('【源码审计】`NBB 4096 → 6144` 必须是唯一变量，且只在 `RadiusSmallDirect` 内')
    bad = 0
    ck = G.PKG['child']
    pk = G.PKG['parent']
    with io.open(ck, 'r', encoding='utf-8', newline='') as f:
        child = f.read()
    with io.open(pk, 'r', encoding='utf-8', newline='') as f:
        parent = f.read()

    # ① 4 个文件：3 个非 kernel 文件必须与父包逐字节相同
    tot = 0
    nsame = 0
    for rel in ('op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h', 'op_host/radius.cpp',
                'op_kernel/radius.cpp'):
        cf = os.path.join(CHILD_DIR, rel)
        pf = os.path.join(PARENT_DIR, rel)
        with io.open(cf, 'rb') as f:
            cb = f.read()
        tot += len(cb)
        if rel != 'op_kernel/radius.cpp':
            with io.open(pf, 'rb') as f:
                pb = f.read()
            ok = (cb == pb)
            nsame += 1 if ok else 0
            log('  %-28s %7d B  md5=%s  %s' % (rel, len(cb), hashlib.md5(cb).hexdigest().upper()[:16],
                                               '≡ 父包' if ok else '❌ 与父包不同'))
            if not ok:
                bad += 1
    log('  %-28s %7d B  md5=%s  （唯一改动文件）' % ('op_kernel/radius.cpp', len(child.encode('utf-8')),
                                                hashlib.md5(child.encode('utf-8')).hexdigest().upper()[:16]))
    log('  4 文件合计 %d B（上限 399360）%s' % (tot, '✓' if tot < 399360 else '❌'))
    if tot >= 399360:
        bad += 1
    if nsame != 3:
        bad += 1

    # ② CRLF / 裸 CR
    crlf = child.count('\r\n')
    cr = child.count('\r')
    log('  CRLF=%d  裸 CR=%d %s' % (crlf, cr, '✓' if crlf == 0 and cr == 0 else '❌'))
    if crlf or cr:
        bad += 1

    # ③ diff 行必须全在 `RadiusSmallDirect` 之内
    import difflib
    cl = child.split('\n')
    pl = parent.split('\n')
    ks = child.index('bool RadiusSmallDirect(const RadiusCoreArgs &a,')
    ks = child[:ks].count('\n')
    rest = child[child.index('bool RadiusSmallDirect(const RadiusCoreArgs &a,'):].split('\n')
    ke = ks + [i for i, l in enumerate(rest) if l.startswith('template <')][0]
    out = 0
    changed = 0
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, pl, cl, autojunk=False).get_opcodes():
        if tag == 'equal':
            continue
        for j in range(j1, j2):
            changed += 1
            if not (ks <= j <= ke):
                log('  ❌ 改动越界：child L%d  %s' % (j + 1, cl[j][:90]))
                out += 1
    log('  diff：%d 行改动，全部落在 `RadiusSmallDirect`（L%d–L%d）%s'
        % (changed, ks + 1, ke + 1, '✓' if out == 0 else '❌ %d 行越界' % out))
    bad += out

    # ④ `NBB = 6144u` 恰一处；`4096u` 不再作为 NBB 的分析值
    log('  `constexpr uint32_t NBB = 6144u;` 出现 %d 次 %s'
        % (child.count('constexpr uint32_t NBB = 6144u;'),
           '✓' if child.count('constexpr uint32_t NBB = 6144u;') == 1 else '❌'))
    if child.count('constexpr uint32_t NBB = 6144u;') != 1:
        bad += 1
    if 'constexpr uint32_t NBB = 4096u;' in child:
        log('  ❌ 仍残留 `NBB = 4096u`')
        bad += 1

    # ⑤ 改动行里不许出现 `(float)(<无符号表达式>)`（AGENTS §4-7，判题机编译错误）
    bad_cast = 0
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, pl, cl, autojunk=False).get_opcodes():
        if tag == 'equal':
            continue
        for j in range(j1, j2):
            s = cl[j]
            if '//' in s:
                s = s.split('//')[0]
            if re.search(r'\(float\)\s*\(\s*[A-Za-z_][A-Za-z0-9_]*', s):
                log('  ❌ 改动行含 `(float)(标识符…)`（须 (int32_t) 中转）：L%d %s' % (j + 1, s.strip()[:80]))
                bad_cast += 1
    log('  改动行无 `(float)(<unsigned>)` 强转：%s' % ('✓' if bad_cast == 0 else '❌ %d 处' % bad_cast))
    bad += bad_cast

    # ⑥ workspace 仍 = 0（host 文件字节相同已被 ① 证明，这里再读一遍真源）
    hs = io.open(os.path.join(CHILD_DIR, 'op_host', 'radius.cpp'), encoding='utf-8', newline='').read()
    ok0 = ('GetWorkspaceSizes(1)[0] = 0;' in hs) or ('workspace[0] = 0' in hs) or ('currentWorkspace[0] = 0' in hs)
    ws = [l.strip() for l in hs.split('\n') if 'Workspace' in l or 'workspace' in l]
    log('  workspace：`%s` %s' % (' | '.join(ws)[:80], '✓' if ok0 else '❌'))
    if not ok0:
        bad += 1

    # ⑦ `RadiusSmallDirect<...>` 的调用点必须全在 `if constexpr (SMALL_US)` 作用域内
    ncall, guarded = G._brace_guard_reach(child, 'RadiusSmallDirect<', 'if constexpr (SMALL_US)')
    log('  `RadiusSmallDirect<...>` 调用点 %d 处，全部在 `if constexpr (SMALL_US)` 内：%s'
        % (ncall, '✓（⇒ `SMALL_US==0` 的 TU 里不实例化）' if guarded else '❌'))
    if not guarded:
        bad += 1
    return bad


def asm_section():
    log('')
    log('【机器码同一性】`SMALL_US==0` 的实例（c3/c4/c5/c6 用的）：g++ -O2 -S 与父包逐行比对')
    p = subprocess.run([sys.executable, '-X', 'utf8', '-B', os.path.join(HERE, 'asm_v2101.py')],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    for ln in (p.stdout or '').split('\n'):
        if ln.strip():
            log('  ' + ln)
    if p.returncode != 0:
        for ln in (p.stderr or '').strip().split('\n')[-8:]:
            if ln.strip():
                log('  ! ' + ln)
        log('  ⇒ 机器码同一性 ❌')
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
