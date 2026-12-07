import io
p='build/_v2032_build.py'
t=io.open(p,encoding='utf-8',newline='').read()
old="__aicore__ inline void RadiusSortTabs(const LocalTensor<int32_t> &sramp,\n                                      const LocalTensor<int32_t> &off8) {"
new="__aicore__ inline void RadiusSortTabs(LocalTensor<int32_t> &sramp,\n                                      LocalTensor<int32_t> &off8) {"
assert t.count(old)==1
io.open(p,'w',encoding='utf-8',newline='\n').write(t.replace(old,new))
p2='build/_v2032_test.py'
t=io.open(p2,encoding='utf-8',newline='').read()
old="    '}\\n' + _sb + '\\n}\\n')"
new=("    '}\\n'\n"
     "    '// [v2032] 补齐本包用到的两条整↔浮 `Cast`（shim2dt 只有 half↔float，逐字抄 v1932 尾段）\\n'\n"
     "    'inline void Cast(LocalTensor<float> dst, const LocalTensor<int32_t> &src, RoundMode rm, int32_t count) {\\n'\n"
     "    '    ++g_n_vec; (void)rm;\\n'\n"
     "    '    for (int32_t i = 0; i < count; ++i) { dst.p[i] = (float)src.p[i]; }\\n'\n"
     "    '}\\n'\n"
     "    'inline void Cast(LocalTensor<int32_t> dst, const LocalTensor<float> &src, RoundMode rm, int32_t count) {\\n'\n"
     "    '    ++g_n_vec;\\n'\n"
     "    '    for (int32_t i = 0; i < count; ++i) {\\n'\n"
     "    '        const float v = src.p[i];\\n'\n"
     "    '        if (rm == RoundMode::CAST_FLOOR)     { dst.p[i] = (int32_t)std::floor(v); }\\n'\n"
     "    '        else if (rm == RoundMode::CAST_CEIL) { dst.p[i] = (int32_t)std::ceil(v); }\\n'\n"
     "    '        else if (rm == RoundMode::CAST_RINT) { dst.p[i] = (int32_t)std::nearbyint(v); }\\n'\n"
     "    '        else                                 { dst.p[i] = (int32_t)v; }\\n'\n"
     "    '    }\\n'\n"
     "    '}\\n' + _sb + '\\n}\\n')")
assert t.count(old)==1
io.open(p2,'w',encoding='utf-8',newline='\n').write(t.replace(old,new))
print('patched')
