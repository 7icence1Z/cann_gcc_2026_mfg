# -*- coding: utf-8 -*-
"""v2128-t33-c2segrot-csr2 定向验证（本机 CPU 桩：只证语义 / 门控 / 分支覆盖，**不是性能证据**）。

T33 combo = 两个**严格正交**的包：
  Base  = `v2123-us4-c2segrot`（v2122 + c2 `segRot/multiB` 薄路径 + `tiling->spin` 清理 + 1 行
          `multiB` 维度的改进）
  CSR   = `v2126-csr-l1l2l5` 里的**恰好 2 行**（全在 `RadiusGlobalCSR` 内）：
            L1b  `as = ceil256(al)` → `ceil64(al)`（c4 的 al=192 不再被抬到 256）
            L5a  删 `syncAll(); // #1b`（纯本地标量段，无共享 GM 写后读）
  **不叠加** `v2124-us4-fastentry`：48 B tiling 结构保持不动（32 B GM 基址风险），
  本包 `radius_tiling.h` 与 host 均与 Base 逐字节相同。

四道证据（复用 v2123_v2124_verify.py / v2126_verify.py / v2122_verify.py 的 harness）：
  0) 静态门控：host 与 Base 逐字同；kernel 与 Base 的**行级 diff 恰 2 处**（一删一换）；
     两行与 v2126 逐字节一致；`syncAll()` = 7（Base 8 / v2126 7）；`as` 63 对齐恰 1 处、
     255 对齐只剩 1 处无关臂；`bulk = ccnt & ~15` 未动；CSR 五道形状闸、segB/multiB 闸、
     tvSpin 零残留、48 B ABI、L5b 阶段 6 段全部保持。
  1) us4 多批矩阵（`v2123_v2124_verify.py` 的 DRV_US4，`-DV2111_PROBE` 插桩执行计数）：
     逐字节对 C++ golden，要求 `diff=0`、`segrot=进/应进` 全等、`enter/seg/rot/q > 0`。
  2) 40 线程真同步 CSR（`v2126_verify.py` 的 CSR_CASES = c3/c4/c5 + c6 一致回退 + L1b/L5 专打格）：
     `A==B`、`ok=40/40`（或回退档 `0/40` 全一致）、`unwritten=0`、`viol=0`、`Σnq == m`。
  3) 冻结 `_suite_vec.py` 的 29 用例矩阵 × (bn=1, bn=40) A/B 逐字节（58 次对拍）。

用法：python -X utf8 -B build/v2128_verify.py [--skip3]
"""
import difflib
import importlib.util
import io
import os
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
PKG = 'v2128-t33-c2segrot-csr2'
BASE = 'v2123-us4-c2segrot'
CSRSRC = 'v2126-csr-l1l2l5'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
HOST = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_host', 'radius.cpp')
OUTD = os.path.join(ROOT, 'build', 'v2128_verify_out')
os.makedirs(OUTD, exist_ok=True)


def _load(name, rel):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, rel))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


# 冻结 harness（只读引用）：v2122 = CSR 驱动 / part2 / part3；v2123 = us4 多批驱动；v2126 = CSR 用例表
v22 = _load('_v22', 'build/v2122_verify.py')
v23 = _load('_v23', 'build/v2123_v2124_verify.py')
v26 = _load('_v26', 'build/v2126_verify.py')

FAILS = v22.FAILS
fail = v22.fail
read_txt = v22.read_txt
strip_comments = v22.strip_comments
norm = v22.norm
v22.KERNEL, v22.HOST, v22.OUTD = KERNEL, HOST, OUTD


def _p(pkg, rel):
    return os.path.join(ROOT, 'ops', 'radius', pkg, rel)


# ============================================================ 0) 静态门控
K48 = 'static_assert(sizeof(RadiusTilingData) == 48u'
K64 = 'static_assert(sizeof(RadiusTilingData) == 64u'

STAGE6 = ('    // ================= 阶段 6：读本核行区间的 cnt → sync#5 → 写 out0 行 =================\n'
          '    DataCopyPad(u.dd, gCN[(uint32_t)q0], {1u, (uint32_t)(nq * 4), 0u, 0u, 0u}, padF);\n'
          '    PipeBarrier<PIPE_ALL>();\n'
          '    syncAll();                                   // #5（先把 cnt 读进 UB，避免与本阶段的 out0 覆写相撞）\n')

