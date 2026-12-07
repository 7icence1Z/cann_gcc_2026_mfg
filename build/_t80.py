# -*- coding: utf-8 -*-
"""入臂普查：用 RS 的编译+运行+计数解析，扫 c3/c5 的判题形状，看 csrok/csrno/nbatch。"""
import io, os, sys, zlib
sys.path.insert(0, os.path.join(os.getcwd(), 'build', 'v2202_suite'))
import run_suite as RS          # noqa: E402
ab = RS.ab

PKG = 'v2335-us4-fma'
CASES = [
    # name, n, m, d, k, dtype
    ('c3judge  n17515 m346  k64 f16', 17515, 346, 2, 64, 'f16'),
    ('c3m512   n17515 m512  k64 f16', 17515, 512, 2, 64, 'f16'),
    ('c3m1500  n17515 m1500 k64 f16', 17515, 1500, 2, 64, 'f16'),
    ('c5judge  n61440 m1515 k64 f16 d3', 61440, 1515, 3, 64, 'f16'),
    ('c5judge2 n57344 m1515 k128 f16 d3', 57344, 1515, 3, 128, 'f16'),
    ('c5m6000  n61440 m6000 k64 f16 d3', 61440, 6000, 3, 64, 'f16'),
]

exe, cdt = RS.build_exe(PKG, '_armsweep')
print('编译 OK %.2f s  %s' % (cdt, os.path.basename(exe)))
print('%-36s %-6s %-7s %-8s %-7s %-6s %s' % ('case', 'csrok', 'csrno', 'nbatch', 'nspok', 'poolg', 'vec'))
for (nm, n, m, d, k, dt) in CASES:
    try:
        c = ab.case_of(nm, n, m, d, k, 6.0, ign=False, dtype=dt,
                       seed=(zlib.crc32(nm.encode('utf-8')) & 0xFFFF) + 7,
                       same=False, bx=1, by=1, half=400)[1]
        out = os.path.join(RS.OUTD, '_armsweep_%s.txt' % nm.split()[0])
        raw, err = ab.run(exe, c, out, 40)
        st = RS.parse_all(err)
        ok = 'CRASH' if raw is None else RS.cmp_gold(raw, c)[0]
        print('%-36s %-6d %-7d %-8d %-7d %-6d %-6d  ok=%s'
              % (nm, st.get('csrok', -1), st.get('csrno', -1), st.get('nbatch', -1),
                 st.get('spok', -1), st.get('poolg', -1), st.get('vec', -1), ok))
    except Exception as e:
        print('%-36s EXC %s' % (nm, e))
