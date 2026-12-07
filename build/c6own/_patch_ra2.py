# -*- coding: utf-8 -*-
import io
p = r'build\c6own\t4_get_census.py'
t = io.open(p, encoding='utf-8').read()

ADD = '''

def main_ra():
    """返回地址归因：Tile4 体内每一次标量访问 -> 函数 + 文件:行号。"""
    exe, cdt = build_exe(PKG, ra=True)
    print('=' * 122)
    print('[t4_get_census --ra] %s   bn=%d   编译 %.1f s（-O1 -g -fno-inline -no-pie）' % (PKG, BN, cdt))
    print('=' * 122)
    name, n, m, d, k, r, dt, ign, same = CASES[0]
    c = ab.case_of(name, n, m, d, k, r, ign=False, dtype=dt,
                   seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                   same=False, bx=1, by=1, half=400)[1]
    out = os.path.join(RS.OUTD, 'ra_%s_%s.txt' % (PKG, name))
    raw, err = ab.run(exe, c, out, BN)
    if raw is None:
        raise SystemExit('CRASH %s' % (err or '')[-300:])
    ok, msg, det = RS.cmp_gold(raw, c)
    print('语义: %s %s' % ('PASS' if ok else 'FAIL ' + msg + ' ' + det))
    pairs = []
    for ln in (err or '').split('\\n'):
        if ln.startswith('RA '):
            _, a, cnt = ln.split()
            pairs.append((int(a, 16), int(cnt)))
    tot = sum(v for _, v in pairs)
    print('返回地址条目 %d，合计 %d 次' % (len(pairs), tot))
    if not pairs:
        raise SystemExit('无 RA 样本')
    import shutil
    a2l = shutil.which('addr2line') or r'C:\\mingw64\\bin\\addr2line.exe'
    args = [a2l, '-f', '-C', '-e', exe] + ['0x%x' % a for a, _ in pairs]
    pr = subprocess.run(args, capture_output=True, text=True, encoding='utf-8', errors='replace')
    lines = [l.strip() for l in (pr.stdout or '').split('\\n')]
    agg = {}
    for i, (a, cnt) in enumerate(pairs):
        fn = lines[2 * i] if 2 * i < len(lines) else '?'
        loc = lines[2 * i + 1] if 2 * i + 1 < len(lines) else '?'
        key = (fn, loc)
        v = agg.get(key, 0)
        agg[key] = v + cnt
    print('')
    print('%-62s %-42s %-10s %-8s' % ('函数', '文件:行', '次数', '占体内'))
    for (fn, loc), v in sorted(agg.items(), key=lambda kv: -kv[1])[:16]:
        print('%-62s %-42s %-10d %6.2f%%' % (fn[:62], loc[-42:], v, 100.0 * v / tot))
'''

old = """

def main():"""
assert t.count(old) == 1
t = t.replace(old, ADD + """

def main():""")

old = """if __name__ == '__main__':
    main()"""
assert t.count(old) == 1
t = t.replace(old, """if __name__ == '__main__':
    if '--ra' in sys.argv:
        main_ra()
    else:
        main()""")
io.open(p, 'w', encoding='utf-8', newline='\n').write(t)
print('appended main_ra')
