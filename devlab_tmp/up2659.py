# -*- coding: utf-8 -*-
"""Stage v2659-qtail: tar.gz the 4 sources, split into <=13 KB parts, upload, print assembly cmd.

Usage:  python -B devlab_tmp/up2659.py stage   (local tar+split only)
        python -B devlab_tmp/up2659.py upload  (upload parts to /workspace/run_9502/up2659/)
"""
import base64
import importlib.util
import io
import pathlib
import sys
import tarfile

PKG = pathlib.Path('devlab_tmp/v2659-qtail')
FILES = ['op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h',
         'op_host/radius.cpp', 'op_kernel/radius.cpp']
PARTS = pathlib.Path('devlab_tmp/_up2659_parts')
TGZ = pathlib.Path('devlab_tmp/_up2659.tgz')
CHUNK = 13000


def stage():
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode='w:gz', compresslevel=9) as tf:
        for f in FILES:
            p = PKG / f
            ti = tarfile.TarInfo(f)
            data = p.read_bytes()
            ti.size = len(data)
            ti.mtime = 0
            tf.addfile(ti, io.BytesIO(data))
    blob = buf.getvalue()
    TGZ.write_bytes(blob)
    print('tgz bytes', len(blob))
    PARTS.mkdir(parents=True, exist_ok=True)
    for old in PARTS.glob('p*.bin'):
        old.unlink()
    n = 0
    for i in range(0, len(blob), CHUNK):
        (PARTS / ('p%d.bin' % n)).write_bytes(blob[i:i + CHUNK])
        n += 1
    print('parts', n, 'chunk', CHUNK)


def upload():
    spec = importlib.util.spec_from_file_location('cli', 'build/devlab_cli_1206.py')
    cli = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cli)
    parts = sorted(PARTS.glob('p*.bin'), key=lambda p: int(p.stem[1:]))
    for p in parts:
        raw = p.read_bytes()
        res = cli.call('/put', 'POST', {'path': '/workspace/run_9502/up2659/' + p.name,
                                        'b64': base64.b64encode(raw).decode('ascii')})
        print(p.name, len(raw), str(res)[:80], flush=True)


if __name__ == '__main__':
    if 'stage' in sys.argv:
        stage()
    if 'upload' in sys.argv:
        upload()
