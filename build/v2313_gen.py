"""v2313 臂生成器：v2305 臂 + 分段重建几何（唯一变量）。

结构：arm[0:236] 原样（helper + x/y bbox + 折叠 + ex/ey/eps/rc）→ v2313_geo.txt
     → arm[257:396] 整体缩进 8 空格（建表 + 查询，塞进 (att, seg) 两层循环）
     → 收尾：seg/att 闭合 + return true。
只做三处文本改写（其余逐字搬运）：
  1. 建表溢出处 `fall = 1` → 第一轮 `ovf = 1`（可重试）/ 第二轮 `fall = 1`（兜底）。
  2. 建表循环后插 `if (ovf != 0) break;`。
  3. 尾部闭合。
"""
import io
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
ARM = os.path.join(HERE, 'v2305_arm.txt')
GEO = os.path.join(HERE, 'v2313_geo.txt')
OUT = os.path.join(HERE, 'v2313_arm.txt')

src = io.open(ARM, encoding='utf-8', newline='').read().split('\n')
geo = io.open(GEO, encoding='utf-8', newline='').read().rstrip('\n').split('\n')

head = src[0:236]                       # L1..L236
body = src[257:396]                     # L258..L396（nRes 声明 … 查询循环闭合）
assert head[235].strip().startswith('const float rc'), head[235]
assert body[0].strip().startswith('int32_t nRes'), body[0]
assert body[-1].strip() == '}', repr(body[-1])
assert src[395].strip() == '}', repr(src[395])

body2 = []
for ln in body:
    body2.append(('        ' + ln) if ln.strip() else ln)

tail = [
    '        }',
    '        if (ovf == 0 || fout != 0) { break; }',
    '        S = (S < 32) ? (S * 2) : 32;',
    '    }',
    '    return true;',
    '}',
]

out = head + [''] + geo + body2 + tail
txt = '\n'.join(out) + '\n'

# 1) 建表溢出：第一轮可重试
old_of = '                if (nRes + gt > RES) { fall = 1; break; }'
new_of = '                if (nRes + gt > RES) { if (hard) { fall = 1; fout = 1; } else { ovf = 1; } break; }'
assert txt.count(old_of) == 1, txt.count(old_of)
txt = txt.replace(old_of, new_of)

# 2) 建表循环后插 ovf 检查（PIPE_ALL 那行是建表循环的下一行）
anchor = '            PipeBarrier<PIPE_ALL>();          // 建表（向量写 rj）→ 查询阶段按块标量读 rj，必须 V→S'
assert txt.count(anchor) == 1
txt = txt.replace(anchor, '            if (ovf != 0) { break; }\n' + anchor)

io.open(OUT, 'w', encoding='utf-8', newline='\n').write(txt)
n = txt.count('\n')
print('-> %s  %d 行  %d B' % (os.path.basename(OUT), n, len(txt.encode('utf-8'))))
print('   臂内 fall 赋值次数 %d / ovf 赋值 %d / hard 引用 %d'
      % (txt.count('fall = 1'), txt.count('ovf = 1'), txt.count('hard')))
