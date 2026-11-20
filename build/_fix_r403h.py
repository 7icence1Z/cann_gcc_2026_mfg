# -*- coding: utf-8 -*-
"""r4_03 第 8 轮（定案发）：掩码张量容量 1024 -> 2048，验证 rsvdCnt 是否回到 256。"""
import io

p = r'build\devlab\research\c4\r4_03_packprobe.sh'
s = io.open(p, encoding='utf-8', newline='').read()
miss = []


def rep(old, new, tag):
    global s
    if old in s:
        s = s.replace(old, new, 1)
    else:
        miss.append(tag)


rep("""                    LocalTensor<uint8_t> mq(TPosition::VECCALC, oM8 + t8 * 1024u, 1024u);""",
    """                    // ⭐ 定案发：掩码容量必须 >= calCount（2048 lane => 256 B），容量 1024 时原语只产出 64 lane
                    LocalTensor<uint8_t> mq(TPosition::VECCALC, oM8, 2048u);""", 'mq')

# dump 位置也要跟着改：掩码只有一份，popcount 直接读 oM8 前 256 B（已是 t8=7 的掩码，同为 256 位）
rep("""        printf("      pref[0..8] = %lld""",
    """        printf("      [容量 2048 后] pref 应约为 0 256 512 1024 1280 1536 1792 2048\\n");
                printf("      pref[0..8] = %lld""", 'note')

io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
print('miss:', miss, 'bytes:', len(s.encode('utf-8')))
