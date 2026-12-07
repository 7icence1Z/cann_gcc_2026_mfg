import shutil, os, hashlib

src_c3   = 'ops/radius/v2007-c3-anynq'
src_cell = 'ops/radius/v2003-c4c5-xband'
dst      = 'ops/radius/v2008-mega-c3c4c5'

if os.path.exists(dst):
    shutil.rmtree(dst)
shutil.copytree(src_c3, dst)
notes_p = os.path.join(dst, 'NOTES.md')
if os.path.exists(notes_p):
    os.remove(notes_p)

with open(os.path.join(src_c3, 'op_kernel/radius.cpp'), 'r', encoding='utf-8', newline='') as f:
    k_c3 = f.read()
with open(os.path.join(src_cell, 'op_kernel/radius.cpp'), 'r', encoding='utf-8', newline='') as f:
    k_cell = f.read()

m_start = 'template<int DD>\n__aicore__ inline void RadiusCellExactFast('
m_end   = 'template<int DD, bool FP16>\n__aicore__ inline void RadiusCellGroup('

s_cell = k_cell.index(m_start)
e_cell = k_cell.index(m_end, s_cell)
s_c3   = k_c3.index(m_start)
e_c3   = k_c3.index(m_end, s_c3)

print(f'v2003 block: {e_cell - s_cell} B, v2007 block: {e_c3 - s_c3} B')

k_merged = k_c3[:s_c3] + k_cell[s_cell:e_cell] + k_c3[e_c3:]

old_line = '                RadiusCellExactFast<DD>(a,u,epoch,first,nq,used);\n'
new_lines = (
    '                // [v2003/v2008] in-UB 1D x-band query bucketing + GatherMask compaction (fail-closed)\n'
    '                const bool xbOk = (used >= 128) && (nq >= 16) && (nq <= xb::QMAX)\n'
    '                                  && ((hi[0] - lo[0]) > 2.2f * a.r);\n'
    '                if (xbOk) {\n'
    '                    XBSTAT(++g_xbCells);\n'
    '                    RadiusCellXBandExact<DD>(a,u,epoch,first,nq,used,lo[0],hi[0]);\n'
    '                } else {\n'
    '                    RadiusCellExactFast<DD>(a,u,epoch,first,nq,used,\n'
    '                                            u.packed(0),u.packed(1),u.packed(2),u.packed(3),nullptr,0,4);\n'
    '                }\n'
)

cnt = k_merged.count(old_line)
assert cnt == 1, f'expected 1 match for old_line, got {cnt}'
k_merged = k_merged.replace(old_line, new_lines, 1)

assert '\r\n' not in k_merged, 'CRLF detected!'
with open(os.path.join(dst, 'op_kernel/radius.cpp'), 'w', encoding='utf-8', newline='\n') as f:
    f.write(k_merged)

tot = 0
for rel in ['op_kernel/radius.cpp', 'op_host/radius.cpp', 'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']:
    p = os.path.join(dst, rel)
    sz = os.path.getsize(p)
    tot += sz
    h = hashlib.md5(open(p, 'rb').read()).hexdigest()
    print(f'{rel:30s} {sz:8d} B  md5={h}')
print(f'TOTAL 4 files = {tot} B (< 390000: {tot < 390000})')
