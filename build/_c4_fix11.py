# -*- coding: utf-8 -*-
import io

DOC = r'build\research\speed2\c4.md'
s = io.open(DOC, encoding='utf-8', newline='').read()
miss = []


def rep(old, new, tag):
    global s
    if old in s:
        s = s.replace(old, new, 1)
    else:
        miss.append(tag)


rep('**`#15` 首发（Q=8，`1.33×`，唯一变量；**计数地基未验，见 §11.2**） | **第 1 发** |',
    '**`#15` 首发（Q=8，`1.33×`，唯一变量；**机制与计数均已真机验证，见 §11.3**） | **第 1 发** |',
    'c4row')

rep('中高：`GatherMask` **运行期 dst 偏移**未验证 + ~120 行 + 34 KB UB',
    '中：`GatherMask` 运行期偏移与 `rsvdCnt` **均已真机验证**（§11），仅"装进 `RadiusGridScan`"未编；~120 行 + 34 KB UB',
    'rank1risk')

io.open(DOC, 'w', encoding='utf-8', newline='\n').write(s)
print('miss:', miss, 'bytes:', len(s.encode('utf-8')))
