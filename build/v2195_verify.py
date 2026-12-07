# -*- coding: utf-8 -*-
# =============================================================================
# v2195-c4-batchtail 的本机门禁（**只证语义与结构账，不证时间**；本机无 NPU/CANN）
#
#   血统：v2192-ms-tail3del（T69 8/8 Pass，均分 38.92）
#   唯一变量 = Stage 5 主批循环里「!spOK 臂的逐查询串行尾」批化（1 处插入 + 3 处替换）：
#     ① 槽按查询切片：`u.hits[tq*96, tq*96+96)`（96 lane = 384 B = 12×32 B ⇒ 基址恒 32 B 对齐）
#     ② 批首一次 `Duplicate(u.hits, -1.0f, nb*96)` + 一次 `PipeBarrier<PIPE_V>`（原来逐查询）
#     ③ 整批 nb 次 `GatherMask` 连发 + **一次** `PipeBarrier<PIPE_ALL>`（原来逐查询一次 V→S）
#     ④ 消费段（96-lane 小排序 / 标量插序 / pCN 落盘）与父包逐字同构，只换源槽 `hsl`
#     硬门：`!kW && nb>=2 && nb*96 <= pcap && 2*nb*kk8 <= pcap`；不满足 ⇒ 原路径逐字保留
#
#   本脚本做三件事：
#     A. 静态：4 文件体积/CRLF/md5；3 个非 kernel 文件与 v2192 逐字节相同；
#              kernel 与 v2192 的 hunk 全部落在 `!spOK` 臂（L4901–L5010）内；
#              noinline 守恒 / 屏障增量恰为 +1 +1 / 禁用 API 不新增 / workspace=0 /
#              新增槽位 32 B 对齐穷举（nb=2..16 × pcap∈{2048,4096}）零违约。
#     B. bn=40 全量 A/B（判题 ms 四格拓扑）：c3/c4/c5/c6 + 边界档，两包输出逐字节相同；
#              每包 `ok=40`、`Σqn == m`（AGENTS §9 ⑳）。
#     C. 机制插桩：新包在 `!spOK` 臂入口插计数（槽 21 = 新路径批数、22 = 新路径查询数），
#              证明「新路径真的执行过」；并给出 c4/c5 的实测 0 触发（父包前提与实测的分歧）。
#
#   用法：
#     python -X utf8 -B build/v2195_verify.py                # static + ab
#     python -X utf8 -B build/v2195_verify.py --static
#     python -X utf8 -B build/v2195_verify.py --ab c3        # 只跑名字含子串的用例
# =============================================================================
import hashlib
import importlib.util
import io
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = 'v2195-c4-batchtail'
BASE = 'v2192-ms-tail3del'
CAP = 390000
OUTD = os.path.join(HERE, 'v2195_verify_out')
FILES = ['op_host/radius.cpp', 'op_kernel/radius.cpp',
         'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']
KERN = 'op_kernel/radius.cpp'


def _load(name, path):
    sp = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    return m


VM = _load('v2192_verify', os.path.join(HERE, 'v2192_verify.py'))
A = VM.A
v88 = VM.v88          # v2188_verify（DRV 驱动 / 用例表 / 解析器）
ab = VM.ab
subprocess = VM.subprocess


def ppath(pkg, rel):
    return os.path.join(HERE, '..', 'ops', 'radius', pkg, rel)


def rd(p):
    return io.open(p, 'rb').read()


def md5b(b):
    return hashlib.md5(b).hexdigest()


def lines_of(p):
    return io.open(p, encoding='utf-8', newline='').read().split('\n')


def hunks(a, b):
    import difflib
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    return [(t, i1, i2, j1, j2) for t, i1, i2, j1, j2 in sm.get_opcodes() if t != 'equal']


FORBIDDEN = [
    (r'And<uint8_t>', 'And<uint8_t>'),
    (r'And<int32_t>', 'And<int32_t>'),
    (r'Or<uint16_t>', 'Or<uint16_t>'),
    (r'Muls<int32_t>', 'Muls<int32_t>'),
    (r'Duplicate<int64_t>', 'Duplicate<int64_t>'),
    (r'\bSelect\(', 'Select('),
    (r'\(float\)\(\(?unsigned', '(float)(unsigned...)'),
    (r'RoundMode::CAST_FLOOR', 'CAST_FLOOR'),
]

# 新增/改动的 hunk 必须全落在这一带（`!spOK` 臂）
ARM_LO, ARM_HI = 4895, 5035


