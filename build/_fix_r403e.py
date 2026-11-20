# -*- coding: utf-8 -*-
"""r4_03 第 5 轮：dst 不再用 pk[off] 子张量视图，改成显式基址构造（真机跑通的那版从不给 dst 加下标）。"""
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


rep("""                    const uint32_t dof = (mode == 22u) ? (t8 * 256u)
                                                       : (pref[t8] + (uint32_t)dsh);
                    GatherMask(pk[(int32_t)dof], ixs,""",
    """                    const uint32_t dof = (mode == 22u) ? (t8 * 256u)
                                                       : (pref[t8] + (uint32_t)dsh);
                    // ⭐ 显式基址构造，不用 pk[dof] 子张量视图（真机跑通的那版从不给 dst 加下标）
                    LocalTensor<int32_t> dv(TPosition::VECCALC, oPK + dof * 4u, NB - dof);
                    GatherMask(dv, ixs,""", 'dstview')

io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
print('miss:', miss)
bad = [c for c in s if ord(c) < 0x20 and c not in '\n\t']
print('control:', bad, 'bytes:', len(s.encode('utf-8')))
