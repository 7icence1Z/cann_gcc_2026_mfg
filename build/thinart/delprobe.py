# -*- coding: utf-8 -*-
"""[thinart] 删除探针：把 `RadiusGlobalCSR` 整族（含 RadiusCsr*/RadiusSort*）从 core
里整段切掉，再编一次 µs 实例化，看镜像字节差。
预期：**0 B**（该族在 SMALL_US=1 里从未被实例化）。若不为 0，说明我的可达性判断错了。
"""
import io
import os
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'thinart'))
import probe  # noqa: E402

K = os.path.join(ROOT, 'ops', 'radius', probe.PKG, 'op_kernel', 'radius.cpp')
txt = io.open(K, encoding='utf-8', newline='').read()

START = '// ============ [v2023] `RadiusGlobalCSR`'
END = '// ======== [CORE-END] ========'
i = txt.index(START)
j = txt.index(END)
cut = txt[i:j]
print('切掉源码 %d B / %d 行' % (len(cut.encode('utf-8')), cut.count('\n')))
assert 'RadiusGlobalCSR' in cut and 'RadiusSortGP' in cut and 'RadiusCsrCid' in cut

# probe.build 只从磁盘读 core；先把切好的 core 写一份临时文件，再 monkeypatch extract_core。
TMP = os.path.join(ROOT, 'build', 'thinart', 'out', '_kernel_nocsr.cpp')
io.open(TMP, 'w', encoding='utf-8', newline='\n').write(txt[:i] + txt[j:])
ap = os.path.abspath(TMP)


def build_with(core_path, tag):
    old = probe.ab.SIM.extract_core
    probe.ab.SIM.extract_core = lambda p: old(core_path)
    try:
        return probe.build(tag, True)
    finally:
        probe.ab.SIM.extract_core = old


exe, dt, nmout, sz = build_with(ap, 'us_nocsr')
print('[us_nocsr] %s  compile %.2f s' % (os.path.basename(exe), dt))
print('  ' + sz.strip().splitlines()[-1].strip())


def texts(sz):
    for ln in sz.splitlines()[1:]:
        f = ln.split()
        if len(f) >= 4:
            return int(f[0]), int(f[1]), int(f[2])
    return None


base = texts(io.open(os.path.join(ROOT, 'build', 'thinart', 'out', 'nm_us.txt'), encoding='utf-8').read()
             if False else '')
# 用 size.exe 现量 baseline 可执行文件
bs = subprocess.run(['C:\\mingw64\\bin\\size.exe', os.path.join(ROOT, 'build', 'thinart', 'out', '_us.exe')],
                    capture_output=True, text=True).stdout
b = texts(bs)
c = texts(sz)
print('baseline text/data/bss = %s' % (b,))
print('nocsr    text/data/bss = %s' % (c,))
print('DELTA text = %+d B' % ((c[0] - b[0]) if b and c else 0))
