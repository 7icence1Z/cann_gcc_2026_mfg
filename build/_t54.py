# -*- coding: utf-8 -*-
import io, hashlib

P = r"build\laneprobe.py"
raw = io.open(P, "rb").read()
t = raw.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
print("was CRLF=%d, normalized len=%d" % (raw.count(b"\r\n"), len(t)))
head, sep, _ = t.partition("def main():")
assert sep, "no main"
NEW = u'''def main():
    sb, st = patch_shim()
    exe = build_exe(PKG, sb, st)
    print('%-28s %-4s %14s %10s %8s %9s %10s' %
          ('case', 'ok', 'lane', 'vec', 'lane/vec', 'lane/n', 'lane/(q*n)'))
    for (nm, n, m, d, k, r, dt, ign, same, us) in CASES:
        c = ab.case_of(nm, n, m, d, k, r, ign=bool(ign), dtype=dt,
                       seed=(zlib.crc32(nm.encode('utf-8')) & 0xFFFF) + 7,
                       same=same, bx=1, by=1, half=400)[1]
        out = os.path.join(RS.OUTD, 'lane_%s.txt' % nm)
        raw2, err = ab.run(exe, c, out, BN)
        if raw2 is None:
            print('%-28s CRASH %s' % (nm, (err or '')[-160:]))
            continue
        ok, msg, det = RS.cmp_gold(raw2, c)
        lane = vec = -1
        for ln in (err or '').split('\\n'):
            if ln.startswith('LANE '):
                for it in ln[5:].split():
                    kv = it.split('=', 1)
                    if kv[0] == 'total':
                        lane = int(kv[1])
                    elif kv[0] == 'vec':
                        vec = int(kv[1])
        pa = RS.parse_all(err)
        print('%-28s %-4s %14d %10d %8.1f %9.2f %10.4f' %
              (nm, 'PASS' if ok else 'FAIL', lane, vec,
               (lane / float(vec) if vec > 0 else -1),
               (lane / float(n) if n else -1),
               (lane / float(m * n) if m and n else -1)))
        print('    [LOCAL COUNT] csrok=%s csrno=%s nbatch=%s poolg=%s spok=%s dc=%s gmsk=%s'
              % (pa.get('csrok'), pa.get('csrno'), pa.get('nbatch'), pa.get('poolg'),
                 pa.get('spok'), pa.get('dc'), pa.get('gmsk')))
        if lane > 0:
            cyc = us * 1800.0
            print('    => lane*0.156 = %.0f cycle ; 该格实测 %.0f cycle/核 (%.1f us) => 向量占 %.1f%%'
                  % (lane * 0.156, cyc, us, 100.0 * lane * 0.156 / cyc))
        if not ok:
            print('    DIFF %s %s' % (msg, det))


if __name__ == '__main__':
    main()
'''
t = head + NEW
io.open(P, "w", encoding="utf-8", newline="\n").write(t)
b = io.open(P, "rb").read()
assert b.count(b"\r") == 0
print("laneprobe.py bytes=%d lines=%d md5=%s" % (len(b), b.decode('utf-8').count("\n"), hashlib.md5(b).hexdigest()))
