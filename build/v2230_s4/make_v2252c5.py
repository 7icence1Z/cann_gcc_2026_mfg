# -*- coding: utf-8 -*-
"""v2252-c5-wcap3: **只吃 c5** —— `wcap` 与池宽 `pcap` 解耦（D=3 2048->2560），轮数 2->1。

🔴 为什么砍掉 D=2：`ppz` 在 D=2 **不是**死区 —— v2221 的 S4PACK 把它当解交错 scratch
（L4999 注释「落 `u.ppz` —— `DD==2` 全程死区」= *借用*，L5042 `Cast(u.ppz, …)` 写、
L5044/5045 `Gather(u.ppx…, u.ppz…)` 读）；另 L5563-5581 也拿它当 scratch。
⇒ `ppz` 别名到 `ppx` 会让 c3（D=2 f16）直接在原地 Gather，静默错。
D=2 保留原布局 ⇒ **L3678–3697 六条历史断言全部继续成立，只需改 L3699 一条**。
"""
import io
import os
import shutil

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2221-s4pack-c4dma')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2252-c5-wcap3')

R = [
    # 1) wcap 定义（D=2 保持 = pcap，零变化）—— 下面按行尾插入
    # 2) dd/tmp 用 wcap
    ('static constexpr int oTM = oDD + pcap * 4;',
     'static constexpr int oTM = oDD + wcap * 4;   // [v2252] `tmp` 宽 = wcap'),
    ('static constexpr int oMK = oTM + pcap * 4;',
     'static constexpr int oMK = oTM + wcap * 4;   // [v2252] `msk` 紧随 `tmp`'),
    # 3) D=3 的 5 张 cid 平面别名到 spA（S2/S4 vs S5，生命周期不相交）
    ('static constexpr int cidIOff  = (DD == 2) ? oPZ : (oSB + spcap * 4);',
     'static constexpr int cidIOff  = (DD == 2) ? oPZ : oSA;   // [v2252] S2/S4 专用 5 平面别名到 S5 的 spA'),
    ('static constexpr int ubEnd    = (DD == 2) ? 188928 : (cidIOff + 5 * pblk * 4);',
     'static constexpr int ubEnd    = (DD == 2) ? 188928 : (oSB + spcap * 4);   // [v2252] 峰值 = spB 尾'),
    # 4) 断言：只改被别名破坏的那一条，并加新的容量/包含不变量
    ('static_assert(RadiusCsrUB<3>::cidIOff >= RadiusCsrUB<3>::oSB + RadiusCsrUB<3>::spcap * 4,\n'
     '              "v2174 DD==3 cid int planes start past the v2112 UB end");',
     '// [v2252] 旧断言（cid 平面必须在 `oSB+spcap*4` 之后）已被别名废止：cid 平面现落在 `spA` 内，\n'
     '//   依据是**生命周期不相交**（cid 平面只由 S2/S4 的格号前缀链写入并消费；`spA` 只由 S5 的\n'
     '//   `RadiusSortGP` / `RadiusSortPoolG` / `RadiusSortCalib` 使用，且都发生在 S4 之后）。\n'
     'static_assert(RadiusCsrUB<3>::cidIOff == RadiusCsrUB<3>::oSA,\n'
     '              "[v2252] DD==3 cid int planes must alias spA");\n'
     'static_assert(RadiusCsrUB<3>::cidIOff + 5 * RadiusCsrUB<3>::pblk * 4\n'
     '              <= RadiusCsrUB<3>::oSA + RadiusCsrUB<3>::spcap * 4,\n'
     '              "[v2252] DD==3 cid int planes must fit inside the spA window (10240 <= 13824)");\n'
     'static_assert(RadiusCsrUB<3>::oSB >= RadiusCsrUB<3>::oSA + RadiusCsrUB<3>::spcap * 4,\n'
     '              "[v2252] DD==3 spB must stay clear of spA");'),
    # 5) 批宽按 wcap
    ('const int32_t laneB = (int32_t)RadiusCsrUB<DD>::pcap;',
     'const int32_t laneB = (int32_t)RadiusCsrUB<DD>::wcap;   // [v2252] 批宽按 wcap 而非池宽'),
    ('uint64_t nhv[16];', 'uint64_t nhv[32];'),
    ('int32_t pLane[16];', 'int32_t pLane[32];'),
]
LINE = {'if (TbB > 16)':
        '                if (TbB > 32) { TbB = 32; }              // [v2252] c5 wcap=2560/as=811 = 3'}
