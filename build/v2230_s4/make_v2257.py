# -*- coding: utf-8 -*-
"""v2257-c4-wcap: **只吃 c4** —— `wcap` 与池宽 `pcap` 解耦，c4 的 `nb` 16->24 ⇒ Stage-5 从 2 轮变 1 轮。

`pcap` 4096 **不动**（v2255 缩池 CRASH 的教训）。回收三处 D=2 纯废空间：
  ① `ccap 1280 -> 1032`（D=2 只需 C+8=1032）⇒ +8 928 B；连带把 `spBOff 30720 -> 24576`（否则撞进新 `oPX=37152`）
  ② `oSR` 的 `2048*4` 预留 -> `nmax*4`（D=2 的 `sramp` 本来就在 5 120 别名）⇒ +4 096 B
  ③ `oHV` 的 `3*pblk*4` -> `3*pblk*2`（`halves` 声明就是 `LocalTensor<half>` 3*pblk 个 = 3 072 B）⇒ +3 072 B
合计 +16 096 B，需求 +15 360 B（`dd`+`tmp` 各 +7 424、`mskB` +256）⇒ 余 736 B。**D=3 逐字节不动。**
"""
import io
import os
import shutil

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2221-s4pack-c4dma')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2257-c4-wcap')

R = [
    ('static constexpr int ccap = (DD == 2) ? 1280 : 1736;',
     'static constexpr int ccap = (DD == 2) ? 1032 : 1736;   // [v2257] D=2 只需 C+8 = 1032（C=1024）'),
    ('static constexpr int mskB = 512;',
     'static constexpr int mskB = (DD == 2) ? 768 : 512;     // [v2257] D=2 `w`=5952 lane = 186 word = 744 B'),
    ('static constexpr int oHV = oRW + 3 * pblk * 4;',
     'static constexpr int oHV = oRW + 3 * pblk * 2;   // [v2257] `halves` 是 `LocalTensor<half>` 3*pblk 个 = 3 072 B'),
    ('static constexpr int oSR = oR3 + 2048 * 4;',
     'static constexpr int oSR = (DD == 2) ? (oR3 + nmax * 4) : (oR3 + 2048 * 4);   // [v2257] D=2 这段是纯废'),
    ('static constexpr int oTM = oDD + pcap * 4;',
     'static constexpr int oTM = oDD + wcap * 4;   // [v2257] `tmp` 宽 = wcap'),
    ('static constexpr int oMK = oTM + pcap * 4;',
     'static constexpr int oMK = oTM + wcap * 4;   // [v2257] `msk` 紧随 `tmp`'),
    ('static constexpr int spBOff   = (DD == 2) ? 30720 : oSB;',
     'static constexpr int spBOff   = (DD == 2) ? 24576 : oSB;   // [v2257] 30720 会撞进新 oPX=37152'),
    ('static constexpr int spAOff   = (DD == 2) ? 180736 : oSA;',
     'static constexpr int spAOff   = (DD == 2) ? oSR : oSA;     // [v2257] 跟随 oSR 重算'),
    ('static constexpr int ubEnd    = (DD == 2) ? 188928 : (cidIOff + 5 * pblk * 4);',
     'static constexpr int ubEnd    = (DD == 2) ? (spAOff + spcap * 4) : (cidIOff + 5 * pblk * 4);'),
    # ---- 断言：D=2 的历史数值全部按新布局重述 ----
    ('static_assert(RadiusCsrUB<2>::oHT == 144896, "v2045 DD==2 hits offset must equal v2043");',
     'static_assert(RadiusCsrUB<2>::oHT == 151072, "[v2257] DD==2 hits offset");'),
    ('static_assert(RadiusCsrUB<2>::oHV == 169472, "v2045 DD==2 halves offset must equal v2043");',
     'static_assert(RadiusCsrUB<2>::oHV == 172576, "[v2257] DD==2 halves offset");'),
    ('static_assert(RadiusCsrUB<2>::oR3 == 172544, "v2045 DD==2 row32 offset must equal v2043");',
     'static_assert(RadiusCsrUB<2>::oR3 == 175648, "[v2257] DD==2 row32 offset");'),
    ('static_assert(RadiusCsrUB<2>::ubEnd == 188928, "v2045 DD==2 UB peak must equal v2043");',
     'static_assert(RadiusCsrUB<2>::ubEnd == 187936, "[v2257] DD==2 UB peak");'),
    ('static_assert(RadiusCsrUB<2>::spBOff + 2048 * 4 <= 40960, "v2045 DD==2 spB aliases dead cAcc/qAcc");',
     'static_assert(RadiusCsrUB<2>::spBOff + RadiusCsrUB<2>::spcap * 4 <= RadiusCsrUB<2>::oPX,\n'
     '              "[v2257] DD==2 spB must stay inside the dead 9-table window (<= oPX)");\n'
     'static_assert(RadiusCsrUB<2>::spAOff + RadiusCsrUB<2>::spcap * 4\n'
     '              <= RadiusCsrUB<2>::oRM - RadiusCsrUB<2>::rampL * 4 + RadiusCsrUB<2>::rampL * 4,\n'
     '              "[v2257] DD==2 spA must end at ubEnd");\n'
     'static_assert(RadiusCsrUB<2>::ccap >= 1032, "[v2257] DD==2 ccap must be >= C+8 = 1032");'),
    # ---- 批宽 ----
    ('const int32_t laneB = (int32_t)RadiusCsrUB<DD>::pcap;',
     'const int32_t laneB = (int32_t)RadiusCsrUB<DD>::wcap;   // [v2257] 批宽按 wcap'),
    ('''int32_t rowBo = (int32_t)(((int32_t)RadiusCsrUB<DD>::pcap / 2) / kk8);
                if (rowBo < 1) { rowBo = 1; }''',
     '''// [v2257] `rowBo` 与 `pcap` 解耦：`row32` 只有 `3*pblk` lane，取两者较小值，
                //   否则抬 `wcap` 后会被 `pcap/2/kk8 = 32` 再卡一次（v2255 之外的另一处陷阱）。
                int32_t rowBo = (int32_t)(((int32_t)RadiusCsrUB<DD>::wcap / 2) / kk8);
                const int32_t rowCap = (int32_t)((3 * RadiusCsrUB<DD>::pblk) / kk8);
                if (rowBo > rowCap) { rowBo = rowCap; }   // c4: min(5952/2/64=46, 1536/64=24) = 24
                if (rowBo < 1) { rowBo = 1; }'''),
    ('uint64_t nhv[16];', 'uint64_t nhv[32];'),
    ('int32_t pLane[16];', 'int32_t pLane[32];'),
]
LINE = {
    'if (TbB > 16)':
        '                if (TbB > 32) { TbB = 32; }              // [v2257] c4 wcap=5952/as=248 = 24',
    'ppx offset must equal v2043':
        'static_assert(RadiusCsrUB<2>::oPX == 37152, "[v2257] DD==2 ppx offset (ccap=1032)");',
}
WCAP = ('    // [v2257] `wcap` = `dd`/`tmp`/`msk` 的宽度（= `w = nb*as`），与池宽 `pcap` 解耦。\n'
        '    //   D=2: 5952 = 24 x 248 ⇒ `nb = 24 = qn` ⇒ c4 Stage-5 从 **2 轮** 变 **1 轮**；D=3 不动。\n'
        '    static constexpr int wcap = (DD == 2) ? 5952 : pcap;\n')


