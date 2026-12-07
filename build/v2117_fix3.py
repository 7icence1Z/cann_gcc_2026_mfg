# -*- coding: utf-8 -*-
import io, re, sys, os
sys.stdout.reconfigure(encoding='utf-8')

# ---------- (1) fix the constexpr evaluator in build/v2117_verify.py ----------
p = 'build/v2117_verify.py'
L = io.open(p, encoding='utf-8', newline='').read().split('\n')
i = [k for k, l in enumerate(L) if ".replace('DD', '2')" in l][0]
L[i] = L[i].replace(".replace('DD', '2')", "")
NEW_EVAL = [
    "        _e = re.sub(r'\\bDD\\b', '2', m.group(2))          # 只换独立记号，别把 oDD 换成 o2",
    "        _e = re.sub(r'\\(([^()]*)\\)\\s*\\?\\s*(.+?)\\s*:\\s*(.+)$', r'(\\3 if \\1 else \\2)', _e)",
    "        try:",
    "            ns[m.group(1)] = eval(_e, {'__builtins__': {}}, dict(ns))",
    "        except Exception as e:      # noqa: BLE001",
    "            bad('constexpr 求值失败 %s: %r' % (m.group(1), e))",
]
# 用新块替换旧的 'for m in re.finditer(static constexpr...)' 那 4 行
j0 = [k for k, l in enumerate(L) if 'for m in re.finditer(r' in l and 'static constexpr int' in l][0]
j1 = [k for k, l in enumerate(L) if "bad('constexpr 求值失败 %s: %r'" in l][0]
L = L[:j0 + 1] + NEW_EVAL + L[j1 + 1:]
io.open(p, 'w', encoding='utf-8', newline='\n').write('\n'.join(L))
print('verify: constexpr evaluator fixed')

# ---------- (2) add [v2117 M1] probe hooks 22/23 ----------
K = 'ops/radius/v2117-c4-2x-stage3/op_kernel/radius.cpp'
t = io.open(K, encoding='utf-8', newline='').read()
ANCH = """        const int32_t al64 = (used + 63) & ~63;   // CompareScalar/GatherMask 的 count 必须 64 对齐"""
assert t.count(ANCH) == 1
INS = """#ifdef RADIUS_PROBE
        //   ===== [v2117 M1] 机制激活取证（AGENTS 9-20：新分支必须报执行计数）=====
        //   22 = 本格 run 数（DD=2 时池 DMA 次数 = 3*nsl；父包恒 27，除非有空格）
        //   23 = 本格池 lane 数 used/8（8 lane = 32 B，即 32 B 写粒度下的实际写入单位数）
        RadiusProbeHook(22, nsl);
        RadiusProbeHook(23, used >> 3);
#endif
""" + ANCH
t = t.replace(ANCH, INS, 1)
io.open(K, 'w', encoding='utf-8', newline='\n').write(t)
b = open(K, 'rb').read()
print('kernel: hooks 22/23 added, %d B, CRLF=%d' % (len(b), b.count(b'\r\n')))
