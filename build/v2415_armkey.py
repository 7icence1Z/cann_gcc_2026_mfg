# -*- coding: utf-8 -*-
"""v2415_armkey：证明 tiling-key 第 4 轴 `ARM_CLASS` 真的改了**编译期**生成的内核（c4/c5 载荷）。

为什么必须有这个脚本（而不是直接跑 `build/laneprobe.py`）：
  `laneprobe.py` / `run_suite.py` 的驱动是 `RadiusGlobalCSR<DD, FP16>(...)` —— **不带第 4 个模板参数**
  ⇒ 它们只能跑到 `ARM_CLASS = false`（父包逐字行为）那一个实例。AGENTS §4(d) 已写明：本地门禁对
  `tiling_key_*.h` 的内容**零校验能力**（`ASCENDC_TPL_ARGS_SEL(...)` 在 CPU stub 里是吃掉一切变参的宏）。
  所以"新 key 到底生成了什么代码"在本地**只能**靠显式实例化来验：
      `RadiusGlobalCSR<DD, FP16, V2202Sync, /*ARM_CLASS=*/true>`  ← 与真机 `key=1` 实例同一份特化。
  本脚本就是这么干的：同一份 TU 用 `-DARMK=0/1` 各编一次，其余逐字相同。

载荷（**v1，已定稿**；11:44 的 c4/c5 类变体已于 11:5x 由 lead 判定前提作废并整条撤回，见 NOTES 附录）：
  `ARM_CLASS=1` ⇒ `spOK = useHalo ? true : (al64 <= nmax)`（删掉 `qn>=2` 与 `real>=64` 两个分布量）
  `ARM_CLASS=0` ⇒ 父包逐字 `spOK = useHalo ? true : ((qn >= 2) && (real >= 64) && (al64 <= nmax))`
  形状类 = `csr_shaped ∧ n < 8192 ∧ fp32`（c6 小点池档）。

本脚本要报的四个组合（`arm` = 该 shape 在真机 host 上会选的值，标 `(反事实)` 的那个真机不可达）：
  c4 × ARM_CLASS=0 ⇒ `spok` 应 == 1047（父包读数，laneprobe 同一口径）—— c4 不在类内
  c4 × ARM_CLASS=1 ⇒ `spok` 应 > 1047（反事实：若 c4 进类会多进池）
  c6 × ARM_CLASS=0 ⇒ `spok` 应 == 2（**父包原闸**：反事实，c6 在类内不会走这一支）
  c6 × ARM_CLASS=1 ⇒ `spok` 应 ≈ `cells`（1061）—— c6 的真机实例，池容量闸吃满

计数器（全部复用 `run_suite.py` 的 `g_v2202_*` 口径，外加三个）：
  spok / poolg  —— 父包同一套计数器（`RS.INJ`），用于和 `laneprobe.py` 的读数**逐字比对**。
  armkey        —— 只写在 `if constexpr (ARM_CLASS)` 分支体内 ⇒ key=0 的二进制里它必须是 0（死码被裁掉）。
  qnsum/cells   —— `qn = qHi - qLo` 处累加 ⇒ `Σqn == m`（§9 ⑳ 的分区校验）。
  每核 ok       —— 驱动里已有的 `okv[bid]`（`RadiusGlobalCSR` 的返回值）逐核打印。

用法：python -X utf8 -B build/v2415_armkey.py [包名]
只读：只 import `build/v2202_suite/run_suite.py`，只在 `build/v2202_suite/_out/` 下落临时文件。
"""
import io
import os
import subprocess
import sys
import zlib

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
import run_suite as RS  # noqa: E402

ab = RS.ab
PKG = sys.argv[1] if len(sys.argv) > 1 else 'v2415-armclass'
BN = 40

# ---- 只在本轴用得上的三个计数器 ----
DECL5 = RS.DECL + (
    'static long long g_k_armkey = 0;   // 进入 `if constexpr (ARM_CLASS)` 分支的次数（key=0 必须为 0）\n'
    'static long long g_k_qsum   = 0;   // 阶段 5 每格 `qn` 的全局累加（应 == m）\n'
    'static long long g_k_cells  = 0;   // 阶段 5 真处理的格数（全局）\n'
)

