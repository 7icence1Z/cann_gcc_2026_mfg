"""Rebuild ops/radius/v200-pystart on base v115 (NOT v198).

v200 = the empty cell of the 2x2 (output frame) x (scan start) matrix:
  row1 stays global j  +  scan start becomes ptr_y[b]  (clamped to n).
Only two physical lines change relative to v115:
    xb = a.px[b];                                   ->  xb = a.py[b];
                                                     +  if (xb > a.n) { xb = a.n; }
Every one of the five `o1[slot + cnt] = j ...` writes stays global.

Writes LF only (Path.write_text defaults to os.linesep = CRLF on Windows, which
is what bit us on the first v198 build -- see AGENTS.md 7.1b).
"""
import hashlib
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / 'ops' / 'radius' / 'v115-suffixlocal'
DST = ROOT / 'ops' / 'radius' / 'v200-pystart'

FILES = ['op_host/radius.cpp', 'op_host/CMakeLists.txt',
         'op_kernel/radius.cpp', 'op_kernel/radius_tiling.h',
         'op_kernel/tiling_key_radius.h', 'op_kernel/CMakeLists.txt',
         'CMakeLists.txt', 'README.md']

OLD = '                xb = a.px[b];\n'
NEW = ('                xb = a.py[b];        // [v200] 起点 = 查询批起点 py[b]\n'
       '                if (xb > a.n) { xb = a.n; }\n')


def md5(p):
    return hashlib.md5(p.read_bytes()).hexdigest()


def main():
    for rel in FILES:
        (DST / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(SRC / rel, DST / rel)

    p = DST / 'op_kernel' / 'radius.cpp'
    text = (SRC / 'op_kernel' / 'radius.cpp').read_bytes().decode('utf-8')
    assert text.count(OLD) == 1, f'anchor found {text.count(OLD)} times'
    assert 'xb = a.py[b];' not in text, 'v115 already starts at py?'
    text = text.replace(OLD, NEW)
    with open(p, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(text)

    for rel in FILES:
        f = DST / rel
        raw = f.read_bytes()
        print(f'{rel:34s} {len(raw):7d} B  crlf={raw.count(b"\r\n"):3d}  '
              f'md5={md5(f)}')
    k = DST / 'op_kernel' / 'radius.cpp'
    print(f'\nkernel: {md5(SRC / "op_kernel/radius.cpp")} (v115) -> {md5(k)}')


if __name__ == '__main__':
    main()