WCAP = ('    // [v2252] `wcap` = `dd`/`tmp`/`msk` 的宽度（= `w = nb*as`），与池宽 `pcap` 解耦。\n'
        '    //   D=2 保持 = pcap（4 096）⇒ 布局零变化；D=3 抬到 2 560 ⇒ `nb: 2048/811 = 2 -> 2560/811 = 3`，\n'
        '    //   c5 的 `qn = 3` 从 **2 轮** 变 **1 轮**（`CompareScalar/格 = 1.66` 是两轮的签名）。\n'
        '    static constexpr int wcap = (DD == 2) ? pcap : 2560;\n')


def main():
    if os.path.isdir(DST):
        shutil.rmtree(DST, ignore_errors=True)
    shutil.copytree(SRC, DST)
    kp = os.path.join(DST, 'op_kernel', 'radius.cpp')
    t = io.open(kp, encoding='utf-8', newline='').read()
    for a, b in R:
        assert t.count(a) == 1, (a[:50], t.count(a))
        t = t.replace(a, b, 1)
    # 1) `wcap` 插在 `pcap` 那一行的行尾之后（保留行尾注释）
    anchor = 'static constexpr int pcap = (DD == 2) ? 4096 : 2048;'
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
    print('[v2252-c5] %d B / %d 行  CRLF=%d' % (len(t.encode()), t.count('\n'), t.count('\r')))
    io.open(os.path.join(DST, 'NOTES.md'), 'w', encoding='utf-8', newline='\n').write(NOTES)
    shutil.rmtree(os.path.join(DST, 'build'), ignore_errors=True)


NOTES = '''# v2252-c5-wcap3 —— `wcap` 解耦，c5 从 **2 轮** 压成 **1 轮**

血统：`v2221-s4pack-c4dma`（md5 `3a9117f4cbec71b55c9dc38203abcd38`）。**未提交平台。**

## 唯一变量
`RadiusCsrUB<3>::wcap = 2560`（`dd`/`tmp` 宽度），`pcap` 仍 2048；`TbB` 上限 16 → 32；
`D=3` 的 `cidIOff` 别名到 `oSA`（回收 10 240 B）。**D=2 布局零变化。**

## 为什么砍掉 D=2（重要，`[READING]`）
原计划把 D=2 的 `ppz`（16 384 B）当死区别名掉，但 `ppz` **不是死区**：
L4999 注释「落 `u.ppz` —— `DD==2` 全程死区」是**借用**语义 —— v2221 的 S4PACK 用它做解交错 scratch
（L5042 `Cast(u.ppz, …)` 写、L5044/5045 `Gather(u.ppx/ppy…, u.ppz…)` 读），L5563–5581 也拿它当 scratch。
⇒ 别名到 `ppx` 会让 **c3（D=2 f16）** 在原地 Gather 读到刚写的数据 ⇒ 静默错。
D=2 保持原布局 ⇒ L3678–3697 六条历史断言全部继续成立。

## UB 账（`[READING]` 逐行）
| | 旧 | 新 |
|---|---|---|
| D=3 `oMK` | 111 648 | 115 744（`dd`+`tmp` 各 +2 048 B×... 实为 +512 lane×4×2 = 4 096） |
| D=3 `oSA`/`oSB` | 153 632 / 167 456 | 157 728 / 171 552 |
| D=3 `cidIOff` | 181 280 | 157 728（别名 `oSA`，回收 10 240） |
| **D=3 `ubEnd`** | **191 520** | **185 376**（余 7 136 B，墙 192 512） |
| D=2 全部 | — | **逐字节不变** |

## 预登记判据（反证条件）
1. `CompareScalar/格` 必须从 **1.66** 掉到 **~1.0**；仍 ≈1.66 ⇒ 另有闸（`rowBo = pcap/2/kk8`）限住 ⇒ 回滚。
2. 34/34 + 密度扫（含 `nh` 129–256）逐字节一致；**c3 (D=2 f16) 必须与 `v2221` 逐字节相同**。
3. 任何 `507035` / Runtime Error ⇒ 立即回滚。
4. 真机 c5 未进 `< 179 µs`（−8%）⇒ 判负。
'''
if __name__ == '__main__':
    main()
