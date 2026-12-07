import pathlib
b = pathlib.Path(r'build\v414_faith\_v414_run.sh').read_bytes()
lines = b.split(b'\n')
for i in range(12, 25):
    pathlib.Path(r'build\v414_faith\_l%d.bin' % i).write_bytes(lines[i])
    print(i, len(lines[i]), lines[i][:90].decode('utf-8', 'replace'))
