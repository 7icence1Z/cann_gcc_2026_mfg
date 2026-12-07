import io, hashlib, sys, os
P = 'ops/radius/v2013-global-csr/op_kernel/radius.cpp'
src = open(P, 'rb').read().decode('utf-8')
assert '\r' not in src
snip = open('build/v2013_csr/_core.txt', 'rb').read().decode('utf-8')
assert '\r' not in snip
snip = snip.rstrip('\n') + '\n'

# ---- 1) 注入 CORE 段：紧贴 [CORE-END] 之前 ----
CEND = '// ======== [CORE-END] ========'
assert src.count(CEND) == 1, src.count(CEND)
assert src.count('RadiusGlobalCSR') == 0
src = src.replace(CEND, snip + CEND)

# ---- 2) CORE-END 之后、namespace 之外：5 行薄壳 ----
NS = '}  // namespace'
assert src.count(NS) == 1
shell = (
    '\n'
    '// ---- [v2013] 屏障薄壳：40 核全局 CSR 臂的真实 `SyncAll` 只在这里出现（CORE 段内零出现）----\n'
    'struct DevSyncAll {\n'
    '    __aicore__ inline void operator()() const { AscendC::SyncAll(); }\n'
    '};\n'
)
src = src.replace(NS, NS + '\n' + shell.rstrip('\n') + '\n', 1)

# ---- 3) Process() 快路入口：原路返回语义（true ⇒ 本核已完成全部输出）----
ANCHOR = '    if (off == 0 && (kk & 7) == 0) {\n'
assert src.count(ANCHOR) == 1
disp = (
    '    if (off == 0 && (kk & 7) == 0) {\n'
    '        // ---- [v2013 · 唯一机制变量] 40 核全局 CSR 单遍邻域臂：D=2 先手，不吃就原路返回 ----\n'
    '        //   门在 CORE 段内（`RadiusGlobalCSR` 开头的标量检查），40 核同值 ⇒ 要么全进、要么全退。\n'
    '        if (td_.d == 2u) {\n'
    '            if (td_.isFp16 != 0u) {\n'
    '                if (RadiusGlobalCSR<2, true>(args_, DevSyncAll{})) { return; }\n'
    '            } else {\n'
    '                if (RadiusGlobalCSR<2, false>(args_, DevSyncAll{})) { return; }\n'
    '            }\n'
    '        }\n'
)
src = src.replace(ANCHOR, disp, 1)

data = src.encode('utf-8')
open(P, 'wb').write(data)
print('bytes', len(data), 'LF', data.count(b'\n'), 'CRLF', data.count(b'\r\n'),
      'md5', hashlib.md5(data).hexdigest(), 'lines', data.count(b'\n') + 1)