def main():
    if os.path.isdir(DST):
        shutil.rmtree(DST, ignore_errors=True)
    shutil.copytree(SRC, DST)
    kp = os.path.join(DST, 'op_kernel', 'radius.cpp')
    t = io.open(kp, encoding='utf-8', newline='').read()
    for a, b in R:
        assert t.count(a) == 1, (a[:50].replace('\n', ' '), t.count(a))
        t = t.replace(a, b, 1)
    anchor = 'static constexpr int pcap = (DD == 2) ? 4096 : 2048;'
    i = t.index(anchor)
    j = t.index('\n', i) + 1
    t = t[:j] + WCAP + t[j:]
    out, hit = [], 0
    for ln in t.split('\n'):
        k = [v for v in LINE if v in ln]
        if k and hit < 2:
            hit += 1
            ln = LINE[k[0]]
        out.append(ln)
    assert hit == 2, hit
    t = '\n'.join(out)
    io.open(kp, 'w', encoding='utf-8', newline='\n').write(t)
    print('[v2257] %d B / %d 行  CRLF=%d' % (len(t.encode()), t.count('\n'), t.count('\r')))
    io.open(os.path.join(DST, 'NOTES.md'), 'w', encoding='utf-8', newline='\n').write(NOTES)
    shutil.rmtree(os.path.join(DST, 'build'), ignore_errors=True)


NOTES = '''# v2257-c4-wcap —— `wcap` 解耦，**c4 的 Stage-5 从 2 轮压成 1 轮**

血统：`v2221-s4pack-c4dma`（md5 `3a9117f4cbec71b55c9dc38203abcd38`）。**未提交平台。**

## 唯一变量
`RadiusCsrUB<2>::wcap = 5 952`（= 24 x `al`248），`pcap` **不动**（v2255 缩池 CRASH 的教训）。

## 三处回收（都是 D=2 的纯废空间，逐条核过）
| # | 改动 | 回收 | 依据 |
|---|---|---|---|
| ① | `ccap 1280 -> 1032` | +8 928 B | D=2 `C=1024`，只需 `C+8`；**连带搬 `spBOff 30720 -> 24576`**（否则 `30720+8192 = 38 912 > 新 oPX = 37 152` 撞进 `ppx`） |
| ② | `oSR = oR3 + nmax*4`（D=2） | +4 096 B | D=2 的 `sramp` 在 5 120 别名，这段 4 096 B 是纯废；`spAOff` 随之改 `oSR` |
| ③ | `oHV = oRW + 3*pblk*2` | +3 072 B | `halves` 声明是 `LocalTensor<half> …, 3*pblk` ⇒ 只占 3 072 B，**已核**（L3660） |
| | 合计 | **+16 096 B** | 需求 +15 360（`dd`+`tmp` 各 +7 424、`mskB` +256）⇒ 余 736 B |

## UB 终值
`oPX 37 152 / oHT 151 072 / oHV 172 576 / oR3 175 648 / ubEnd 187 936 / ubEndR 189 984`
（墙 192 512，余 **2 528 B**）。**D=3 全部逐字节不变。**

## 断言改写
`oHT/oHV/oR3/ubEnd` 四条历史数值按新布局重述；`spBOff` 那条从 `<= 40960`（对撞车**无判别力**）
改为 **`<= oPX`**；新增 `ccap >= 1032` 与 `spA` 端点断言。

## 预登记判据（反证条件）
1. `CompareScalar/格` 必须从 **1.99** 掉到 **~1.0**；仍 ≈2 ⇒ 另有闸 ⇒ 回滚。
2. **`34/34` + `p8-c4-n24k-m25600`（稠密 c4，v2255 就是死在这）+ `bn=40` 触发计数**，三者缺一不可。
3. 任何 `CRASH`/`507035` ⇒ 立即回滚（v2255 的教训：34/34 对容量改动零判别力）。
4. 真机 c4 未进 `< 400 µs`（−3.5%）⇒ 判负。
'''
if __name__ == '__main__':
    main()
