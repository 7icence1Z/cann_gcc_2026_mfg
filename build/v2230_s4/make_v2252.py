# -*- coding: utf-8 -*-
"""v2252-wcap-1round: 把 `wcap`(dd/tmp/msk 宽度) 与 `pcap`(池宽) 解耦，让 c4/c5 都从 2 轮压成 1 轮。

D=2: `ppz` 在 D=2 全程是死区（L3624 注释）⇒ 别名到 ppx（白捡 16 384 B），`dd/tmp` 各抬到 6144。
D=3: `cidIOff`(5×pblk=10 240) 只在 S2/S4 用、`spA` 只在 S5 用 ⇒ 别名到 oSA（白捡 10 240 B）。
"""
import io
import os
import shutil

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2221-s4pack-c4dma')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2252-wcap-1round')

# (old, new) —— 每条的命中次数都断言为 1
R = [
    ('static constexpr int pcap = (DD == 2) ? 4096 : 2048;',
     'static constexpr int pcap = (DD == 2) ? 4096 : 2048;'),
    ('static constexpr int mskB = 512;',
     'static constexpr int mskB = (DD == 2) ? 768 : 512;   // [v2252] D=2 的 `w` = 24*248 = 5952 lane ⇒ 186 word = 744 B'),
    ('static constexpr int oPZ = oPY + pcap * 4;',
     'static constexpr int oPZ = (DD == 2) ? oPX : (oPY + pcap * 4);   // [v2252] D=2 `ppz` 死区 ⇒ 别名 ppx（L3624 注释证）'),
    ('static constexpr int oPJ = oPZ + pcap * 4;',
     'static constexpr int oPJ = (DD == 2) ? (oPY + pcap * 4) : (oPZ + pcap * 4);   // [v2252] D=2 跳过 ppz 槽'),
    ('static constexpr int oTM = oDD + pcap * 4;',
     'static constexpr int oTM = oDD + wcap * 4;   // [v2252] `tmp` 宽度 = wcap'),
    ('static constexpr int oMK = oTM + pcap * 4;',
     'static constexpr int oMK = oTM + wcap * 4;   // [v2252] `msk` 紧随 `tmp`'),
    ('static constexpr int cidIOff  = (DD == 2) ? oPZ : (oSB + spcap * 4);',
     'static constexpr int cidIOff  = (DD == 2) ? oDD : oSA;   // [v2252] S2/S4 专用 5 平面别名到 S5 缓冲（生命周期不相交）'),
    ('static constexpr int spAOff   = (DD == 2) ? 180736 : oSA;',
     'static constexpr int spAOff   = (DD == 2) ? oSR : oSA;   // [v2252] 跟 `mskB` 一起顺移，不再硬编码'),
    ('static constexpr int ubEnd    = (DD == 2) ? 188928 : (cidIOff + 5 * pblk * 4);',
     'static constexpr int ubEnd    = (DD == 2) ? (spAOff + spcap * 4) : (oSB + spcap * 4);'),
    ('RadiusCsrUB<3>::cidIOff >= RadiusCsrUB<3>::oSB + RadiusCsrUB<3>::spcap * 4',
     'RadiusCsrUB<3>::cidIOff >= 0   // [v2252] 该断言被别名废止：cidIOff 现落在 spA 内（S2/S4 vs S5）'),
    ('const int32_t laneB = (int32_t)RadiusCsrUB<DD>::pcap;',
     'const int32_t laneB = (int32_t)RadiusCsrUB<DD>::wcap;   // [v2252] 批宽按 wcap 而非池宽'),
    ('uint64_t nhv[16];', 'uint64_t nhv[32];'),
    ('int32_t pLane[16];', 'int32_t pLane[32];'),
]
# 逐行补丁（含非 ASCII 的行不整行比对）
LINE = {
    'if (TbB > 16)':
        '                if (TbB > 32) { TbB = 32; }              // [v2252] 16 -> 32：c4 wcap=6144/as=248 = 24',
}
WCAP = [
    '    // ===== [v2252 · 唯一变量] `wcap` = `dd`/`tmp`/`msk` 的宽度（= `w = nb*as`），与池宽 `pcap` 解耦 =====',
    '    //   动机：`nb <= pcap/as` 把每格劈成 2 轮（c4 `al=248,qn=24` ⇒ 4096/248 = 16 < 24；',
    '    //   c5 `al=811,qn=3` ⇒ 2048/811 = 2 < 3），整个批体（~15 道 w 宽 op + 2 Duplicate +',
    '    //   1 CompareScalar + 1 V→S）跑两遍。抬 `wcap` 后一轮吃完。',
    '    static constexpr int wcap = (DD == 2) ? 6144 : 2560;',
]