def align_proof():
    """新增槽位的 32 B 对齐穷举（纯算术，不跑机）。"""
    bad = []
    n = 0
    for pcap in (2048, 4096):
        for a_s in range(64, pcap + 1, 64):          # as = al64 ⇒ 64 的倍数
            for nb in range(2, 17):
                if nb * a_s > pcap or 2 * nb * 64 > pcap:
                    continue
                n += 1
                # gather 写 nh ≤ al ≤ as 个 lane；qsArm 窗 pad8 = ceil8(nhx) ≤ ceil8(as) = as
                for nhx in (0, 1, 63, 64, a_s - 1, a_s):
                    if nhx > a_s:
                        continue
                    pad8 = (nhx + 7) & ~7
                    if pad8 > a_s:
                        bad.append('pad8 %d > as %d（哨兵窗越槽）' % (pad8, a_s))
                for tq in range(nb):
                    off = tq * a_s * 4
                    if off % 32 != 0:
                        bad.append('slot off %d %% 32 (pcap=%d as=%d nb=%d tq=%d)'
                                   % (off, pcap, a_s, nb, tq))
                if (nb * a_s * 4) % 32 != 0:
                    bad.append('prefill len %d %% 32' % (nb * a_s * 4))
                if (a_s * 4) % 32 != 0:
                    bad.append('slot width %d %% 32' % (a_s * 4))
    return n, bad


def sec_static():
    print('=' * 118)
    print('① 静态：体积 / CRLF / md5 / hunk 位置 / 守恒 / 禁用 API / 32 B 对齐')
    print('=' * 118)
    bad = 0
    print('\n  4 文件（本包）：')
    for rel in FILES:
        b = rd(ppath(PKG, rel))
        ncrlf = b.count(b'\r\n')
        ok = (len(b) < CAP) and (ncrlf == 0)
        if not ok:
            bad += 1
        print('    %-34s %7d B  md5=%s  CRLF=%d  %s'
              % (rel, len(b), md5b(b), ncrlf, 'OK' if ok else '!!!'))
    print('\n  与父包逐字节对照：')
    for rel in FILES:
        if rel == KERN:
            continue
        hb, hc = md5b(rd(ppath(BASE, rel))), md5b(rd(ppath(PKG, rel)))
        if hb != hc:
            bad += 1
        print('    %-34s %s  %s' % (rel, hb, 'IDENTICAL' if hb == hc else 'DIFF <<<'))

    L_b = lines_of(ppath(BASE, KERN))
    L_n = lines_of(ppath(PKG, KERN))
    txt_b = '\n'.join(L_b)
    txt = '\n'.join(L_n)
    hs = hunks(L_b, L_n)
    print('\n  kernel hunk 审计（父包 L%d → 本包 L%d，共 %d 个 hunk）：'
          % (len(L_b), len(L_n), len(hs)))
    for tag, i1, i2, j1, j2 in hs:
        inside = (ARM_LO <= i1 + 1 <= ARM_HI) and (ARM_LO <= j1 + 1 <= ARM_HI)
        if not inside:
            bad += 1
        print('    %-8s 父 L%-5d(%-2d 行) → 本 L%-5d(%-2d 行)  %s'
              % (tag, i1 + 1, i2 - i1, j1 + 1, j2 - j1, 'in !spOK arm' if inside else '!!! 越界'))
    if len(hs) != 7:
        bad += 1
        print('    !!! hunk 数 = %d（预期 7：3 插入 + 4 替换）' % len(hs))

    # --- 机制锚点 ---
    print('\n  机制锚点（本包）：')
    for s in ('const bool qTailB = (!kW) && (nb >= 2)',
              '&& ((nb * as) <= (int32_t)RadiusCsrUB<DD>::pcap)',
              'uint64_t nhb[16];',
              'Duplicate(u.hits.template ReinterpretCast<float>(), -1.0f, (uint32_t)w);',
              'GatherMask(u.hits[(uint32_t)(tq * as)],',
              'LocalTensor<int32_t> hsl = u.hits[(uint32_t)(qTailB ? (tq * as) : 0)];',
              'Muls(qkf, hsl.template ReinterpretCast<float>(), -1.0f, (uint32_t)pad8);',
              'Cast(qpl, hsl.template ReinterpretCast<float>(), RoundMode::CAST_NONE, (uint32_t)pad8);',
              'RadiusBitsToFloat((uint32_t)hsl.GetValue((uint32_t)t))'):
        hit = (s in txt)
        if not hit:
            bad += 1
        print('    %s  %s' % ('✓' if hit else '!!!', s[:88]))
    # 父包形态必须消失的 3 处（消费段读 u.hits 的旧写法）
    for s in ('Muls(qkf, u.hits.template ReinterpretCast<float>()',
              'Cast(qpl, u.hits.template ReinterpretCast<float>()',
              'RadiusBitsToFloat((uint32_t)u.hits.GetValue((uint32_t)t))'):
        if s in txt:
            bad += 1
            print('    !!! 旧形态残留：%s' % s)

    # --- 守恒 / 增量计数 ---
    print('\n  守恒计数（本包 / 父包；只数代码行，注释里的提及不算）：')
    def code_only(t):
        return '\n'.join(ln for ln in t.split('\n') if not ln.strip().startswith('//'))
    cb_only, cn_only = code_only(txt_b), code_only(txt)
    for nm, pat, delta, why in (
            ('noinline', r'__attribute__\(\(noinline\)\)', 0, '不减不增'),
            ('PipeBarrier<PIPE_V>', r'PipeBarrier<PIPE_V>', +2, '批首哨兵后 1 + 连发间 1（与 spOK 臂同构）'),
            ('PipeBarrier<PIPE_ALL>', r'PipeBarrier<PIPE_ALL>', +1, '整批一次 V→S（原逐查询）'),
            ('GatherMask(', r'GatherMask\(', +1, '批化连发 1 处（原逐查询也在）')):
        cn = len(re.findall(pat, cn_only))
        cb = len(re.findall(pat, cb_only))
        ok = (cn == cb + delta)
        if not ok:
            bad += 1
        print('    %-22s %4d / %4d  期望 Δ%+d（%s）  %s'
              % (nm, cn, cb, delta, why, 'OK' if ok else '!!!'))

    print('\n  禁用构造计数（本包 / 父包）：')
    for pat, nm in FORBIDDEN:
        cn = len(re.findall(pat, txt))
        cb = len(re.findall(pat, txt_b))
        if cn > cb:
            bad += 1
        print('    %-26s %4d / %4d  %s' % (nm, cn, cb, 'OK' if cn <= cb else 'NEW! <<<'))

    host = io.open(ppath(PKG, 'op_host/radius.cpp'), encoding='utf-8', newline='').read()
    ws = re.findall(r'currentWorkspace\[0\]\s*=\s*0', host)
    print('\n  workspace=0 字面量：%d 处' % len(ws))
    if not ws:
        bad += 1

    n_slot, abad = align_proof()
    print('\n  新增槽位 32 B 对齐穷举：as=al64∈{64..pcap} × nb=2..16 × pcap∈{2048,4096} 共 %d 组合法组；违约 %d'
          % (n_slot, len(abad)))
    if abad:
        bad += 1
        for s in abad[:8]:
            print('    !!! %s' % s)
    print('    槽基址 `tq*as*4` B：as 是 64 的倍数 ⇒ 恒 256 B 对齐（红线 32 B）；')
    print('    哨兵铺底 `w = nb*as` lane ÷ 8 ⇒ 恒整 32 B 写粒度；`gather 写 nh ≤ al ≤ as` ⇒ 不越槽；')
    print('    qsArm 窗 `pad8 = ceil8(nhx) ≤ ceil8(as) = as` ⇒ 哨兵窗永不跨槽（父包该窗 128 lane 在 u.spB，未动）')

    print('\nRESULT: %s   (静态：%d 项失败)' % ('PASS' if bad == 0 else 'FAIL', bad))
    return bad == 0