# 与 v2126 / v2123 共用同一批形状闸（逐字摘自 v2126_verify.py part0_gates）
CSR_GATES = [
    ('n 下界 4096', 'if (a.n < 4096) { return false; }'),
    ('m 上界 131072', 'if (a.m > 131072) { return false; }'),
    ('m 下界 (kW?1024:512)', 'if (a.m < (kW ? (int64_t)1024 : (int64_t)512)) { return false; }'),
    ('kW 档 k in [9,31] ∧ n<=8192',
     'if (!((DD == 2) && !FP16 && a.k >= 9 && a.k <= 31 && a.n >= 4096 && a.n <= 8192)) { return false; }'),
    ('!kW 档 k 下界/上界', 'else if (((((DD == 2) && FP16) ? (a.k < 16) : (a.k < 32))) || a.k > 2048) {'),
]

US4_GATES = [
    ('segB 定义', 'const bool segB = (tvBx > 1u) && (tvD == 2u) && (tvFp16 == 0u) && (tvBy >= 1u);'),
    ('fastOK 首项', '((tvBx == 1u) || segB) &&'),
    ('multiB 定义', 'const bool multiB = segRot && (DD == 2) && (!FP16);'),
    ('入口闸放宽', 'if (!((!a.seg) || (a.bx == 1) || multiB)'),
    ('批数/查询数闸', 'if (multiB && (a.bx < 2 || a.bx > 64 || a.by < 1 ||'),
    ('每核查询数闸', 'if (nq > 16) { return false; }'),
    ('ixT 32 B 对齐', 'static_assert((oIXT & 31u) == 0u'),
    ('ptr 单调 hardened', 'if (qseg <= qcur) { return false; }'),
    ('环序 Gather', 'Gather(c0, raw, ixT.template ReinterpretCast<uint32_t>(), 0u, nvu);'),
]


