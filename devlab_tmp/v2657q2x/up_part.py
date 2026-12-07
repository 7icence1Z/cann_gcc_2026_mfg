import pathlib
import subprocess
import sys

gz = pathlib.Path('devlab_tmp/_up_radius2657.cpp.gz').read_bytes()
CH = 13000
parts = [gz[i:i + CH] for i in range(0, len(gz), CH)]
print('total', len(gz), 'parts', len(parts), [len(p) for p in parts])
out = pathlib.Path('devlab_tmp/_up_parts')
out.mkdir(exist_ok=True)
for i, p in enumerate(parts):
    f = out / ('p%d.bin' % i)
    f.write_bytes(p)
    r = subprocess.run([sys.executable, '-B', 'build/devlab_cli_1206.py', 'put', str(f).replace('\\', '/'),
                        '/workspace/run_9502/up2657.part%d' % i], capture_output=True, text=True)
    print(i, r.returncode, (r.stdout.strip()[:120] + ' | ' + r.stderr.strip()[-200:]))
