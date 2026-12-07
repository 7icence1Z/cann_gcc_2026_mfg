# -*- coding: utf-8 -*-
"""v2255-c4-break: **只吃 c4** —— 把 `wcap`(dd/tmp/msk 宽度) 与池宽 `pcap` 解耦，c4 的 `nb` 16->24 ⇒ 2 轮 -> 1 轮。

D=2 用"缩池换宽":`pcap 4096 -> 2560`（池 4 面各 -6 144 B = -24 576）+ `wcap 4096 -> 6144`（dd/tmp 各 +8 192）
+ `mskB 512 -> 768`；净 **-16 640 B**。**D=3 一字不动**（wcap = pcap）。
`al <= 2560` 覆盖判题 c4（实测 `al = 248`）；稠密 fixture 会掉回标量链（语义不变，只在 `al64 <= pcap` 闸外）。
"""
import io
import os
import shutil

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2221-s4pack-c4dma')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2255-c4-break')

R = [
    ('static constexpr int pcap = (DD == 2) ? 4096 : 2048;',
     'static constexpr int pcap = (DD == 2) ? 2560 : 2048;'),
    ('static constexpr int mskB = 512;',
     'static constexpr int mskB = (DD == 2) ? 768 : 512;'),
    ('static constexpr int oTM = oDD + pcap * 4;',
     'static constexpr int oTM = oDD + wcap * 4;'),
    ('static constexpr int oMK = oTM + pcap * 4;',
     'static constexpr int oMK = oTM + wcap * 4;'),
    ('static constexpr int spAOff   = (DD == 2) ? 180736 : oSA;',
     'static constexpr int spAOff   = (DD == 2) ? oSR : oSA;'),
    ('static constexpr int ubEnd    = (DD == 2) ? 188928 : (cidIOff + 5 * pblk * 4);',
     'static constexpr int ubEnd    = (DD == 2) ? (spAOff + spcap * 4) : (cidIOff + 5 * pblk * 4);'),
    ('static_assert(RadiusCsrUB<2>::oHT == 144896, "v2045 DD==2 hits offset must equal v2043");',
     'static_assert(RadiusCsrUB<2>::oHT == 136960, "[v2255] DD==2 hits offset (pcap=2560, mskB=768)");'),
    ('static_assert(RadiusCsrUB<2>::oHV == 169472, "v2045 DD==2 halves offset must equal v2043");',
     'static_assert(RadiusCsrUB<2>::oHV == 155392, "[v2255] DD==2 halves offset");'),
    ('static_assert(RadiusCsrUB<2>::oR3 == 172544, "v2045 DD==2 row32 offset must equal v2043");',
     'static_assert(RadiusCsrUB<2>::oR3 == 158464, "[v2255] DD==2 row32 offset");'),
    ('static_assert(RadiusCsrUB<2>::ubEnd == 188928, "v2045 DD==2 UB peak must equal v2043");',
     'static_assert(RadiusCsrUB<2>::ubEnd == 174848, "[v2255] DD==2 UB peak");\n'
     '// [v2255] `hblk`（8*1024 float = 32 768 B）自 `oPX` 起，必须落在 ppx..ppj 窗口内（S3 vs S5 生命周期不相交）\n'
     'static_assert(RadiusCsrUB<2>::oPX + 8 * 1024 * 4 <= RadiusCsrUB<2>::oPJ + RadiusCsrUB<2>::pcap * 4,\n'
     '              "[v2255] DD==2 hblk must alias ppx..ppj only");\n'
     'static_assert(RadiusCsrUB<2>::oR3 + 2048 * 4 <= RadiusCsrUB<2>::spAOff,\n'
     '              "[v2255] DD==2 sramp/row32 must stay clear of spA");'),
    ('const int32_t laneB = (int32_t)RadiusCsrUB<DD>::pcap;',
     'const int32_t laneB = (int32_t)RadiusCsrUB<DD>::wcap;   // [v2255] 批宽按 wcap'),
    ('''int32_t rowBo = (int32_t)(((int32_t)RadiusCsrUB<DD>::pcap / 2) / kk8);
                if (rowBo < 1) { rowBo = 1; }''',
     '''// [v2255] `rowBo` 与 `pcap` **解耦**：`row32` 只有 `3*pblk` lane，故取两者较小值，
                //   否则抬 `wcap` 后会被 `pcap/2/kk8` 再卡回 20 条/*（"改了等于没改"陷阱）*。
                int32_t rowBo = (int32_t)(((int32_t)RadiusCsrUB<DD>::wcap / 2) / kk8);
                const int32_t rowCap = (int32_t)((3 * RadiusCsrUB<DD>::pblk) / kk8);
                if (rowBo > rowCap) { rowBo = rowCap; }   // c4: min(6144/2/64=48, 1536/64=24) = 24
                if (rowBo < 1) { rowBo = 1; }'''),
    ('uint64_t nhv[16];', 'uint64_t nhv[32];'),
    ('int32_t pLane[16];', 'int32_t pLane[32];'),
]
LINE = {'if (TbB > 16)':
        '                if (TbB > 32) { TbB = 32; }              // [v2255] c4 wcap=6144/as=248 = 24'}