DUMP5 = RS.DUMP + (
    '\nnamespace { struct AK { ~AK() {\n'
    '    fprintf(stderr, "ARMKEY key=%d armkey=%lld qnsum=%lld cells=%lld\\n",\n'
    '        (int)ARMK, g_k_armkey, g_k_qsum, g_k_cells);\n'
    '} } g_ak; }\n'
)

# ---- 注入：① qn 累加（`Σqn == m` 的分区校验）；② ARM_CLASS 分支的进入计数 ----
INJ_ARM = [
    ('        const int32_t qn  = qHi - qLo;',
     '        const int32_t qn  = qHi - qLo;\n'
     '#ifdef ARMK_PROBE\n'
     '        __atomic_fetch_add(&g_k_qsum, (long long)(qn > 0 ? qn : 0), __ATOMIC_RELAXED);\n'
     '        __atomic_fetch_add(&g_k_cells, 1LL, __ATOMIC_RELAXED);\n'
     '#endif'),
    # ② `if constexpr (ARM_CLASS) {` 之后立刻计数（key=0 时整段不实例化 ⇒ 计数保持 0）
    ('            if constexpr (ARM_CLASS) {\n',
     '            if constexpr (ARM_CLASS) {\n'
     '#ifdef ARMK_PROBE\n'
     '                __atomic_fetch_add(&g_k_armkey, 1LL, __ATOMIC_RELAXED);\n'
     '#endif\n'),
]

# ---- 注入：③ 驱动把第 4 个模板参数显式写出来（这是本脚本存在的唯一理由）----
DRVFIX_ARM = [
    ('                    const bool r = RadiusGlobalCSR<DD, FP16>(av[(size_t)bid], V2202Sync{&bar});',
     '                    const bool r = RadiusGlobalCSR<DD, FP16, V2202Sync, ARMK>(av[(size_t)bid], V2202Sync{&bar});'),
    # 逐核 ok 向量 + Σqn 一起打出来
    ('        for (int64_t bid = 0; bid < bn; ++bid) {\n'
     '            if (!okv[(size_t)bid]) { RadiusRunRange<DD, FP16>(av[(size_t)bid]); }\n'
     '        }',
     '        fprintf(stderr, "OKV key=%d n=%d :", (int)ARMK, (int)bn);\n'
     '        for (int64_t bid = 0; bid < bn; ++bid) { fprintf(stderr, " %d", okv[(size_t)bid]); }\n'
     '        fprintf(stderr, "\\n");\n'
     '        for (int64_t bid = 0; bid < bn; ++bid) {\n'
     '            if (!okv[(size_t)bid]) { RadiusRunRange<DD, FP16>(av[(size_t)bid]); }\n'
     '        }'),
]

