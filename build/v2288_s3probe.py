# -*- coding: utf-8 -*-
"""v2288-csr-s3slice 的 `bn=40` S3 切片探针（**新建脚本**，不改任何冻结文件）。

为什么必须有它（`AGENTS.md` §9 第 20 条）：五道门全跑 `bn=1`，而 `bn=1` 下
`blockDim = min(AIV, m) = 1` ⇒ S3 的「40 核按格分片」只有 1 个核在跑，
`Σ(切片) == C` 与「`sLen == 0` 的核仍过屏障」这两条**零覆盖**。

本脚本复用 `build/v2202_suite/run_suite.py` 的编译/驱动/golden 机制（importlib 加载，
只**追加**插桩），插桩点与判据：

  ① `@@S3`：挂在切片路径入口（`sLen` 声明之后）⇒ 每核一行，报 `c0/sLen/C/SW`；
     判据：**40 条**、`bid` 覆盖 `0..39`、`Σ sLen == C`、`c0 == bid*SW`。
  ② `@@OLD`：挂在 `else`（全量 40 行归约）分支体第一条语句之前 ⇒ 判据：**必须 0 条**
     （0 条 = 40 核全部走了新切片路径，机制**真的执行了**，不是"七门全绿但触发 0 次"）。
  ③ `@@COFF tab=P|Q`：挂在**四处** `RadiusCsrPrefixVec<DD>` 调用的**每一个**之后
     （两个分支同文本 ⇒ 两条路都覆盖）⇒ 判据：40 核 `cOff` FNV 哈希**逐位相同**、
     `cOff[C-1] + cTot[C-1] == n`（表 P）/ `== m`（表 Q）。
  ④ golden 逐字节一致（`rs.cmp_gold`）。

`--pkg=<包名>` 可把同一份探针打到基线包上做**对照**（证明父包在 C=144/64 的小 C 档走的是
`else` 全量路、在 C=576/1024/1728 档走的是 M5-2 切片）。

用法：
  python -B build\\v2288_s3probe.py                       # 本包，6 例
  python -B build\\v2288_s3probe.py --pkg=v2265-c5-postS-ign  # 对照（父包）
"""
import importlib.util
import io
import os
import re
import subprocess
import sys
import time
import zlib

ROOT = r'D:\cann_gcc_2026_mfg'
os.chdir(ROOT)
PKG = 'v2288-csr-s3slice'
for _i, _a in enumerate(sys.argv):
    if _a.startswith('--pkg='):
        PKG = _a.split('=', 1)[1]
spec = importlib.util.spec_from_file_location(
    'rs', os.path.join(ROOT, 'build', 'v2202_suite', 'run_suite.py'))
rs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rs)
ab = rs.ab

rs.DECL = '#include <cstdio>\n#include <cstdint>\n' + rs.DECL

INJ_S3_NEW = ('{ fprintf(stderr, "@@S3 bid=%d c0=%d sLen=%d C=%d SW=%d k=%d m=%d n=%d\\n", '
              '(int)a.bid, (int)c0, (int)sLen, (int)C, (int)SW, (int)a.k, (int)a.m, (int)a.n); '
              'fflush(stderr); }\n            ')
INJ_S3_OLD = ('{ fprintf(stderr, "@@S3 bid=%d c0=%d sLen=%d C=%d SW=%d k=%d m=%d n=%d\\n", '
              '(int)a.bid, (int)c0, (int)sLen, (int)C, (int)0, (int)a.k, (int)a.m, (int)a.n); '
              'fflush(stderr); }\n            ')
ANCHOR_NEW = ('        const int32_t sLen = (C > c0) ? (((C - c0) < SW) ? (C - c0) : SW) : 0;')
ANCHOR_OLD = '        const int32_t sLen = c1 - c0;'
ANCHOR_ELSE = '        const bool hStg8 = ((8 * C) <= (8 * 1024));'
INJ_OLD = ('{ fprintf(stderr, "@@OLD bid=%d C=%d\\n", (int)a.bid, (int)C); fflush(stderr); }\n        ')


