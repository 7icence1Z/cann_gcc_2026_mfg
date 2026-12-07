import shutil
from pathlib import Path

src = Path('ops/radius/v1989-gmask-all8')
dst = Path('ops/radius/v1992-all8-gmask-nc80')
if dst.exists():
    shutil.rmtree(dst)
shutil.copytree(src, dst)

kpath = dst / 'op_kernel/radius.cpp'
s = kpath.read_text(encoding='utf-8')

# Apply the 2 exact lines from v1991-c5-nc80:
# 1) nc = 80 for c5
old_nc = '    const int nc = (a.n > 32768) ? 40 : 80;'
new_nc = '    const int nc = 80;'
assert s.count(old_nc) == 1
s = s.replace(old_nc, new_nc, 1)

# 2) canB allows DD==3 when Tb>=3 (al<=1365)
old_canb = '    const bool canB = (DD == 2) && (used > 0) && (al > 0) && (Tb >= 2) && (nq >= Tb);'
new_canb = '    const bool canB = ((DD == 2 && Tb >= 2) || (DD == 3 && Tb >= 3)) && (used > 0) && (al > 0) && (nq >= Tb);'
assert s.count(old_canb) == 1
s = s.replace(old_canb, new_canb, 1)

kpath.write_bytes(s.replace('\r\n', '\n').encode('utf-8'))
(dst / 'NOTES.md').write_bytes(
    '# v1992-all8-gmask-nc80\n\n'
    '- Base: `ops/radius/v1989-gmask-all8` (v1987 36.28 record + all-8 GatherMask deinterleave + dead ixs removed in SmallDirect)\n'
    '- Merged: `ops/radius/v1991-c5-nc80` (2 exact lines: `nc=80` + `DD==3 && Tb>=3` batching in `RadiusCellExactFast`)\n'
    '- sid = 未发\n'.encode('utf-8')
)
print('Wrote v1992-all8-gmask-nc80:', len(s), 'CRLF:', s.count('\r\n'))