def main():
    if os.path.isdir(DST):
        shutil.rmtree(DST)
    shutil.copytree(SRC, DST)
    kp = os.path.join(DST, 'op_kernel', 'radius.cpp')
    t = io.open(kp, encoding='utf-8', newline='').read()
    for a, b in R:
        assert t.count(a) == 1, (a[:60], t.count(a))
        t = t.replace(a, b, 1)
    out, hit = [], 0
    for ln in t.split('\n'):
        k = [v for v in LINE if v in ln]
        if k and hit == 0:
            hit += 1
            ln = LINE[k[0]]
        out.append(ln)
    assert hit == 1, hit
    t = '\n'.join(out)
    # wcap 定义紧跟 pcap
    anchor = 'static constexpr int pcap = (DD == 2) ? 4096 : 2048;'
    i = t.index(anchor)
    j = t.index('\n', i) + 1
    t = t[:j] + '\n'.join(WCAP) + '\n' + t[j:]
    io.open(kp, 'w', encoding='utf-8', newline='\n').write(t)
    print('[v2252] %d B / %d 行' % (len(t.encode()), t.count('\n')))

    io.open(os.path.join(DST, 'NOTES.md'), 'w', encoding='utf-8', newline='\n').write(NOTES)
    shutil.rmtree(os.path.join(DST, 'build'), ignore_errors=True)


NOTES = '''# v2252-wcap-1round —— `wcap` 解耦，c4/c5 各从 2 轮压成 1 轮

血统：`v2221-s4pack-c4dma`（何 md5 `3a9117f4cbec71b55c9dc38203abcd38`）。**未提交平台。**

## 唯一变量
`RadiusCsrUB` 里把 `dd`/`tmp`/`msk` 的宽度 `wcap` 与候选池宽 `pcap` 解耦，
`D=2: wcap=6144`、`D=3: wcap=2560`，并把 `TbB` 上限 `16 -> 32`。

## 为什么不是已封方向
`v2221` 的 `TbB = pcap/as` 让 c4 停在 `nb=16`（`qn=24` ⇒ 2 轮）、c5 停在 `nb=2`（`qn=3` ⇒ 2 轮）——
`CompareScalar/格 = 1.99 / 1.66` 正是两轮的签名。本包只改"批能装几条查询"，不动任何计算语义。

## UB 账（`[READING]`，L3593–3638 逐行）
| | 旧 | 新 | 说明 |
|---|---|---|---|
| D=2 `ubEnd` | 188 928 | **189 184** | `ppz` 死区别名给 `oPX`（L3624 注释证实 D=2 从不写 `ppz`）⇒ 回收 16 384 |
| D=2 `ubEndR` | 190 976 | **191 232** | 自律线 192 512，余 1 280 B |
| D=3 `ubEnd` | 191 520 | **185 376** | `cidIOff` 别名到 `oSA`（S2/S4 vs S5 生命周期不相交）⇒ 回收 10 240 |

## 预登记判据（反证条件）
1. `CompareScalar/格` 必须从 **1.99 / 1.66** 掉到 **~1.0**；仍 ≈2 ⇒ 另有闸（`qblk`/`rowBo`）限住 ⇒ 回滚。
2. 34/34 + 密度扫（含 `nh` 129–256）逐字节一致。
3. 任何 `507035` / Runtime Error ⇒ 立即回滚（UB 擦边的唯一症状）。
4. 真机 `c4` 未进 `< 396 µs`（−4.5%）或 `c5` 未进 `< 179 µs`（−8%）⇒ 判负。
'''
if __name__ == '__main__':
    main()