def _coff(tab, off, tot):
    return ('{ unsigned long long _h0 = 1469598103934665603ull;\n'
            '          for (int32_t _i = 0; _i < C; ++_i) { _h0 = (_h0 ^ (unsigned long long)'
            '(uint32_t)u.%s.GetValue((uint32_t)_i)) * 1099511628211ull; }\n'
            '          fprintf(stderr, "@@COFF tab=%s bid=%%d C=%%d h=%%016llx c00=%%d c0m=%%d sum=%%d\\n",\n'
            '                  (int)a.bid, (int)C, _h0, (int)u.%s.GetValue(0u),\n'
            '                  (int)u.%s.GetValue((uint32_t)(C / 2)),\n'
            '                  (int)u.%s.GetValue((uint32_t)(C - 1)) + '
            '(int)u.%s.GetValue((uint32_t)(C - 1)));\n'
            '          fflush(stderr); }\n        ' % (off, tab, off, off, off, tot))


CALL_P = '        RadiusCsrPrefixVec<DD>(u, u.cAcc, u.hrow, u.cOff, u.cMy, u.cTot, C);'
CALL_Q = '        RadiusCsrPrefixVec<DD>(u, u.qAcc, u.hrow, u.qOff, u.qMy, u.qTot, C);'


def build_exe(pkg, tag=''):
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = '\n'.join(l for l in f.read().split('\n') if 'shim_fp16.h' not in l)
    for old, new in rs.DRVFIX:
        assert drv.count(old) == 1, 'DRVFIX 锚点: %s' % old[:60]
        drv = drv.replace(old, new)
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'))
    # ① 切片路径入口（新旧两个包锚点不同，按命中自动选）
    n_new, n_old = core.count(ANCHOR_NEW), core.count(ANCHOR_OLD)
    assert n_new + n_old == 1, 'S3 锚点命中异常: new=%d old=%d' % (n_new, n_old)
    if n_new == 1:
        core = core.replace(ANCHOR_NEW, ANCHOR_NEW + '\n' + INJ_S3_NEW)
    else:
        core = core.replace(ANCHOR_OLD, ANCHOR_OLD + '\n' + INJ_S3_OLD)
    # ② else（全量路）入口
    assert core.count(ANCHOR_ELSE) == 1, 'else 锚点命中 %d 次' % core.count(ANCHOR_ELSE)
    core = core.replace(ANCHOR_ELSE, INJ_OLD + ANCHOR_ELSE)
    # ③ 四处 RadiusCsrPrefixVec 调用之后各挂一份哈希（两分支同文本，各自成对）
    for call, ins in ((CALL_P, _coff('P', 'cOff', 'cTot')), (CALL_Q, _coff('Q', 'qOff', 'qTot'))):
        assert core.count(call) == 2, 'RadiusCsrPrefixVec 锚点命中 %d 次: %s' % (core.count(call), call[:50])
        core = core.replace(call, call + '\n' + ins)
    parts = [
        '// 自动生成（build/v2288_s3probe.py）  pkg=%s' % pkg,
        '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
        rs.DECL, ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        '#define V2202_SHIM_INLINED 1', rs.SHIMBASE, rs.SHIMTXT,
        'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1',
        core, rs.RUNTIME, drv + rs.DUMP,
    ]
    tu = os.path.join(rs.OUTD, '_tu_%s_s3%s.cpp' % (pkg, tag))
    exe = os.path.join(rs.OUTD, '_%s_s3%s.exe' % (pkg, tag))
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    t0 = time.monotonic()
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    dt = time.monotonic() - t0
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % pkg)
    return exe, dt


