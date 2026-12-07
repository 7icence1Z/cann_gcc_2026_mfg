# -*- coding: utf-8 -*-
# =====================================================================
# [v2300_gate40] c4 判题拓扑（`bn = 40`）矩阵门禁
#
# 为什么单独一个脚本（AGENTS §9 ⑳）：
#   `run_suite.py` 的 34 条用例里只有 3 条 c4 档、且都 `ignSame=0`、`m <= 1600`，
#   而**凡依赖"每核工作量 / 分区平衡 / 核数"的分支，本地门禁对它零覆盖**
#   （`v1032-cellgroup` 五门全绿但 `bn=1` ⇒ 新分支一次没跑；`v1290-qtile8` 七门全绿但机制触发 0 次）。
#   ⇒ c4 的任何改动都必须另跑本矩阵：**40/40 核 `ok=1` + 逐查询行与全量扫 golden 逐字节相等**。
#
# 判据（三条全中才算 PASS）：
#   ① `csrok == 40 && csrno == 0` —— 40 个核**全部**走 `RadiusGlobalCSR` 并返回 true，
#      一个核回退到 `RadiusRunRange` 就判 FAIL（回退的核那格收益归零，而 diff 仍可能为 0 ⇒ 光看 diff 会漏）。
#   ② golden 逐字节相等（`run_suite.cmp_gold`）。
#   ③ `E == m*k`（`cmp_gold` 内部已查）⇒ **这就是 `Σnq == m` 的证明**：
#      输出恰有 m 行、每行 k 槽，且每行与全量扫 golden 逐 token 相同 ⇒ 每条查询被**恰好一次**正确写出。
#
# `ignSame ∈ {0, 1}` 双向都跑（题面判题 c4 = `ignSame == 1`，c5 = `0`；见 FACTS §66）。
#
# 用法：
#   python -B build/v2300_gate40.py <包名>
#   python -B build/v2300_gate40.py <包名> --fast      # 只跑 n×m 的角（4 组）
#   python -B build/v2300_gate40.py <包名> --keep
# =====================================================================
import io
import os
import sys
import time
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))

sys.stdout.reconfigure(encoding='utf-8', errors='replace')

import run_suite as S          # noqa: E402  复用 build_exe / parse_all / cmp_gold / ab（其 main 只在 __main__ 下跑）
ab = S.ab

D2K64 = 64                     # 判题 c4：D=2 / fp32 / k=64 / bn=40 / CELLS=40
D = 2
DENS = (0.126, 6.0)            # 稀疏 / 稠密（c4 判题密度 = 稀疏那条；稠密只作回归不变量）


def matrix(fast):
    """(n, m, r, ign) 矩阵。n 取判题分箱 c4 = [16384, 24576) 的三点。"""
    ns = (16384, 24576) if fast else (16384, 20480, 24576)
    ms = (512, 1600) if fast else (512, 1024, 1600, 2048)
    out = []
    for n in ns:
        for m in ms:
            for r in DENS:
                for ign in (0, 1):
                    out.append((n, m, r, ign))
    return out


def mapmode(exe, pkg, ns, ms):
    """准入边界图：只报 `csrok`（40 核里进 CSR 的个数），不做 golden（省时间）。

    为什么需要：`RadiusGlobalCSR` 的准入闸里有**按容量**的一条
    （L4340–4347 `a0 + 32 <= gO`，其中 `hB = 1280 + 320*C` **随 `n` 涨**、`gO = m*k*8` **随 `m` 涨**）
    ⇒ 存在一整片 `(n, m)` 区域是**40 核一致 `return false` 回落标量链**的。
    落在那片区域里的任何 c4 优化都是 0 收益，而光看 golden 全绿看不出来（回落照样对）。
    """
    print('准入边界图（`RADIUS_CSR` 进臂核数 / 40），k=%d ignSame=1 r=0.126：' % D2K64)
    hdr = '  n\\m   ' + ''.join('%7d' % m for m in ms)
    print(hdr)
    cells = {}
    for n in ns:
        line = '%6d ' % n
        for m in ms:
            name = 'map-n%d-m%d' % (n, m)
            case = ab.case_of(name, n, m, D, D2K64, 0.126, ign=True, dtype='f32',
                              seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                              same=False, bx=1, by=1, half=400)
            raw, err = ab.run(exe, case[1], os.path.join(S.OUTD, '%s_%s.txt' % (pkg, name)), 40)
            d = S.parse_all(err) if raw is not None else {}
            v = d.get('csrok', -1)
            cells[(n, m)] = v
            line += '%7s' % ('--' if v < 0 else ('%d' % v))
        print(line)
    full = [k for k, v in cells.items() if v == 40]
    none = [k for k, v in cells.items() if v <= 0]
    print('\n  进臂 40/40 的 (n,m)：%d 组；全核回落：%d 组' % (len(full), len(none)))
    if none:
        print('  全核回落的 (n,m)：%s' % ', '.join('(%d,%d)' % k for k in sorted(none)))
    return 0