# ---- 结构性不变量：`KernelRadius` 的**类外成员定义必须覆盖 ARM_CLASS=true 那一份特化** ----
#   平台的入口 `radius()` 会 `KernelRadius<DT_X, SMALL_US, USE_CSR, ARM_CLASS> op; op.Process();`。
#   `Process()` 的定义在类外（模板头 + 限定名两处都要写 ARM_CLASS）。**若漏写**，编译器只会为
#   `ARM_CLASS=false` 定义 `Process`，`ARM_CLASS=true` 那份**只有声明** ⇒ 真机 `key=1` 实例链接失败，
#   而本地所有门禁（`run_suite` / `laneprobe` / 本脚本的其它断言）**都看不见**：它们从不实例化那个
#   特化的 `Process`（CPU 驱动直接调 `RadiusGlobalCSR`，绕过 `KernelRadius`）。
#   ⇒ 用文本不变量把它钉住（这是**声明一致性**检查，不是运行时检查；本脚本已核过 `v2415` 的形态：
#     漏写时 `g++` 只在真机实例化路径报 "used but never defined"，本地零告警）。
STRUCT_CHECKS = [
    # (描述, 必须恰好出现的次数, 片段)
    ('Process 类外定义的模板头带 ARM_CLASS', 1,
     'template <class DT_X, bool SMALL_US, bool USE_CSR, bool ARM_CLASS>\n'
     '__aicore__ inline void KernelRadius<DT_X, SMALL_US, USE_CSR, ARM_CLASS>::Process() {'),
    ('入口按 4 参实例化 KernelRadius', 1,
     'KernelRadius<DT_X, SMALL_US, USE_CSR, ARM_CLASS> op;'),
    ('类模板声明是 4 参', 1,
     'template <class DT_X, bool SMALL_US = false, bool USE_CSR = false, bool ARM_CLASS = false>\n'
     'class KernelRadius {'),
    # 父包那 4 条显式实例化仍是 3 参（证明"新参数放末尾 + 默认值"的向后兼容契约没被破坏）
    ('RADIUS_CPU_SHIM 的 3 参显式实例化仍在', 4,
     'RadiusCsrNoSync>(const RadiusCoreArgs &, RadiusCsrNoSync);'),
]


def check_kernel_structure(pkg):
    src = io.open(os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'),
                  encoding='utf-8', newline='').read()
    for desc, want, frag in STRUCT_CHECKS:
        got = src.count(frag)
        assert got == want, '[结构不变量] %s：命中 %d 次，应 %d 次' % (desc, got, want)
    print('[struct] 4 条声明一致性不变量全部命中（含 ARM_CLASS=true 的 Process 定义）')


# 名字, n, m, d, k, r, dtype, ign, same, 真机 host 会选的 ARM_CLASS, spok 期望
#   spok 期望写成 (kind, 值)：'eq' = 必须等于；'gt' = 必须大于；'cells' = 必须 ≈ cells（池容量闸吃满）
CASES = [
    ('c4-n24025-m7585-k64-f32', 24025, 7585, 2, 64, 6.0, 'f32', 0, False, 0,
     {0: ('eq', 1047), 1: ('gt', 1047)}),
    ('c6-n5184-m15232-k17-f32', 5184, 15232, 2, 17, 6.0, 'f32', 0, False, 1,
     {0: ('eq', 2), 1: ('cells', 0.99)}),
]


def build_exe(pkg, armk):
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = '\n'.join(l for l in f.read().split('\n') if 'shim_fp16.h' not in l)
    for old, new in RS.DRVFIX:
        assert drv.count(old) == 1, 'DRVFIX: %s' % old[:60]
        drv = drv.replace(old, new)
    for old, new in DRVFIX_ARM:
        assert drv.count(old) == 1, 'DRVFIX_ARM 命中 %d 次: %s' % (drv.count(old), old[:60])
        drv = drv.replace(old, new)

    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'))
    for old, new in RS.INJ:
        n = core.count(old)
        assert n == 1, 'INJ 锚点命中 %d 次: %s' % (n, old[:70])
        core = core.replace(old, new)
    for old, new in INJ_ARM:
        n = core.count(old)
        assert n == 1, 'INJ_ARM 锚点命中 %d 次: %s' % (n, old[:70])
        core = core.replace(old, new)

    parts = [
        '// auto (build/v2415_armkey.py)  pkg=%s  ARMK=%d' % (pkg, armk),
        '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
        DECL5, ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        '#define V2202_SHIM_INLINED 1', RS.SHIMBASE, RS.SHIMTXT,
        'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1',
        core, RS.RUNTIME, drv + DUMP5,
    ]
    tu = os.path.join(RS.OUTD, '_tu_armkey%d_%s.cpp' % (armk, pkg))
    exe = os.path.join(RS.OUTD, '_armkey%d_%s.exe' % (armk, pkg))
    os.makedirs(RS.OUTD, exist_ok=True)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    r = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread',
                        '-DARMK=%d' % armk, '-DARMK_PROBE=1', tu, '-o', exe],
                       capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stderr[-4000:])
        raise SystemExit('compile failed (ARMK=%d)' % armk)
    print('[build] ARMK=%d  %s  (%d B)' % (armk, exe, os.path.getsize(exe)))
    return exe


