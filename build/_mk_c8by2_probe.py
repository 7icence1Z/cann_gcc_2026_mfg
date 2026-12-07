# -*- coding: utf-8 -*-
"""修 build/c8by2_count_check.py 的探针块（第一版把 seam 锚点找在 core 里，实际在 tail）。
新脚本，非门禁；只改仪器，不改 kernel。"""
import io

p = 'build/c8by2_count_check.py'
t = io.open(p, encoding='utf-8', newline='').read()

A = '# ---- 调用探针'
Bb = "PROBE_HOOKS = '// (call probes injected into core text)\\n'"
i = t.index(A)
j = t.index(Bb) + len(Bb)

new = r'''# ---- 调用探针：seam 在 tail（全局入口的薄路径），接缝调用在 core（RadiusRunRange）----
_c1 = 'bool hit = false;'
_c2 = '                    if (hit) {\n#ifdef RADIUS_PROBE'
_c3 = 'if (RadiusSmallDirect<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }'
assert tail.count(_c1) == 1, 'c1'
assert tail.count(_c2) == 1, 'c2'
assert core.count(_c3) == 1, 'c3'
_probe1 = ('bool hit = false;\n'
           '                    printf("CALL seam bid=%lld bn=%lld q0=%lld q1=%lld fm=%lld nq=%lld by=%lld\\n",\n'
           '                           (long long)bid, (long long)bn, (long long)q0, (long long)q1,\n'
           '                           (long long)fm, (long long)nq, (long long)tvBy);')
_probe2 = ('                    { printf("CALLR seam bid=%lld hit=%d\\n", (long long)bid, (int)hit); }\n'
           '                    if (hit) {\n#ifdef RADIUS_PROBE')
_probe3 = ('{ const bool _rr = RadiusSmallDirect<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1);'
           ' printf("CALL rr bid=%lld qs0=%lld qs1=%lld nq=%lld r=%d\\n",'
           ' (long long)GetBlockIdx(), (long long)qs0, (long long)qs1,'
           ' (long long)(qs1 - qs0), (int)_rr);'
           ' if (_rr) { return; } }')
tail = tail.replace(_c1, _probe1).replace(_c2, _probe2)
core = core.replace(_c3, _probe3)
PROBE_HOOKS = '// (call probes injected into core/tail text)\n'
assert 'CALL seam' in tail and 'CALL rr' in core, 'inject'
'''
t = t[:i] + new + t[j:]
io.open(p, 'w', encoding='utf-8', newline='\n').write(t)
print('fixed probe block, bytes=%d' % len(t))