def main(argv):
    if len(argv) < 2 or argv[1].startswith('-'):
        raise SystemExit('用法: python -B build/v2300_gate40.py <包名> [--fast] [--keep] [--map]')
    pkg = argv[1]
    fast = '--fast' in argv
    if not os.path.isdir(os.path.join(ROOT, 'ops', 'radius', pkg)):
        raise SystemExit('包不存在: ops/radius/%s' % pkg)
    os.makedirs(S.OUTD, exist_ok=True)

    print('=' * 118)
    print('[v2300_gate40] %s —— c4 判题拓扑 `bn=40` 矩阵（AGENTS §9 ⑳）' % pkg)
    print('  判据: ① csrok==40 ∧ csrno==0   ② 朴素全量扫 golden 逐字节相等（含 E==m*k ⇒ Σnq==m）')
    print('=' * 118)

    exe, cdt = S.build_exe(pkg, '_g40')
    print('编译: OK  %.2f s  (%s)\n' % (cdt, os.path.basename(exe)))

    if '--map' in argv:
        return mapmode(exe, pkg,
                       (16384, 18432, 20480, 22528, 24576),
                       (512, 640, 768, 896, 1024, 1280, 1600, 2048))

    rows = []
    npass = nfb = nfail = 0
    for (n, m, r, ign) in matrix(fast):
        name = 'g40-n%d-m%d-r%s-ign%d' % (n, m, ('%g' % r).replace('.', 'p'), ign)
        case = ab.case_of(name, n, m, D, D2K64, r, ign=bool(ign), dtype='f32',
                          seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                          same=False, bx=1, by=1, half=400)
        c = case[1]
        out = os.path.join(S.OUTD, '%s_%s.txt' % (pkg, name))
        t0 = time.monotonic()
        raw, err = ab.run(exe, c, out, 40)
        rd = time.monotonic() - t0
        if raw is None:
            print('%-34s CRASH %s' % (name, (err or '')[-180:]))
            rows.append((name, False, {}))
            nfail += 1
            continue
        d = S.parse_all(err)
        cok = d.get('csrok', -1)
        cno = d.get('csrno', -1)
        gok, gmsg, gdet = S.cmp_gold(raw, c)
        # 三态：
        #   PASS     = 40/40 进臂 + golden 逐字节相等（唯一算"覆盖到"的状态）
        #   FALLBACK = 40/40 全核回落 + golden 仍相等（父包自己的准入闸所致，合法但**零覆盖**，必须点名）
        #   FAIL     = 部分核进臂（0 < csrok < 40，最危险的不一致）或 golden 不等或 crash
        fallback = (cok == 0 and cno == 40 and gok)
        ok = (cok == 40) and (cno == 0) and gok
        rows.append((name, ok, d))
        if ok:
            npass += 1
            tagtxt = 'PASS'
        elif fallback:
            nfb += 1
            tagtxt = 'FALLBK'
        else:
            nfail += 1
            tagtxt = 'FAIL'
        print('%-34s %-6s csr %2d/40回退%-2d  golden %-4s  sort32=%-4d calib=%-4d spok=%-4d poolg=%-4d qsarm=%-4d  %.2fs%s'
              % (name, tagtxt, cok, max(cno, 0), 'OK' if gok else 'DIFF',
                 d.get('sort32', 0), d.get('calib', 0), d.get('spok', 0), d.get('poolg', 0),
                 d.get('qsarm', 0), rd, ('  └ ' + gdet) if not gok else ''))

    print('-' * 118)
    tot = npass + nfb + nfail
    # 「一次都没跑」判别：本矩阵必须真跑过 CSR 与排序链，否则 PASS 只是"旧路自比旧路"
    ran = any(x[2].get('csrok', 0) > 0 for x in rows)
    sorts = sum(x[2].get('sort32', 0) for x in rows)
    print('合计 %d/%d 进臂 PASS   %d 组全核回落（零覆盖，见下表）   %d 组 FAIL   CSR 真跑=%s   Sort32 调用合计=%d'
          % (npass, tot, nfb, nfail, ran, sorts))
    if nfb:
        print('  全核回落 = 父包准入闸（`a0+32 <= gO`，`hB=1280+320*C` 随 n 涨、`gO=m*k*8` 随 m 涨）所致：')
        for (name, ok, d) in rows:
            if d.get('csrok') == 0 and d.get('csrno') == 40:
                print('    └ %s' % name)
    if not ran:
        print('RESULT: FAIL（没有一次 `csrok>0` ⇒ 本矩阵对 CSR 臂零覆盖）')
        return 1
    if nfail or npass == 0:
        print('RESULT: FAIL')
        return 1
    print('RESULT: PASS%s' % ('（注意：%d 组零覆盖，见上）' % nfb if nfb else ''))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
