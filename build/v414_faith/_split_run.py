import pathlib
b = pathlib.Path(r'build\v414_faith\_v414_run.sh').read_bytes()
lines = b.split(b'\n')
n = len(lines)
print('lines', n)
for i in range(3):
    lo = n * i // 3
    hi = n * (i + 1) // 3
    seg = b'\n'.join(lines[lo:hi])
    pathlib.Path(r'build\v414_faith\_r%d.bin' % i).write_bytes(seg)
    print(i, lo, hi, len(seg))