WCAP = ('    // [v2255] `wcap` = `dd`/`tmp`/`msk` 的宽度（= `w = nb*as`），与池宽 `pcap` 解耦。\n'
        '    //   D=2: 6144 ⇒ `nb = 6144/248 = 24 = qn` ⇒ c4 的 Stage-5 从 **2 轮** 变 **1 轮**；D=3 不动。\n'
        '    static constexpr int wcap = (DD == 2) ? 6144 : pcap;\n')


def main():
    if os.path.isdir(DST):
        shutil.rmtree(DST, ignore_errors=True)
    shutil.copytree(SRC, DST)
    kp = os.path.join(DST, 'op_kernel', 'radius.cpp')
    t = io.open(kp, encoding='utf-8', newline='').read()
    for a, b in R:
        assert t.count(a) == 1, (a[:50].replace('\n', ' '), t.count(a))
        t = t.replace(a, b, 1)
    anchor = 'static constexpr int pcap = (DD == 2) ? 2560 : 2048;'
    i = t.index(anchor)
    j = t.index('\n', i) + 1
    t = t[:j] + WCAP + t[j:]
    out, hit = [], 0
    for ln in t.split('\n'):
        k = [v for v in LINE if v in ln]
        if k and hit == 0:
            hit += 1
            ln = LINE[k[0]]
        out.append(ln)
    assert hit == 1
    t = '\n'.join(out)
    io.open(kp, 'w', encoding='utf-8', newline='\n').write(t)
    print('[v2255] %d B / %d 行  CRLF=%d' % (len(t.encode()), t.count('\n'), t.count('\r')))
    io.open(os.path.join(DST, 'NOTES.md'), 'w', encoding='utf-8', newline='\n').write(NOTES)
    shutil.rmtree(os.path.join(DST, 'build'), ignore_errors=True)


NOTES = '''# v2255-c4-break —— `wcap` 解耦，**c4 的 Stage-5 从 2 轮压成 1 轮**

血统：`v2221-s4pack-c4dma`（md5 `3a9117f4cbec71b55c9dc38203abcd38`）。**未提交平台。**

## 唯一变量
`RadiusCsrUB<2>::wcap = 6144`（`dd`/`tmp` 宽）、`pcap 4096 -> 2560`（池宽）、`mskB 512 -> 768`、
`rowBo = min(wcap/2/kk8, 3*pblk/kk8)`、`TbB` 上限 16 -> 32。**D=3 逐字节不动。**

## 为什么不是已封方向
`v2221` 的 `TbB = pcap/as` 让 c4 停在 `nb=16 < qn=24` ⇒ Stage-5 的整批体（~15 道 `w` 宽 op）跑两遍，
`CompareScalar/格 = 1.99` 就是两轮的签名。本包只改"批能装几条查询"，不动任何计算语义。

## 陷阱（本包避开的）
1. **`ppz` 不是 D=2 死区**：v2221 的 S4PACK 拿它当解交错 scratch（L5042 写 / L5044-5045 读）⇒ 别名必错。
   本包不动 `ppz`，用"缩池换宽"。
2. **`rowBo = pcap/2/kk8`**：只抬 `wcap` 不抬它 ⇒ `nb` 被卡回 20 ⇒ 白改；而 `row32` 只有 `3*pblk = 1536`
   int32 ⇒ 必须 `min(48, 24) = 24`，否则越界。

## UB 账（`[READING]` 逐行）
| | 旧 | 新 |
|---|---|---|
| 池 4 面（4×pcap） | 65 536 | 40 960 |
| `dd` + `tmp` | 32 768 | 49 152 |
| `msk` | 512 | 768 |
| **`ubEnd`** | **188 928** | **174 848** |
| **`ubEndR`** | 190 976 | **176 896**（墙 192 512，余 15 616） |

## 预登记判据（反证条件）
1. `CompareScalar/格` 必须从 **1.99** 掉到 **~1.0**；仍 ≈2 ⇒ 另有闸 ⇒ 回滚。
2. 34/34 逐字节一致；`bn=40` 报每核 `ok` 计数 + `Σnq == m`。
3. 稠密 fixture（`al > 2560`）会掉回标量链 ⇒ **必须在 Notes 报 `spOK` 覆盖率是否下降**。
4. 任何 `507035` ⇒ 回滚。
5. 真机 c4 未进 `< 400 µs`（−3.5%）⇒ 判负。
'''
if __name__ == '__main__':
    main()
