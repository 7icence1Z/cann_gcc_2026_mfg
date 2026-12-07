# -*- coding: utf-8 -*-
"""给 build/v2271_gate.py 注入 V2271_DBG 调试打印（本机脚手架，一次性）。"""
import io

P = r'build\v2271_gate.py'
s = io.open(P, encoding='utf-8', newline='').read()
if 'V2271_DBG' in s:
    print('already injected')
    raise SystemExit(0)

OLD = '    core = ab.SIM.extract_core(KERNEL)\n'
NEW = OLD + '''    if os.environ.get('V2271_DBG') == '1':
        _anc = '                int32_t c = (int32_t)rc;'
        assert _anc in core, _anc
        _ins = (
            '                if (a.bid == 0 && t == 0) {\\n'
            '                    std::fprintf(stderr, "[dbg] st=%d rc=%d al=%d len=%d mkw0=%08x dd=",\\n'
            '                        (int)st, (int)rc, (int)al, (int)len,'
            ' (unsigned)RadiusMutable(mkv).GetValue(0));\\n'
            '                    for (int z = 0; z < 8; ++z) {'
            ' std::fprintf(stderr, " %g", (double)(float)RadiusMutable(dd).GetValue((uint32_t)z)); }\\n'
            '                    std::fprintf(stderr, " sel=");\\n'
            '                    for (int z = 0; z < 8; ++z) {'
            ' std::fprintf(stderr, " %g", (double)(float)RadiusMutable(sel).GetValue((uint32_t)z)); }\\n'
            '                    std::fprintf(stderr, "\\\\n");\\n'
            '                }\\n')
        core = core.replace(_anc, _ins + _anc)
'''
assert s.count(OLD) == 1
io.open(P, 'w', encoding='utf-8', newline='\n').write(s.replace(OLD, NEW))
print('injected V2271_DBG')