# ===================================================================== B/C. 动态
# 复用 v2192_verify 的 24 槽 MECH 通道；只借它的空槽 21/22 放本包的两个计数
def my_hooks(kernel):
    kernel = A._sub1(kernel,
                     '                    uint64_t nhb[16];\n'
                     '                    if (qTailB) {',
                     '                    MechHook(21, qTailB ? 1 : 0);\n'
                     '                    MechHook(22, qTailB ? (long long)nb : 0);\n'
                     '                    uint64_t nhb[16];\n'
                     '                    if (qTailB) {', 'mech_qtb')
    return kernel


def compose_new():
    kern = io.open(ppath(PKG, KERN), encoding='utf-8', newline='').read()
    kern = my_hooks(kern)
    # compose() 的入参是**路径**（tools/radius_hostsim.py:extract_core 自己 open）⇒ 打桩后先落盘
    kp = os.path.join(OUTD, '_kern_v2195_mech.cpp')
    with io.open(kp, 'w', encoding='utf-8', newline='\n') as f:
        f.write(kern)
    return VM.compose(kp, 'v2195new', True)


def compose_base():
    return VM.compose(ppath(BASE, KERN), 'v2195base', False)


CASES = list(v88.CASES) + [
    # c4 形状族（fp32 / D=2 / k 32|64 / 稀疏-稠密-空命中 / r=0）
    ('c4j-k64-r006', 20480, 25600, 2, 64, 0.06, 1, 0, 0),
    ('c4j-k64-r02', 20480, 25600, 2, 64, 0.20, 1, 0, 0),
    ('c4j-k32-r006', 20480, 25600, 2, 32, 0.06, 1, 0, 0),
    ('c4j-k64-r0', 20480, 4096, 2, 64, 0.0, 1, 0, 0),
    ('c4j-k64-n8k', 8192, 5120, 2, 64, 0.126, 1, 0, 0),
    # c5 形状族（fp16 D=3）
    ('c5j-f16-k64-r006', 61440, 5120, 3, 64, 0.06, 0, 0, 1),
    ('c5j-f16-k64-r02', 61440, 5120, 3, 64, 0.20, 0, 0, 1),
    # c3 形状族（fp16 D=2）
    ('c3j-f16-r006', 16384, 1252, 2, 64, 0.06, 0, 0, 1),
    ('c3j-f16-r02', 16384, 1252, 2, 64, 0.20, 0, 0, 1),
]