# ---------- 矩阵：c3 / c4 / c5 / c6 四形，C 覆盖 1728 / 1024 / 576 / 144 / 64 ----------
#   `n` 用 §0.3 判题分箱内的值；`m/k` 仍属未测项，故每形取两档把 C 的上/下界都压出来。
CASES = [
    # (name, n, m, d, k, r, dtype)   —— C 由 kernel L4265-4344 的容量闸现场选出（@@S3 里回报）
    ('c3-f16-k64-n16385-m512',  16385,  512, 2, 64, 6.0, 'f16'),  # f16s 档 C=256（40*32=1280）
    ('c3-f16-k64-n16385-m4096', 16385, 4096, 2, 64, 6.0, 'f16'),  # 同上，m 放大不改档
    ('c4-f32-k64-n24576-m2560', 24576, 2560, 2, 64, 6.0, 'f32'),  # C=1024（32 核满载 / 8 核 sLen==0）
    ('c5-f32-k64-n57344-m5120', 57344, 5120, 3, 64, 6.0, 'f32'),  # C=1728（40*48=1920，最紧；4 核 sLen==0）
    ('c5-f32-k64-n57344-m2700', 57344, 2700, 3, 64, 6.0, 'f32'),  # C=1000（1728 装不下 => 父包 1000 档）
    ('c6-f32-k12-n8192-m4096',   8192, 4096, 2, 12, 6.0, 'f32'),  # kW 档 C=1024
    ('c6-f32-k12-n8192-m1700',   8192, 1700, 2, 12, 6.0, 'f32'),  # kW 档 C=256（32 核 sLen==0）
    # ↑ C=144 是本包与父包的**行为分界**：父包 `C >= 256` 门 ⇒ 走 else「40 行 × C 全量 Add」；
    #   本包门放宽到 `C <= 40*SW` ⇒ 进切片（144 = 4*32 + 16 ⇒ 5 核有活 / 35 核 sLen==0）。
    ('c6-f32-k9-n4096-m1024',    4096, 1024, 2,  9, 6.0, 'f32'),  # C=144（分界证据）
]
MSCAN = [('mscan-k12-n8192-m%04d' % _m, 8192, _m, 2, 12, 6.0, 'f32') for _m in (600, 900, 1200, 1700)]
MSCAN += [('mscan-k9-n4096-m%04d' % _m, 4096, _m, 2, 9, 6.0, 'f32') for _m in (1024, 1200, 2000)]

RE_S3 = re.compile(r'@@S3 bid=(\d+) c0=(-?\d+) sLen=(\d+) C=(\d+) SW=(\d+) k=(\d+) m=(\d+) n=(\d+)')
RE_COFF = re.compile(r'@@COFF tab=([PQ]) bid=(\d+) C=(\d+) h=([0-9a-f]{16}) c00=(-?\d+) c0m=(-?\d+) sum=(-?\d+)')