def part0_static():
    print('=== 0) 静态门控（Base = %s；CSR 两行来源 = %s）===' % (BASE, CSRSRC))
    k = read_txt(KERNEL)
    kb = read_txt(_p(BASE, 'op_kernel/radius.cpp'))
    k26 = read_txt(_p(CSRSRC, 'op_kernel/radius.cpp'))
    h = read_txt(HOST)
    hb = read_txt(_p(BASE, 'op_host/radius.cpp'))
    kc, kbc = strip_comments(k), strip_comments(kb)

    # 0a host 与 Base 逐字相同（v2124 未叠加 ⇒ 入口仍是 48 B DataCopyPad 形态）
    if norm(strip_comments(h)) != norm(strip_comments(hb)):
        fail('0a host 与 Base 不一致（本包不应改 host）')
    else:
        print('  0a `op_host/radius.cpp` 与 Base 去注释后逐字相同（%d B）' % os.path.getsize(HOST))

    # 0b kernel 与 Base 的行级 diff 必须**恰 2 处**：一删（#1b）、一换（as 对齐）
    ln, lb = k.split('\n'), kb.split('\n')
    ops = [o for o in difflib.SequenceMatcher(None, lb, ln, autojunk=False).get_opcodes()
           if o[0] != 'equal']
    if len(ops) != 2:
        fail('0b kernel 与 Base 的差异不是 2 处：%r' % [(o[0], o[2] - o[1], o[4] - o[3]) for o in ops])
    else:
        (t1, a1, b1, c1, d1), (t2, a2, b2, c2, d2) = ops
        if not (t1 == 'delete' and b1 - a1 == 1 and '#1b' in lb[a1]):
            fail('0b 第 1 处差异不是「删 #1b」：%s L%d-%d %r' % (t1, a1 + 1, b1, lb[a1:b1][:1]))
        elif not (t2 == 'replace' and b2 - a2 == 1 and d2 - c2 == 1
                  and '(al + 255u) & ~255u' in lb[a2] and '(al + 63u) & ~63u' in ln[c2]):
            fail('0b 第 2 处差异不是「as 255→63」：%s L%d %r → %r'
                 % (t2, a2 + 1, lb[a2:b2][:1], ln[c2:d2][:1]))
        else:
            print('  0b kernel 与 Base 的行级 diff 恰 2 处：删 L%d(`#1b`) / 换 L%d(`as` 255→63)'
                  % (a1 + 1, a2 + 1))

    # 0c 两行与 v2126 逐字节一致
    as_line = '                const int32_t as = (int32_t)((al + 63u) & ~63u);'
    if k.count(as_line) != 1 or k26.count(as_line) != 1:
        fail('0c `as` 新行与 v2126 不逐字节一致（本包 %d 次 / v2126 %d 次）'
             % (k.count(as_line), k26.count(as_line)))
    else:
        print('  0c `as = ceil64(al)` 行与 v2126 逐字节一致（恰 1 处）')
    if k.count('// #1b') != 0 or kb.count('// #1b') != 1:
        fail('0c `#1b` 残留/Base 锚点异常：本包 %d / Base %d' % (k.count('// #1b'), kb.count('// #1b')))
    else:
        print('  0c `syncAll() // #1b` 已删（Base 恰 1 处，本包 0 处）')

    # 0d syncAll 计数：本包 7 = v2126；Base 8
    ns, nsb, ns26 = kc.count('syncAll();'), kbc.count('syncAll();'), strip_comments(k26).count('syncAll();')
    if (ns, nsb, ns26) != (7, 8, 7):
        fail('0d syncAll() 计数不对：本包=%d(期望7) Base=%d(期望8) v2126=%d(期望7)' % (ns, nsb, ns26))
    else:
        print('  0d syncAll() 8 → 7（与 v2126 同：6 道 + #6 kW 专属 1 道）')

    # 0e 对齐形态：63 恰 1 处；255 只剩 Base 那处无关臂（uint32_t 版本）
    if k.count('(al + 63u) & ~63u') != 1:
        fail('0e `63` 对齐不是恰 1 处：%d' % k.count('(al + 63u) & ~63u'))
    elif k.count('(al + 255u) & ~255u') != 1 or kb.count('(al + 255u) & ~255u') != 2:
        fail('0e 255 对齐计数异常：本包=%d(期望1) Base=%d(期望2)'
             % (k.count('(al + 255u) & ~255u'), kb.count('(al + 255u) & ~255u')))
    else:
        print('  0e `as` 63 对齐 1 处；255 对齐只剩 Base 里那处无关臂（`uint32_t as` @L2438）')

    # 0f `bulk = ccnt & ~15`（v2126 的 L1 已否掉）必须与 Base 一致
    if k.count('const int32_t bulk = ccnt & ~15;') != 1 or k.count('const int32_t bulk = ccnt & ~7;'):
        fail('0f `bulk = ccnt & ~15` 异常（16 half = 32 B 粒度）')
    else:
        print('  0f `bulk = ccnt & ~15` 保持 16 half 粒度（L1 未叠加）')

    nk = norm(k)
    for nm, txt in CSR_GATES:
        if norm(txt) not in nk:
            fail('0g CSR 形状闸「%s」缺失' % nm)
        elif norm(txt) not in norm(kb):
            fail('0g Base 里找不到同名 CSR 闸（判据失效）：%s' % nm)
    print('  0g CSR 五道形状闸与 Base 逐字同形')
    for nm, txt in US4_GATES:
        if norm(txt) not in nk:
            fail('0h us4 门「%s」缺失：%s' % (nm, txt[:60]))
    print('  0h segB / fastOK / multiB / nq<=16 / ixT 32 B / ptr 硬化 / 环序 Gather 就位')

    # 0i tvSpin 未初始化读零残留 + host 写 tiling->spin
    for nm, txt in (('kernel tvSpin 声明', 'uint32_t tvSpin;'),
                    ('kernel tvSpin 读', 'tvSpin = tilUb.GetValue(10u);'),
                    ('kernel td_.spin 读者', 'if (td_.spin != 0u)')):
        if norm(txt) in norm(k):
            fail('0i %s 仍在（未初始化读没清干净）' % nm)
    if norm('tiling->spin = spin;') not in norm(strip_comments(h)):
        fail('0i host 没有写 `tiling->spin`')
    else:
        print('  0i `tvSpin`/`td_.spin` 零残留；host 已写 `tiling->spin`')

    # 0j 48 B tiling ABI 保持（v2124 未叠加）
    if norm(K48) not in nk:
        fail('0j 48 B `sizeof` 断言不见了')
    elif norm('DataCopyPad(tilUb, tilGm, cpTil, padTil);') not in nk:
        fail('0j 48 B `DataCopyPad(tilUb, ...)` 形态不见了')
    elif norm(K64) in nk or norm('DataCopy(tilUb, tilGm, 16u);') in nk:
        fail('0j 出现了 v2124 的 64 B 形态（本包刻意不叠加）')
    else:
        print('  0j 48 B tiling ABI 保持（`sizeof == 48` + `DataCopyPad(tilUb, ...)`；无 64 B 形态）')

    # 0k L5b 否决保持：阶段 6 的 cnt 读 + #5 与 Base 逐字相同，且读在 #4 之后
    i4 = k.find('syncAll();                                   // #4')
    ic = k.find('DataCopyPad(u.dd, gCN[(uint32_t)q0]')
    if STAGE6 not in k or STAGE6 not in kb:
        fail('0k 阶段 6 的 cnt 读/#5 段与 Base 不逐字相同（L5b 回滚被破坏）')
    elif not (i4 >= 0 and ic >= 0 and i4 < ic):
        fail('0k 顺序错：cnt 读必须在 #4 之后（i4=%d ic=%d）' % (i4, ic))
    else:
        print('  0k L5b 保持否决：cnt 读在 #4 之后、#5 保留（与 Base 逐字相同）')

    # 0l 删屏障的位置正确：PipeBarrier 紧接 `if (bad)`，且 Base 的 3 行形态存在
    adj_new = '    PipeBarrier<PIPE_ALL>();\n    if (bad) { return false; }'
    adj_old = '    PipeBarrier<PIPE_ALL>();\n    syncAll();                                    // #1b\n    if (bad) { return false; }'
    if adj_new not in k or adj_old not in kb:
        fail('0l `#1b` 删除位置不在 `bad` 检查前（或 Base 锚点失效）')
    else:
        print('  0l `#1b` 删除位置正确：`PipeBarrier` 紧接 `if (bad)`（只删屏障、不动语义）')


