import shutil
from pathlib import Path

src = Path('ops/radius/v1998-us4-bd12-batch')
dst = Path('ops/radius/v1999-us4-bd20-batch')
if dst.exists():
    shutil.rmtree(dst)
shutil.copytree(src, dst)

# Restore op_host/radius.cpp to exact v1996 (cap = 20)
shutil.copyfile('ops/radius/v1996-all8-d2gmask/op_host/radius.cpp', dst / 'op_host/radius.cpp')

(dst / 'NOTES.md').write_bytes(
    '# v1999-us4-bd20-batch\n\n'
    '- Base: `ops/radius/v1998-us4-bd12-batch` with `op_host/radius.cpp` restored to `v1996-all8-d2gmask` (`cap = 20`).\n'
    '- Isolates pure `Tb=4` batched distance + batch CompareScalar + whole-core wide magic chain in `RadiusSmallDirect` at `blockDim=20` (1 single batch covers all 4 queries/core on c1/c7!).\n'
    '- Also retains v1996 c6=261.9us (Tb=4 512-tier) and c3=73.0us (D=2 GatherMask).\n'
    '- sid = 未发\n'.encode('utf-8')
)
print('Created ops/radius/v1999-us4-bd20-batch')