def sec_ab(argv):
    print('')
    print('=' * 118)
    print('② bn=40 全量 A/B（判题 ms 四格拓扑）+ ③ 机制插桩')
    print('   仪器：40 线程真 SyncAll；逐查询分区 q0=m·bid/40；每包落盘 2·M·K 个 int64 逐字节比对')
    print('=' * 118)
    want = [a for a in argv if not a.startswith('--')]
    cases = [c for c in CASES if not want or any(w in c[0] for w in want)]
    ex_new = compose_new()
    ex_base = compose_base()
    print('  编译完成：2 个 TU（%s）' % os.path.basename(OUTD))
    bad = 0
    rows = []
    for c in cases:
        name = c[0]
        dn = os.path.join(OUTD, 'ab.%s.%s.bin' % (PKG, name))
        db = os.path.join(OUTD, 'ab.%s.%s.bin' % (BASE, name))
        ra, ea = VM.run(ex_new, c, dn)
        rb, eb = VM.run(ex_base, c, db)
        if ra is None or rb is None:
            bad += 1
            print('  %-18s RUN FAIL new=%s base=%s' % (name, (ea or '')[:50], (eb or '')[:50]))
            continue
        ba, bb = rd(dn), rd(db)
        ident = (ba == bb)
        exp = 2 * int(c[2]) * int(c[4]) * 8
        okc = ((ra['ok'] == 40 and rb['ok'] == 40) or (ra['ok'] == rb['ok'] == 0))
        nq_ok = (ra['nqsum'] == c[2] and rb['nqsum'] == c[2])
        if not ident:
            bad += 1
        if not (okc and nq_ok and len(ba) == exp):
            bad += 1
        rows.append((name, c, ra, rb, ident))
        print('  %-18s n=%-6d m=%-5d D=%d k=%-3d r=%.3f %s | %s bytes=%-9d md5=%s | ok=%d/%d Σqn=%d'
              % (name, c[1], c[2], c[3], c[4], c[5], 'f16' if c[8] else 'f32',
                 'IDENTICAL' if ident else 'DIFF <<<', len(ba), md5b(ba)[:12],
                 ra['ok'], rb['ok'], ra['nqsum']))
        if not (okc and nq_ok):
            print('      !!! ok/Σqn 不合：ok new=%d base=%d；Σqn new=%d base=%d'
                  % (ra['ok'], rb['ok'], ra['nqsum'], rb['nqsum']))

    print('')
    print('  ③ 机制：新路径 = `!spOK` 臂的批化尾（槽 21 = 批数、22 = 查询数）。'
          'c4/c5 实测 0 ⇒ 父包对该二格的定位与实测不符（见 NOTES §5）。')
    hdr = '  %-18s | %8s %8s | %8s' % ('case', 'qTailB_b', 'qTailB_q', 'IDENT')
    print(hdr)
    print('  ' + '-' * (len(hdr) - 2))
    tb = tq = 0
    for name, c, ra, rb, ident in rows:
        me = ra['mech']
        tb += me[21]
        tq += me[22]
        print('  %-18s | %8d %8d | %8s' % (name, me[21], me[22], 'yes' if ident else 'NO'))
    print('  %-18s | %8d %8d' % ('合计', tb, tq))
    if tb == 0:
        bad += 1
        print('  !!! 新路径一次都没执行 ⇒ 唯一变量未被验证（等价于父包）')
    print('\nRESULT: %s   (动态：%d 项失败)' % ('PASS' if bad == 0 else 'FAIL', bad))
    return bad == 0


def main():
    os.makedirs(OUTD, exist_ok=True)
    args = sys.argv[1:]
    do_static = ('--ab' not in args)
    do_ab = ('--static' not in args)
    ok = True
    if do_static:
        ok = sec_static() and ok
    if do_ab:
        ok = sec_ab(args) and ok
    print('\nOVERALL: %s' % ('PASS' if ok else 'FAIL'))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
