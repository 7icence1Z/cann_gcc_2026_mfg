import io
p='build/_v2032_build.py'
t=io.open(p,encoding='utf-8',newline='').read()
old="                    spCal = RadiusSortCalib(u, spPbase);"
new="                    spCal = RadiusSortCalib(u, spPbase, u.cMy);"
assert t.count(old)==1, t.count(old)
io.open(p,'w',encoding='utf-8',newline='\n').write(t.replace(old,new))
p2='build/_v2032_test.py'
t=io.open(p2,encoding='utf-8',newline='').read()
lines=["    'inline void Cast(LocalTensor<int32_t> dst, const LocalTensor<float> &src, RoundMode rm, int32_t count) {',",
"    '    ++g_n_vec;',",
"    '    for (int32_t i = 0; i < count; ++i) {',",
"    '        const float v = src.p[i];',",
"    '        if (rm == RoundMode::CAST_FLOOR)     { dst.p[i] = (int32_t)std::floor(v); }',",
"    '        else if (rm == RoundMode::CAST_CEIL) { dst.p[i] = (int32_t)std::ceil(v); }',",
"    '        else if (rm == RoundMode::CAST_RINT) { dst.p[i] = (int32_t)std::nearbyint(v); }',",
"    '        else                                 { dst.p[i] = (int32_t)v; }',",
"    '    }',",
"    '}',"]
blk='\n'.join(lines)+'\n'
assert t.count(blk)==1, t.count(blk)
t=t.replace(blk,'')
t=t.replace("'// [v2032] 补齐本包用到的两条整↔浮 `Cast`（shim2dt 只有 half↔float 两条；逐字抄 v1932 尾段）',",
            "'// [v2032] 补一条 `Cast(float←int32)`（shim2dt 只有 half↔float；逐字抄 v1932 尾段）',")
io.open(p2,'w',encoding='utf-8',newline='\n').write(t)
print('ok')