def main():
    os.makedirs(rs.OUTD, exist_ok=True)
    scan = any(a == '--mscan' for a in sys.argv)
    only = [a.split('=', 1)[1] for a in sys.argv if a.startswith('--only=')]
    isbase = (PKG != 'v2288-csr-s3slice')
    cases = MSCAN if scan else CASES
    if only:
        cases = [c for c in cases if any(o in c[0] for o in only)]
    exe, cdt = build_exe(PKG)
    print('包=%s  编译: OK %.2f s%s' % (PKG, cdt, '   [--mscan 扫 m]' if scan else ''))
    print('-' * 160)
    allok, rows = True, []
    for name, n, m, d, k, r, dtype in cases:
        case = ab.case_of(name, n, m, d, k, r, ign=False, dtype=dtype,
                          seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                          nohit=False, same=False, bx=1, by=1, half=400)[1]
        out = os.path.join(rs.OUTD, '%s_%s_b40.txt' % (PKG, name))
        raw, err = ab.run(exe, case, out, 40)
        if raw is None:
            print('%-26s FAIL CRASH %s' % (name, (err or '')[-200:]))
            allok = False
            continue
        ok, msg, det = rs.cmp_gold(raw, case)
        s3 = [tuple(int(x) for x in t) for t in RE_S3.findall(err or '')]
        coff = [t for t in RE_COFF.findall(err or '')]
        nold = (err or '').count('@@OLD')
        C = s3[0][3] if s3 else -1
        SW = s3[0][4] if s3 else -1
        nc = len(s3)
        bids = sorted(t[0] for t in s3)
        sumlen = sum(t[2] for t in s3)
        busy = len([t for t in s3 if t[2] > 0])
        c0ok = all(t[1] == t[0] * SW for t in s3) if SW > 0 else True   # 父包是变长 8 格切片，无 SW
        hP = sorted(set(t[3] for t in coff if t[0] == 'P'))
        hQ = sorted(set(t[3] for t in coff if t[0] == 'Q'))
        nclP = len([t for t in coff if t[0] == 'P'])
        nclQ = len([t for t in coff if t[0] == 'Q'])
        sP = sorted(set(int(t[6]) for t in coff if t[0] == 'P'))
        sQ = sorted(set(int(t[6]) for t in coff if t[0] == 'Q'))
        # 切片路径的全套判据（40 核全覆盖 + 切片恰好铺满 C + 40 核 cOff 逐位相同 + ΣcTot==n/m）
        hasl = (nc == 40 and bids == list(range(40)) and sumlen == C and c0ok
                and len(hP) == 1 and len(hQ) == 1 and nclP == 40 and nclQ == 40
                and sP == [n] and sQ == [m])
        if isbase:
            # 对照模式（父包）：切片路径**或** "40 核走 else 全量路" 都算预期，只记录是哪一条
            good = bool(ok) and ((hasl and nold == 0) or (nc == 0 and nold == 40))
        elif scan:
            # 扫 m 模式：容量闸可能整臂拒绝（nc==0），那不是失败，只记录
            good = bool(ok) and ((hasl and nold == 0) if nc else True)
        else:
            good = bool(ok) and hasl and nold == 0
        allok = allok and good
        path = '切片' if nc == 40 else ('全量else' if nold else '未进CSR')
        rows.append((name, C, SW, nc, nold, path, good))
        print('%-26s C=%-5d SW=%-3d 路径=%-8s 核=%2d 有活=%2d ΣsLen=%-5d c0ok=%-5s 段P/Q=%d/%d '
              'hP=%s hQ=%s sP=%s sQ=%s gold=%-4s %s' % (
                  name, C, SW, path, nc, busy, sumlen, c0ok, nclP, nclQ,
                  (hP[0] if hP else '-')[:12], (hQ[0] if hQ else '-')[:12],
                  sP, sQ, 'OK' if ok else 'DIFF', 'PASS' if good else 'FAIL'))
        if not good:
            print('    ↑ 细目: nc=%d old=%d ΣsLen/C=%d/%d hP#=%d hQ#=%d c0ok=%s bids=%s' % (
                nc, nold, sumlen, C, len(hP), len(hQ), c0ok,
                ('%d..%d 重复%d' % (bids[0], bids[-1], 40 - len(set(bids)))) if bids else '(无)'))
    print('-' * 160)
    print('S3 切片探针 %d/%d PASS   （%s，bn=40，判据：40 核进切片 + ΣsLen==C + 40 核 cOff 逐位相同 '
          '+ ΣcTot==n/m + golden 逐字节 + else 分支 0 次）' % (sum(1 for x in rows if x[6]), len(rows), PKG))
    if isbase:
        print('   对照模式：允许 "40 核走 else 全量" 作为父包的预期形态（`C >= 256` 门）')
    cfgs = sorted(set((x[1], x[5]) for x in rows if x[1] > 0))
    print('   覆盖：' + '；'.join('C=%d→%s' % (c, p) for c, p in cfgs))
    print('RESULT: %s' % ('PASS' if (allok and rows) else 'FAIL'))
    return 0 if (allok and rows) else 1


if __name__ == '__main__':
    sys.exit(main())
