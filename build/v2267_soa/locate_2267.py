# -*- coding: utf-8 -*-
"""定位 v2267 c4 快路上的 AV：在**生成的 TU**（build 产物，非冻结文件）里插 fprintf 标记，
重新编译后跑同一 fixture，最后一个打印出来的标记就是崩在哪一段。"""
import io
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, 'build', 'v2202_suite', '_out')
TU = os.path.join(OUT, '_tu_v2267-c4-soa_dB.cpp')

# (名字, 锚点语句, fprintf 的参数片段)
MARKS = [
    ('S0-pool', '                Gather(u.spA, u.ppx, u.pramp.template ReinterpretCast<uint32_t>(), 0u, 2048u);',
     '"MARK S0-pool\\n"'),
    ('S1-qx', '                        Gather(qxT, u.qcb[(uint32_t)q], u.qramp.template ReinterpretCast<uint32_t>(), 0u, w);',
     '"MARK S1-qx q=%d nb=%d w=%u\\n", q, nb, w'),
    ('S2-sub', '                        Sub(u.tmp, pxT, qxT, w);',
     '"MARK S2-sub q=%d nb=%d\\n", q, nb'),
    ('S3-cmp', '                        CompareScalar(u.msk, u.dd, a.r2, CMPMODE::LE, w);',
     '"MARK S3-cmp q=%d nb=%d\\n", q, nb'),
    ('S4-gmsk', '                            GatherMask(ddI[(uint32_t)(tq * 256)], u.ppj.template ReinterpretCast<int32_t>(),',
     '"MARK S4-gmsk tq=%d al=%u\\n", tq, al'),
    ('S5-cast', '                        Cast(tmpI, u.dd, RoundMode::CAST_NONE, w);',
     '"MARK S5-cast q=%d\\n", q'),
    ('S6-gath', '                        Gather(u.row32, tmpI, u.pcast.template ReinterpretCast<uint32_t>(), 0u,',
     '"MARK S6-gath q=%d\\n", q'),
    ('S7-i64', '                        Cast(u.row64(), u.row32, RoundMode::CAST_NONE, (uint32_t)(nb * 64));',
     '"MARK S7-i64 q=%d\\n", q'),
    ('S8-dc', '                            DataCopyPad(gO1[(uint32_t)(qi * kk)], u.row64()[(uint32_t)(tq * 64)],',
     '"MARK S8-dc qi=%lld cnt=%d\\n", (long long)qi, cnt'),
]


def main():
    t = io.open(TU, encoding='utf-8', newline='').read()
    assert '\r' not in t
    for name, anchor, spec in MARKS:
        n = t.count(anchor)
        assert n == 1, (name, n)
        stmt = ('{ static long _mc = 0; if (_mc++ < 6) { fprintf(stderr, ' + spec +
                '); fflush(stderr); } }\n')
        t = t.replace(anchor, stmt + anchor)
    p2 = os.path.join(OUT, '_tu_diag2267.cpp')
    io.open(p2, 'w', encoding='utf-8', newline='\n').write(t)
    exe = os.path.join(OUT, '_diag2267.exe')
    cmd = [r'C:\mingw64\bin\g++.exe', '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, p2]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
    print('compile rc=%d' % r.returncode)
    if r.returncode != 0:
        print((r.stderr or '')[:2500])
        return 1
    case = os.path.join(ROOT, 'build', 'v2267_soa', '_case_manual.txt')
    p = subprocess.run([exe, case, os.path.join(ROOT, 'build', 'v2267_soa', '_diag_out.txt'),
                        '1', '40', '0', '0', '0'], capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    print('run rc=%d' % p.returncode)
    lines = [ln for ln in (p.stderr or '').split('\n') if ln.startswith('MARK')]
    print('marks: %d' % len(lines))
    for ln in lines[-20:]:
        print('  ' + ln)
    other = [ln for ln in (p.stderr or '').split('\n') if ln and not ln.startswith('MARK')]
    print('other stderr tail:', ' | '.join(other[-4:])[:600])
    return 0


if __name__ == '__main__':
    sys.exit(main())