def main():
    check_kernel_structure(PKG)
    exes = {0: build_exe(PKG, 0), 1: build_exe(PKG, 1)}
    print('')
    print('%-28s %-4s %-4s %5s %7s %7s %8s %8s %6s %6s' %
          ('case', 'arm', 'ok', 'csr', 'spok', 'poolg', 'armkey', 'qnsum', 'cells', 'perOK'))
    fails = 0
    for (nm, n, m, d, k, r, dt, ign, same, hk, exp) in CASES:
        c = ab.case_of(nm, n, m, d, k, r, ign=bool(ign), dtype=dt,
                       seed=(zlib.crc32(nm.encode('utf-8')) & 0xFFFF) + 7,
                       same=same, bx=1, by=1, half=400)[1]
        for armk in (0, 1):
            exe = exes[armk]
            out = os.path.join(RS.OUTD, 'armkey%d_%s.txt' % (armk, nm))
            raw2, err = ab.run(exe, c, out, BN)
            if raw2 is None:
                print('%-28s %-4d CRASH %s' % (nm, armk, (err or '')[-200:]))
                fails += 1
                continue
            ok, msg, det = RS.cmp_gold(raw2, c)
            pa = RS.parse_all(err)
            kv = {}
            okv = []
            for ln in (err or '').split('\n'):
                if ln.startswith('ARMKEY '):
                    for it in ln[7:].split():
                        a, b = it.split('=', 1)
                        kv[a] = int(b)
                elif ln.startswith('OKV '):
                    body = ln.split(':', 1)[1].strip()
                    okv = [int(x) for x in body.split()] if body else []
            tag = '' if armk == hk else ' (反事实)'
            print('%-28s %-4d %-4s %5s %7s %7s %8s %8s %6s %6d%s' %
                  (nm, armk, 'PASS' if ok else 'FAIL',
                   pa.get('csrok'), pa.get('spok'), pa.get('poolg'),
                   kv.get('armkey'), kv.get('qnsum'), kv.get('cells'), sum(okv), tag))
            # 分区校验：Σqn == m，且 csrok + csrno == 40
            qnsum = kv.get('qnsum') or 0
            cells = kv.get('cells') or 0
            if qnsum != m:
                print('      !! Σqn(%d) != m(%d)' % (qnsum, m))
                fails += 1
            if (pa.get('csrok') or 0) + (pa.get('csrno') or 0) != BN:
                print('      !! csrok+csrno != %d' % BN)
                fails += 1
            if len(okv) != BN:
                print('      !! per-core ok 向量长度 %d != %d' % (len(okv), BN))
                fails += 1
            if armk == 0 and (kv.get('armkey') or 0) != 0:
                print('      !! key=0 却进了 ARM_CLASS 分支 ⇒ 死码没被裁掉')
                fails += 1
            # 预登记的 spok 期望（本载荷唯一的新事实）
            spok = pa.get('spok') or 0
            kind, val = exp[armk]
            if kind == 'eq' and spok != val:
                print('      !! spok(%d) 应 == %d' % (spok, val))
                fails += 1
            elif kind == 'gt' and not (spok > val):
                print('      !! spok(%d) 应 > %d' % (spok, val))
                fails += 1
            elif kind == 'cells' and not (spok >= int(val * cells)):
                print('      !! spok(%d) 应 >= %d (= %g x cells %d)' % (spok, int(val * cells), val, cells))
                fails += 1
            if not ok:
                print('      DIFF %s %s' % (msg, det))
                fails += 1
            if armk == hk and okv:
                print('      per-core ok[0..%d] = %s' % (len(okv) - 1, ' '.join(str(x) for x in okv)))
    print('')
    print('RESULT: %s' % ('PASS' if fails == 0 else 'FAIL(%d)' % fails))


if __name__ == '__main__':
    main()
