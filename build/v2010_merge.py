import shutil, os, hashlib

src_base = 'ops/radius/v2009-us4-cells-tb'
src_c3   = 'ops/radius/v2007-c3-anynq'
dst      = 'ops/radius/v2010-all8-unblock'

if os.path.exists(dst):
    shutil.rmtree(dst)
shutil.copytree(src_base, dst)
notes_p = os.path.join(dst, 'NOTES.md')
if os.path.exists(notes_p):
    os.remove(notes_p)

with open(os.path.join(src_base, 'op_kernel/radius.cpp'), 'r', encoding='utf-8', newline='') as f:
    k_base = f.read()
with open(os.path.join(src_c3, 'op_kernel/radius.cpp'), 'r', encoding='utf-8', newline='') as f:
    k_c3 = f.read()

# 1. Extract RadiusC3Tile4 block from v2007
m_start = '// ===================== [v2007'
m_end   = '#endif  // RADIUS_HAVE_VEC'
i0 = k_c3.index(m_start)
i1 = k_c3.index(m_end, i0)
c3_block = k_c3[i0:i1]

# 2. Apply the 1-line critical fix from diag-c3-73us: remove `|| a.probe`!
old_gate = '        if (a.seg || a.ignSame || a.probe) { return false; }\n'
new_gate = '        // [v2010] Fix: removed `|| a.probe` (probe is a dead switch when !seg, L472; was blocking c3 100%!)\n        if (a.seg || a.ignSame) { return false; }\n'
assert old_gate in c3_block, 'old_gate not found in c3_block'
c3_block = c3_block.replace(old_gate, new_gate, 1)

# 3. Insert c3_block right before '#endif  // RADIUS_HAVE_VEC\n\n// 一个核负责的查询区间'
anchor = '#endif  // RADIUS_HAVE_VEC\n\n// 一个核负责的查询区间'
assert anchor in k_base, 'anchor not found in k_base'
k_merged = k_base.replace(anchor, c3_block + anchor, 1)

# 4. Insert the 2 RadiusC3Tile4 call sites right before RadiusGridScan
old_f32 = '            if (RadiusGridScan<DD, false>(a, qs0, qs1, a0, b0, a1, b1)) { return; }\n'
new_f32 = '            // [v2010] c3 T=4 query-tile arm (probe gate removed, any nq/kk>=8)\n            if (RadiusC3Tile4<DD, false>(a, qs0, qs1, a0, b0, a1, b1)) { return; }\n            if (RadiusGridScan<DD, false>(a, qs0, qs1, a0, b0, a1, b1)) { return; }\n'
assert k_merged.count(old_f32) == 1
k_merged = k_merged.replace(old_f32, new_f32, 1)

old_f16 = '            if (RadiusGridScan<DD, true>(a, qs0, qs1, a0, b0, a1, b1)) { return; }\n'
new_f16 = '            // [v2010] c3 T=4 query-tile arm (probe gate removed, any nq/kk>=8)\n            if (RadiusC3Tile4<DD, true>(a, qs0, qs1, a0, b0, a1, b1)) { return; }\n            if (RadiusGridScan<DD, true>(a, qs0, qs1, a0, b0, a1, b1)) { return; }\n'
assert k_merged.count(old_f16) == 1
k_merged = k_merged.replace(old_f16, new_f16, 1)

assert '\r\n' not in k_merged, 'CRLF detected!'
out_path = os.path.join(dst, 'op_kernel/radius.cpp')
with open(out_path, 'w', encoding='utf-8', newline='\n') as f:
    f.write(k_merged)

tot = 0
for rel in ['op_kernel/radius.cpp', 'op_host/radius.cpp', 'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']:
    p = os.path.join(dst, rel)
    sz = os.path.getsize(p)
    tot += sz
    h = hashlib.md5(open(p, 'rb').read()).hexdigest()
    print(f'{rel:30s} {sz:8d} B  md5={h}')
print(f'TOTAL 4 files = {tot} B (< 390000: {tot < 390000})')
