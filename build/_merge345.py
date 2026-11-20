# -*- coding: utf-8 -*-
"""v345 = v344(seg 臂) + v340(格内稠密向量扫) 的机械合并。

做法：取 v332 -> v340 的**全部 hunk**，逐条贴到 v344 上。
v344 = v332 + 两处纯插入（都在网格区之后：L1290 的函数块、L1574 的钩子）
⇒ v332 的每一段在 v344 上都**原样存在**，hunk 的上下文天然匹配。
每条 hunk 都断言"待替换段在游标处逐行相同"，任何一处不匹配立即失败（不写文件）。

用法：python -B build/_merge345.py [v340目录名]
"""
import io, os, sys, shutil, difflib
sys.stdout.reconfigure(encoding='utf-8')
R = r'D:\cann_gcc_2026_mfg'
B332 = R + r'\ops\radius\v332-gridtile-fp32'
B344 = R + r'\ops\radius\v344-seggm-grid'
G340 = R + '\\ops\\radius\\' + (sys.argv[1] if len(sys.argv) > 1 else 'v340-gridgm')
DST = R + r'\ops\radius\v345-gmgrid-seg'

def L(p):
    return io.open(p, encoding='utf-8', newline='').read().split('\n')

rel = r'op_kernel\radius.cpp'
a, b, c = L(os.path.join(B332, rel)), L(os.path.join(G340, rel)), L(os.path.join(B344, rel))

# --- 0) 上游一致性检查：v340 只应改 kernel（host / tiling 头逐字节同 v332）
for f in [r'op_host\radius.cpp', r'op_kernel\radius_tiling.h', r'op_kernel\tiling_key_radius.h']:
    same = io.open(os.path.join(B332, f), 'rb').read() == io.open(os.path.join(G340, f), 'rb').read()
    print('same?', f, same)
    assert same, f

# --- 1) 生成 hunk 表并打到 v344 上
sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
ops = sm.get_opcodes()
nh = sum(1 for t, *_ in ops if t != 'equal')
print('hunks', nh, ' of which replace/insert/delete:',
      {t: sum(1 for x, *_ in ops if x == t) for t in ('replace', 'insert', 'delete')})

cur = 0
out = []
for tag, a0, a1, b0, b1 in ops:
    seg = a[a0:a1]
    if tag == 'equal':
        assert c[cur:cur + len(seg)] == seg, ('equal 段在 v344 上对不上，a0=%d' % a0)
        out += seg
        cur += len(seg)
    else:
        assert c[cur:cur + len(seg)] == seg, ('hunk 段在 v344 上对不上，a0=%d' % a0)
        out += b[b0:b1]
        cur += len(seg)
        print('  applied %-7s v332[%d:%d] -> %d 行 (v344 L%d)' % (tag, a0 + 1, a1, b1 - b0, cur + 1))
out += c[cur:]

# --- 2) 关键断言：网格区已换成 v340 的版本，seg 臂仍在
txt = '\n'.join(out)
assert 'NRC_GM_PLANE' in txt, '缺 NRC_GM_PLANE（v340 没进去）'
assert 'RadiusVecSegScan' in txt and 'GrdChunk' in txt, '缺其一'
assert 'RadiusGridScan<DD>(a, qs0, qs1, a0, b0, a1, b1)' in txt, '网格调用点丢了'
assert txt.count('RadiusScanQuery<DD, FP16>(i, xb, xe') == 1
# 网格函数体重写必须真的进来（v332 的旧特征应消失或大幅减少）
n_oldget = txt.count('.GetValue(')
print('kernel lines', len(out), 'bytes', len(txt.encode('utf-8')), 'CRLF', txt.count('\r'), 'GetValue', n_oldget)

# --- 3) 写包
if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(B344, DST)
io.open(os.path.join(DST, rel), 'wb').write(txt.encode('utf-8'))
print('wrote', DST)
for f in ['NOTES.md']:
    print(f, 'bytes', os.path.getsize(os.path.join(DST, f)))
