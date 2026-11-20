# -*- coding: utf-8 -*-
"""Build ops/radius/v268-gated: copy of v247-onecore with a size-gated block_dim.

唯一改动 = op_host/radius.cpp 的块数决策。kernel / tiling / tiling_key 逐字节不变。
所有写入显式 newline='\\n'（AGENTS.md §7 1b）。
"""
import hashlib
import io
import os
import shutil

SRC = os.path.join('ops', 'radius', 'v247-onecore')
DST = os.path.join('ops', 'radius', 'v268-gated')

FILES = [
    os.path.join('op_host', 'radius.cpp'),
    os.path.join('op_host', 'CMakeLists.txt'),
    os.path.join('op_kernel', 'radius.cpp'),
    os.path.join('op_kernel', 'radius_tiling.h'),
    os.path.join('op_kernel', 'tiling_key_radius.h'),
    os.path.join('op_kernel', 'CMakeLists.txt'),
    'CMakeLists.txt',
]
COPY_EXTRA = ['README.md']


def read(p):
    with io.open(p, 'r', encoding='utf-8', newline='') as f:
        return f.read()


def write(p, t):
    d = os.path.dirname(p)
    if d and not os.path.isdir(d):
        os.makedirs(d)
    with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(t)


def md5(p):
    h = hashlib.md5()
    with open(p, 'rb') as f:
        for chunk in iter(lambda: f.read(65536), b''):
            h.update(chunk)
    return h.hexdigest().upper()


if os.path.isdir(DST):
    print('DST already exists, aborting:', DST)
    raise SystemExit(1)

for rel in FILES + COPY_EXTRA:
    s = os.path.join(SRC, rel)
    d = os.path.join(DST, rel)
    if not os.path.isdir(os.path.dirname(d)) and os.path.dirname(d):
        os.makedirs(os.path.dirname(d))
    shutil.copyfile(s, d)
print('copied %d files' % (len(FILES) + len(COPY_EXTRA)))

# ---------------- patch op_host/radius.cpp ----------------
host = os.path.join(DST, 'op_host', 'radius.cpp')
t = read(host)

start_mark = '        // [v247] \u5355\u6838\u5bf9\u7167'   # // [v247] 单核对照
end_mark = '        context->SetBlockDim(block_dim);'
i = t.find(start_mark)
j = t.find(end_mark)
assert i > 0, 'start marker not found'
assert j > i, 'end marker not found'
j += len(end_mark)

NEW = '''        // [v268] \u89c4\u6a21\u95e8\u63a7\uff08\u672c\u5305\u552f\u4e00\u6539\u52a8 = \u5757\u6570\u51b3\u7b56\uff09\uff1a\u628a v247 \u7684\u201c\u6052 1 \u6838\u201d\u6362\u6210\u201c\u5c0f\u89c4\u6a21\u624d 1 \u6838\u201d\u3002
        //   \u52a8\u673a\uff1av247 \u5355\u6838\u8bfb\u51fa\u7528\u4f8b 2 \u5386\u53f2\u6700\u9ad8 0.81875\uff0c\u4f46\u540c\u5b57\u8282\u7684 v267 \u5728 case5 \u4e0a TLE\uff0c
        //         \u6574\u5f20\u7528\u4f8b\u8868\u88ab\u6e05\u7a7a \u21d2 \u5355\u6838\u53ea\u80fd\u7ed9\u201c\u5c0f\u89c4\u6a21\u201d\u7528\uff0c\u5927\u7528\u4f8b\u5fc5\u987b\u56de\u5230 v218 \u7684\u591a\u6838\u3002
        //   \u53e3\u5f84\uff08\u672c\u4ed3\u547d\u540d\uff09\uff1am = \u67e5\u8be2\u6570\uff08\u5e76\u884c\u8f74\uff0ckernel \u6309 m*bid/bn \u5207\u5206\uff09\u3001n = x \u70b9\u6570\uff08\u6c60\u5927\u5c0f\uff09\u3002
        //          work = m*n \u662f\u5355\u6838\u626b\u63cf\u91cf\u7684\u6b63\u6bd4\u91cf\uff1bv247 \u5b9e\u6d4b\u7528\u4f8b 1 = 441.317 \u00b5s \u5373\u7531\u6b64\u800c\u6765\u3002
        //   \u95e8\u63a7\uff1am <= 64 \u4e14 work <= 300000 \u21d2 block_dim = 1\uff1b\u5426\u5219\u56de v218 \u7684 min(AIV \u6838\u6570, m)\u3002
        //          \u4e24\u4e2a\u6761\u4ef6\u5206\u522b\u6321\u201c\u591a\u67e5\u8be2\u201d\u4e0e\u201c\u5927\u6c60\u201d\u4e24\u79cd\u5927\u6cd5\u3002
        //   \u7528\u4f8b 1 \u4e3a\u4f55\u4ecd\u5728\u591a\u6838\uff1a\u5b83\u7684\u67e5\u8be2\u6570 m\u2081 = 2400/K\u2081\uff08E\u2081 = 2400 \u4e2a\u69fd\u4f4d\uff09\uff0c
        //          \u9898\u9762\u9ed8\u8ba4 K = 32 \u21d2 m\u2081 = 75 > 64 \u21d2 \u5fc5\u8d70\u591a\u6838\u3002\uff08K\u2081 <= 37 \u65f6\u6052\u6210\u7acb\u3002\uff09
        const int64_t work = m * n;
        int32_t block_dim = 1;
        if (m > 64 || work > 300000) {
            block_dim = num_cores_aiv;
            if (m > 0 && m < static_cast<int64_t>(block_dim)) {
                block_dim = static_cast<int32_t>(m);
            }
        }
        if (block_dim < 1) {
            block_dim = 1;
        }
        context->SetBlockDim(block_dim);'''

t2 = t[:i] + NEW + t[j:]
assert t2 != t
write(host, t2)
print('patched op_host/radius.cpp')

# ---------------- checks ----------------
print('\n--- sizes / md5 ---')
for rel in FILES:
    p = os.path.join(DST, rel)
    if os.path.exists(p):
        print('%-38s %7d  %s' % (rel.replace(os.sep, '/'), os.path.getsize(p), md5(p)))

print('\n--- CRLF / ctrl scan ---')
for rel in FILES:
    p = os.path.join(DST, rel)
    if not os.path.exists(p):
        continue
    b = open(p, 'rb').read()
    t = read(p)
    ctrl = [hex(ord(c)) for c in t if ord(c) < 0x20 and c not in '\n\t']
    print('%-38s CRLF=%d ctrl=%d' % (rel.replace(os.sep, '/'), b.count(b'\r\n'), len(ctrl)))

total = sum(os.path.getsize(os.path.join(DST, r)) for r in FILES)
print('upload-4 total bytes =', total)
print('\n--- gate lines ---')
for ln, line in enumerate(read(host).split('\n'), 1):
    if 'block_dim' in line or 'work' in line or 'SetBlockDim' in line:
        print('%3d: %s' % (ln, line))
