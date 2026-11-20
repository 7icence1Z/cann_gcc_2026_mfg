# -*- coding: utf-8 -*-
"""把 v338 的 seg 臂向量化（179 行函数 + 9 行钩子）拼到 v332（带网格）上，产出 v344。"""
import io, os, sys, shutil, re
sys.stdout.reconfigure(encoding='utf-8')
R = r'D:\cann_gcc_2026_mfg'
SRC = R + r'\ops\radius\v338-seggm'
DST = R + r'\ops\radius\v344-seggm-grid'
BASE = R + r'\ops\radius\v332-gridtile-fp32'

def rd(p):
    return io.open(p, encoding='utf-8', newline='').read()

# ---- 0) 复制 v332 整包（除了 NOTES / 产物），再用 v338 的 4 个上传文件覆盖? 不行：
#       v338 的 kernel 是 v328 基底，缺网格 ⇒ 只覆盖 op_host / tiling 之外的东西要逐文件判断。
#       结论：包骨架取 v332（它已含 v328 全部 + 网格），seg 的向量代码从 v338 的 kernel 里摘。
if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(BASE, DST)
print('copied v332 -> v344')

# ---- 1) 核对 op_host / tiling 三方是否一致（v338 是否动过它们）
for rel in [r'op_host\radius.cpp']:
    pa = os.path.join(BASE, rel); pb = os.path.join(SRC, rel)
    ha = io.open(pa, 'rb').read(); hb = io.open(pb, 'rb').read()
    print('host same?', ha == hb, len(ha), len(hb))
for root, _, files in os.walk(os.path.join(SRC, 'op_kernel')):
    for f in files:
        if f.endswith('.h'):
            pb = os.path.join(root, f)
            rel = os.path.relpath(pb, SRC)
            pa = os.path.join(BASE, rel)
            if os.path.exists(pa):
                print('hdr', rel, 'same?', io.open(pa,'rb').read() == io.open(pb,'rb').read())

# ---- 2) 取 v338 的两块插入内容
g = rd(os.path.join(SRC, r'op_kernel\radius.cpp')).split('\n')
# 插入块 1 = v338 行 873..1051（1-based）⇒ idx 872..1050
blk = g[872:1051]
assert blk[0].startswith('// ======== [v338]'), blk[0][:80]
assert 'RadiusVecSegScan' in '\n'.join(blk), 'blk1 不含函数'
assert blk[-1].strip() == '', repr(blk[-1])
# 插入块 2 = 钩子：v338 从 `#ifdef RADIUS_HAVE_VEC`(1151) 到 `#endif`(1159)
hook = g[1150:1159]
assert hook[0] == '#ifdef RADIUS_HAVE_VEC', hook[0]
assert hook[-1] == '#endif', hook[-1]
assert 'RadiusVecSegScan<DD>(a, i, xb, xbe' in '\n'.join(hook), 'hook 不含调用'
print('blk lines', len(blk), 'hook lines', len(hook))

# ---- 3) 插进 v332
c = rd(os.path.join(DST, r'op_kernel\radius.cpp')).split('\n')

# 钩子：紧插在 `RadiusScanQuery<DD, FP16>(i, xb, xe, ...)` 之前（必须在 #ifdef RADIUS_HAVE_VEC 内）
idx_call = [i for i, l in enumerate(c) if 'RadiusScanQuery<DD, FP16>(i, xb, xe' in l]
assert len(idx_call) == 1, idx_call
n = idx_call[0]
c[n:n] = hook + ['']
print('hook inserted at v332 line', n + 1)

# 函数块：插在 `// 一个核负责的查询区间` 之前，自带 ifdef 包裹
idx_anchor = [i for i, l in enumerate(c) if '一个核负责的查询区间' in l]
assert len(idx_anchor) == 1, idx_anchor
m = idx_anchor[0]
assert c[m-1].strip() == '', repr(c[m-1])
assert c[m-2].strip() == '#endif  // RADIUS_HAVE_VEC', repr(c[m-2])
c[m:m] = ['#ifdef RADIUS_HAVE_VEC  // [v344] seg 臂向量化（自 v338 原样搬入）'] + blk + ['#endif  // RADIUS_HAVE_VEC  [v344 seg-gm]', '']
print('func block inserted at', m + 1)

txt = '\n'.join(c)
io.open(os.path.join(DST, r'op_kernel\radius.cpp'), 'wb').write(txt.encode('utf-8'))
print('v344 kernel lines', len(c), 'bytes', len(txt.encode('utf-8')), 'CRLF', txt.count('\r'))

# ---- 4) 关键符号是否都在（VEC_SCH 等）
for sym in ['VEC_SCH', 'RadiusVecSegScan', 'RadiusVecSegBlk', 'RadiusGridScan', 'SHIM_GMASK_MSB']:
    print('sym', sym, 'count', txt.count(sym))
