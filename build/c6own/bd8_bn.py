# -*- coding: utf-8 -*-
"""v2457-bd8 的本地探针：同一个包、同一份 kernel，只改 `bn`（伪核数），看语义会不会翻。

为什么这么写（对应 lead 的 ① 等价加固）：
  `v2433-bd8probe` 判题 c1 **WA / precision_ratio 0.87875**，而它的 kernel 一字未改、只把
  µs 四格的 `blockDim` 从 19/14/20/15 压到 8 ⇒ **内核在 `blockDim < 20` 下不是等价变换**。
  本脚本用同一套 harness（`build/v2202_suite/run_suite.py` 的 `build_exe` + 冻结 shim）
  把 `bn` 从 20 扫到 8/5/3，逐格比 golden ⇒ 如果本地也翻，就在本地拿到了修 bug 的判据。

用法：python -B build/c6own/bd8_bn.py <包名> <bn1,bn2,...> [case子串]
"""
import io
import os
import sys
import time
import zlib

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
import run_suite as RS  # noqa: E402

ab = RS.ab

PKG = sys.argv[1] if len(sys.argv) > 1 else 'v2335-us4-fma'
BNS = [int(x) for x in (sys.argv[2] if len(sys.argv) > 2 else '20,8').split(',')]
PICK = sys.argv[3] if len(sys.argv) > 3 else ''

# name, n, m, d, k, r, dtype, ign, bx, by, half
CASES = [
    # c1：!seg（bx==by==1）、D=3 fp32、k<64、m=75；n<=2048 是 RadiusSmallDirect 的服务面
    ('c1-like-n1536-m75-k32-f32', 1536, 75, 3, 32, 6.0, 'f32', 0, 1, 1, 400),
    # c7：同 m 量级、fp16（用例表 fp16=1 ⇒ c7 是 fp16）
    ('c7-like-n1536-m77-k32-f16', 1536, 77, 3, 32, 6.0, 'f16', 0, 1, 1, 400),
    # c2：seg 且 bx>1（用例表：多批只有 c2(bx>1) 与 c8(bx=1∧by>1)）、D=2 fp32 k=8
    ('c2-like-n1536-m42-k8-f32', 1536, 42, 2, 8, 6.0, 'f32', 0, 4, 1, 400),
    # c8：fp16 D=2 k=8，by>1
    ('c8-like-n1536-m45-k8-f16', 1536, 45, 2, 8, 6.0, 'f16', 0, 1, 4, 400),
    # 对照组：ms 格（wide_axis，本发一个字节不许动）
    ('c4-ctl-n24025-m7585-k64-f32', 24025, 7585, 2, 64, 6.0, 'f32', 0, 1, 1, 400),
    # ==== 大 n 档：`n > 2048` ⇒ 进不了 RadiusSmallDirect，改走 GridScan/VecGate 族 ====
    #   判题 c1 的 `n` 全仓未知（AGENTS §0.3 只有 c4/c5/c6 的 n 分箱）⇒ 这两条是关键分叉
    ('c1-like-n4096-m75-k32-f32', 4096, 75, 3, 32, 6.0, 'f32', 0, 1, 1, 400),
    ('c1-like-n8192-m75-k32-f32', 8192, 75, 3, 32, 6.0, 'f32', 0, 1, 1, 400),
    ('c7-like-n4096-m77-k32-f16', 4096, 77, 3, 32, 6.0, 'f16', 0, 1, 1, 400),
    ('c2-like-n4096-m42-k8-f32', 4096, 42, 2, 8, 6.0, 'f32', 0, 4, 1, 400),
    ('c8-like-n4096-m45-k8-f16', 4096, 45, 2, 8, 6.0, 'f16', 0, 1, 4, 400),
]


def main():
    exe, cdt = RS.build_exe(PKG)
    cases = [c for c in CASES if (not PICK) or (PICK in c[0])]
    print('=' * 122)
    print('[bd8_bn] pkg=%s   bn=%s   编译 %.1f s   用例 %d' % (PKG, BNS, cdt, len(cases)))
    print('=' * 122)
    print('%-30s %-4s %-6s %-8s %-6s %-6s' % ('case', 'bn', 'diff', 'ratio-ok', 'sec', 'note'))
    bad = []
    for (name, n, m, d, k, r, dt, ign, bx, by, half) in cases:
        c = ab.case_of(name, n, m, d, k, r, ign=bool(ign), dtype=dt,
                       seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                       same=False, bx=bx, by=by, half=half)[1]
        for bn in BNS:
            out = os.path.join(RS.OUTD, 'bd8_%s_%d.txt' % (name, bn))
            os.makedirs(RS.OUTD, exist_ok=True)
            t0 = time.monotonic()
            raw, err = ab.run(exe, c, out, bn)
            rd = time.monotonic() - t0
            if raw is None:
                print('%-30s b%-3d CRASH    %-8s %-6.2f %s' % (name, bn, '-', rd, (err or '')[-120:]))
                bad.append((name, bn, 'CRASH'))
                continue
            ok, msg, det = RS.cmp_gold(raw, c)
            st = RS.parse_all(err)
            print('%-30s b%-3d %-6s %-8s %-6.2f csrok=%s' % (
                name, bn, 'PASS' if ok else 'FAIL', '-' if ok else 'BAD',
                rd, st.get('csrok', '?')))
            if not ok:
                print('     └ %s' % (msg or '')[:200])
                bad.append((name, bn, 'DIFF'))
    print('-' * 122)
    if bad:
        print('结论: FAIL  %s' % bad)
        print('RESULT: FAIL')
    else:
        print('结论: 全部 PASS（该包在 bn∈%s 下语义等价）' % (BNS,))
        print('RESULT: PASS')


if __name__ == '__main__':
    main()