# ============================================================ 主流程
def part1_us4():
    print('\n=== 1) us4 多批矩阵（含 `-DV2111_PROBE` 插桩执行计数）===')
    # 复用 v2123_v2124_verify.py 的 DRV_US4 与 compile_tu（它会带 V2111_PROBE / RADIUS_PROBE）
    exe = v23.compile_tu('us4', True, v23.DRV_US4, KERNEL, OUTD)
    v23.part1(exe)
    return exe


def part2_csr():
    print('\n=== 2) 40 线程真同步 CSR（c3/c4/c5 + c6 回退 + L1b/L5 专打格）===')
    exeA = v22.compile_tu('csr_A', False, v22.DRV_CSR)
    exeB = v22.compile_tu('csr_B', True, v22.DRV_CSR)
    # 复用 v2126_verify.py 的 CSR_CASES 与其 part2 逻辑；把它的 OUTD / fail 指到本脚本
    v26.OUTD = OUTD
    v26.FAILS = FAILS
    v26.fail = fail
    v26.part2_csr(exeA, exeB)


def part3_matrix():
    v22.part3_matrix()


def main():
    skip3 = '--skip3' in sys.argv
    part0_static()
    part1_us4()
    part2_csr()
    if not skip3:
        part3_matrix()
    print('\n=== SUMMARY ===')
    if FAILS:
        print('RESULT: FAIL (%d)' % len(FAILS))
        for f in FAILS[:25]:
            print('   - ' + f)
        sys.exit(1)
    print('RESULT: PASS（静态 2 行 diff / us4 多批+插桩 / 40 线程 CSR / 29×2 矩阵）')


if __name__ == '__main__':
    main()
