"""build/_v1810_patch_acct.py —— 给 build/v1800_c4acct.py 增补 GatherMask lane 计数（幂等）。

只改 build/ 下我自己的普查脚本；ops/ 一个字节不写。
用法：python -X utf8 -B build/_v1810_patch_acct.py
"""
import pathlib

P = pathlib.Path('build/v1800_c4acct.py')
s = P.read_text(encoding='utf-8')
n0 = len(s)

# ---- 1) 全局计数 ----
if 'g_gm_lanes' not in s:
    s = s.replace('static long long g_hitpads = 0;',
                  'static long long g_hitpads = 0;\n'
                  'static long long g_gm_lanes = 0, g_gml[4];', 1)

# ---- 2) 打印 ----
old_d = ('        fprintf(stderr, "ACCTD gath_lanes=%lld dc_bytes=%lld dcpad_bytes=%lld hitpads=%lld\\n",\n'
         '                g_gath_lanes, g_dc_bytes, g_dcpad_bytes, g_hitpads);')
new_d = ('        fprintf(stderr, "ACCTD gath_lanes=%lld dc_bytes=%lld dcpad_bytes=%lld hitpads=%lld gm_lanes=%lld\\n",\n'
         '                g_gath_lanes, g_dc_bytes, g_dcpad_bytes, g_hitpads, g_gm_lanes);')
if old_d in s:
    s = s.replace(old_d, new_d, 1)

old_s = ('            fprintf(stderr, "ACCTD%d gathl=%lld dcb=%lld dcpadb=%lld\\n", s, g_gathl[s], g_dcb[s], g_dcpadb[s]);')
new_s = ('            fprintf(stderr, "ACCTD%d gathl=%lld dcb=%lld dcpadb=%lld gml=%lld\\n", s, g_gathl[s], g_dcb[s], g_dcpadb[s], g_gml[s]);')
if old_s in s:
    s = s.replace(old_s, new_s, 1)

# ---- 3) 五个 GatherMask 调用点插 lane 计数 ----
SITES = [
    ('        GatherMask(u.hits, u.stride.ReinterpretCast<int32_t>(), words, true, (uint32_t)len, {1,1,0,0}, count);',
     'g_gm_lanes += len; ++g_gml[g_stage];',
     'rows'),
    ('            GatherMask(u.dist.ReinterpretCast<int32_t>(),u.work.ReinterpretCast<int32_t>(),',
     'g_gm_lanes += len; ++g_gml[g_stage];',
     'group-probe'),
    ('                GatherMask(dest,u.plane(d).ReinterpretCast<int32_t>(),mask,true,(uint32_t)len,{1,1,0,0},count);',
     'g_gm_lanes += len; ++g_gml[g_stage];',
     'group-compact'),
    ('            GatherMask(u.packed(3)[used].ReinterpretCast<int32_t>(),u.work.ReinterpretCast<int32_t>(),',
     'g_gm_lanes += len; ++g_gml[g_stage];',
     'group-id'),
    ('            GatherMask(u.hits, u.packed(3).ReinterpretCast<int32_t>(), u.mask.ReinterpretCast<uint32_t>(),',
     'g_gm_lanes += used; ++g_gml[g_stage];',
     'exact'),
]

anchor_tail = ("    core = ins_before(core, '            for (int h = 0; h < hitCnt; ++h) {', "
               "' g_hitpads += hitCnt;\\n')")
assert anchor_tail in s, 'instrument_core 的锚点丢了'

if 'g_gml[g_stage]' not in s:
    add = [anchor_tail]
    for a, ins, tag in SITES:
        lit = a.replace('\\', '\\\\').replace('"', '\\"')
        add.append('    # [v1810 增补] GatherMask lane：%s' % tag)
        add.append('    core = ins_before(core, "%s",\n                      \' %s\\n\')' % (lit, ins))
    s = s.replace(anchor_tail, '\n'.join(add), 1)

# ---- 4) 解析 + 输出 ----
if "'gm_lanes'" not in s:
    old_p = ("    print('  CellLoad 次数/车道: Rows=%d/%d  Group=%d/%d'\n"
             "          % (d['stage1'][23], d['stage1'][24], d['stage2'][23], d['stage2'][24]))")
    new_p = old_p + ("\n    print('  GatherMask lane=%d (每查询 %.1f)  调用 Rows=%d Group=%d Exact=%d'\n"
                     "          % (d['gm_lanes'], d['gm_lanes'] / float(m),\n"
                     "             d['d1_gml'], d['d2_gml'], d['d3_gml']))")
    assert old_p in s, '打印锚点丢了'
    s = s.replace(old_p, new_p, 1)

P.write_text(s, encoding='utf-8', newline='\n')
print('patched: %d -> %d bytes;  gm_lanes annotated=%s' % (n0, len(s), 'g_gml[g_stage]' in s))
