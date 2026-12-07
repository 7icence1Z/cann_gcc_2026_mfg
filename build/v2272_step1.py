# -*- coding: utf-8 -*-
"""v2272 第 1 步：① 保留、② 回退（收益已证为 0，省体积/省风险面）
              ＋ 新增 [v2272] 直方图回写 40 次小 DMA ⇒ 1 次 2D 跨步 DMA（点/查询各一处）。
全部改动带断言，任何锚点不唯一就整步不落盘。
"""
import io

P = r'ops\radius\v2272-csr-prefix-c6\op_kernel\radius.cpp'
s = io.open(P, encoding='utf-8', newline='').read()
assert '\r\n' not in s, 'CRLF 污染'
lines = s.split('\n')

# ---- 1) 回退 ②（删掉守卫块 + 它带来的那对括号） ----
C1 = '                    // [v2270] gST 合并写：本批'
i_c = [i for i, l in enumerate(lines) if l.startswith(C1)]
assert len(i_c) == 1, i_c
i_c = i_c[0]
E1 = '                    } else {'
i_e = [i for i, l in enumerate(lines) if i > i_c and l == E1]
assert i_e, i_e
i_e = i_e[0]
assert i_e - i_c == 19, (i_c, i_e)   # 注释块 15 行 + if(kwCont) 4 行 ⇒ 恰差 19
assert 'qi0m' in lines[i_c + 3] or 'qi0m' in lines[i_c + 4], lines[i_c:i_c + 6]
del lines[i_c:i_e + 1]
SF = '                    SetFlag<HardEvent::MTE3_V>(0);'
i_sf = [i for i, l in enumerate(lines) if i > i_c and l == SF]
assert i_sf, 'SetFlag 未找到'
i_sf = i_sf[0]
assert i_sf - i_c <= 20, (i_c, i_sf)
assert lines[i_sf - 1].strip() == '}', repr(lines[i_sf - 1])
del lines[i_sf - 1]

s = '\n'.join(lines)
assert 'kwCont' not in s and 'qi0m' not in s, '② 残留'

# ---- 2) 直方图回写：40 次小 DMA ⇒ 1 次 2D 跨步 DMA（与读法严格镜像） ----
def collapse(src, gm, tag):
    old = (
        '            for (int32_t r = 0; r < 40; ++r) {\n'
        '                DataCopyPad(%s[(uint32_t)(r * C + c0)], u.hblk[(uint32_t)((40 + r) * sLen)],\n'
        '                            {1u, sB, 0u, 0u, 0u});\n'
        '            }\n' % gm)
    new = (
        '            // [v2272] 40 次「每行 1 发」（每次 sLen*4 B）⇒ 1 发 2D 跨步 DMA：\n'
        '            //   与上面读 `g*H[c0]` 那一发 `{40u, sB, gapB, 0u, 0u}` 严格镜像（src 行连续 ⇒ srcStride=0，\n'
        '            //   目标行跨步 = gapB）。c0 / sLen 都是 8 的倍数 ⇒ 基址与行长 32 B 对齐，零前提。\n'
        '            DataCopyPad(%s[(uint32_t)c0], u.hblk[(uint32_t)(40 * sLen)],\n'
        '                        {40u, sB, 0u, gapB, 0u});\n' % gm)
    assert s.count(old) == 1, '%s 锚点 %d' % (tag, s.count(old))
    return s.replace(old, new)

s = collapse(s, 'gPH', '点直方图回写')
s = collapse(s, 'gQH', '查询直方图回写')

io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('STEP1 OK bytes=%d lines=%d' % (len(s.encode('utf-8')), s.count('\n')))
