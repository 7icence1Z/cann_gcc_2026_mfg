# -*- coding: utf-8 -*-
r"""生成 `ops/radius/v900-nbw`：从 `v870-slim-mech` 整目录复制，只做两处**原子**替换。

## 本包唯一变量（两处必须一起改，理由见 NOTES §2）
A. `NB` 派发：把 `v881-nb4k` 的 4096 档**原样**搬进来（那一发判题 8/8 Pass、md5 已记）。
B. 回收死槽 `oIX`（`NB*4` B，v427 起无消费者）：4096 档下 `ubEnd` 才 123584 B，
   攒批缓冲（2 x 4096 槽 = 65536 B）才装得进 188 KB 闸口 ⇒ `wOK` 才能是真。

只改这两处；其余逐字不动。所有改写走二进制 utf-8 + `\n`，写完立刻数 CRLF。
"""
import hashlib
import io
import os
import shutil
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v870-slim-mech')
DST = os.path.join(ROOT, 'ops', 'radius', 'v900-nbw')
REL = 'op_kernel/radius.cpp'

# ---------------------------------------------------------------- A: NB 派发
OLD_A = """    const int64_t NB  = ((DD == 2) && (!FP16) && (a.k < 64)) ? (int64_t)512
                                                           : (int64_t)GrdChunk<DD>::NB;
"""
NEW_A = """    // ===== [v900 · 变量 A] NB 派发接回 v881 的 4096 档（那一发判题 8/8 Pass）=====
    //   v881 原文：4096 档必须在最外层，否则 c6 的 512 档会先把 ms 档截走。
    //   判题读数（v881，sid 6b065c7485ad43bbe0a59719）：c3 75.121 -> 71.984（-4.2%，真赢）；
    //     c5 +1.9%（它在 cells 臂，NB 打不到它）；c6 382.410 -> 828.803（+117%，见变量 B）。
    const int64_t NB = ((qs1 - qs0) * a.k > (int64_t)1000) ? (int64_t)4096
                     : (((DD == 2) && (!FP16) && (a.k < 64)) ? (int64_t)512
                                                             : (int64_t)GrdChunk<DD>::NB);
"""

# ------------------------------------------------------- B: 回收死槽 oIX
OLD_B = """    const uint32_t oIX  = cur; cur = ((cur + (uint32_t)(NB * 4) + 63u) & ~63u);   // [v427] \u4fdd\u7559\u7684\u7a7a\u69fd\uff08\u539f\u6052\u7b49\u8868 ixs\uff1b\u4e0d\u5220\u4ee5\u4fdd\u5e03\u5c40\u4e0d\u53d8\uff09
    (void)oIX;                                                                //   \u5df2\u65e0\u6d88\u8d39\u8005 \u21d2 \u663e\u5f0f\u6807\u8bb0\uff0c\u907f\u514d -Wunused
"""
NEW_B = """    // ===== [v900 \u00b7 \u53d8\u91cf B] \u56de\u6536\u6b7b\u69fd `oIX`\uff08NB*4 B\u3001v427 \u8d77\u65e0\u6d88\u8d39\u8005\uff09=====
    //   \u4e3a\u4ec0\u4e48\u975e\u5f97\u56de\u6536\uff1a4096 \u6863\u4e0b ubEnd \u672c\u6765\u662f 139968 B\uff0c\u518d\u52a0 2 x 4096 \u69fd
    //   \u6512\u6279\u7f13\u51b2\uff0865536 B\uff09\u2192 wEnd 205504 B > 188 KB \u2192 `wOK` \u9759\u9ed8\u53d8\u5047 \u21d2
    //   c6 \u9000\u56de\u9010\u69fd\u6807\u91cf GM \u5b58\uff08v881 \u5224\u9898 382.410 \u2192 828.803\uff0c+117%\uff09\u3002
    //   \u56de\u6536\u540e\uff1aubEnd 123584 B / wEnd 189120 B \u2264 188 KB \u2713\u3002
    //   \u4e0b\u6e38\u69fd\u53ea**\u6574\u4f53\u4e0b\u79fb NB*4 B**\uff1aNB \u2208 {512,2048,4096} \u21d2 2048/8192/16384 B\uff0c
    //   \u5168\u662f 2 \u7684\u5e42 \u21d2 \u6240\u6709 256 B \u5bf9\u9f50\u3001\u76f8\u5bf9\u95f4\u8ddd\u3001UB \u4f4e\u4f4d\u5730\u5740\u8c10\u6ce2\u5168\u4e0d\u53d8\uff08\u4e0d\u662f\u201c\u5e03\u5c40\u6574\u4f53\u91cd\u6392\u201d\uff09\u3002
"""

# 三处旧注释（提到 oIX 保留不删），改成 v900 口径，避免文件自相矛盾
COMS = [
    ("""    // [v427] `ixs` \u6052\u7b49\u8868\u5df2\u5220\uff08GatherMask \u6539\u5403\u5b57\u8282\u504f\u79fb\u8868 `ix`\uff0c\u89c1\u9020\u8868\u6bb5\uff09\u21d2 \u53ea\u5269\u7a7a\u69fd `oIX` \u5360\u4f4d\uff0c
    //   \u4fdd\u8bc1 oIXB/oRAW/oQY* \u7b49\u6240\u6709\u69fd\u7684\u5730\u5740\u4e0e\u57fa\u7ebf v373 \u9010\u5b57\u8282\u76f8\u540c\u3002
""",
     """    // [v427] `ixs` \u6052\u7b49\u8868\u5df2\u5220\uff08GatherMask \u6539\u5403\u5b57\u8282\u504f\u79fb\u8868 `ix`\uff0c\u89c1\u9020\u8868\u6bb5\uff09\u3002
    // [v900] \u5b83\u5360\u7684\u7a7a\u69fd\u4e5f\u56de\u6536\u4e86\uff08\u53d8\u91cf B\uff09\u21d2 oIXB/oRAW/oQY* \u6574\u4f53\u4e0b\u79fb NB*4 B\u3002
"""),
    ("""    //   \u69fd\u4f4d `oIX`\uff08NB*4 B\uff09\u4fdd\u7559\u4e0d\u5220\uff1a\u52a8\u5e03\u5c40\u4f1a\u4e00\u6b21\u6027\u6539\u53d8\u6240\u6709\u69fd\u7684\u5730\u5740 \u21d2 \u591a\u4e00\u4e2a\u53d8\u6570\u3002
""",
     """    //   [v900] \u90a3\u4e2a\u7a7a\u69fd oIX\uff08NB*4 B\uff09\u5df2\u56de\u6536\uff1a\u4e0b\u79fb\u91cf\u6070\u597d\u662f 2 \u7684\u5e42 \u21d2 \u4e0d\u5f15\u5165\u5e03\u5c40\u8c10\u6ce2\u53d8\u6570\u3002
"""),
    ("""    // \u5e03\u5c40\uff1a`oIX` \u69fd\u4f4d\uff08NB*4 B\uff09**\u4fdd\u7559\u4e0d\u5220**\uff08\u57fa\u7ebf v355 \u7684\u540c\u4e00\u6761\u7406\u7531\uff1a\u52a8\u5e03\u5c40\u4f1a\u4e00\u6b21\u6027\u6539\u53d8\u6240\u6709\u69fd\u5730\u5740\uff09\u3002
""",
     """    // \u5e03\u5c40\uff1a[v900] `oIX` \u7a7a\u69fd\u5df2\u56de\u6536\uff08\u53d8\u91cf B\uff09\uff1b\u5176\u4f59\u69fd\u53ea\u6574\u4f53\u4e0b\u79fb NB*4 B\u3002
"""),
]


def main():
    if os.path.exists(DST):
        print('DST 已存在，拒绝覆盖：' + DST)
        return 2
    shutil.copytree(SRC, DST)
    p = os.path.join(DST, REL)
    raw = io.open(p, 'rb').read()
    assert raw.count(b'\r\n') == 0, '源包有 CRLF'
    txt = raw.decode('utf-8')
    for name, old, new in (('A', OLD_A, NEW_A), ('B', OLD_B, NEW_B)):
        n = txt.count(old)
        assert n == 1, 'anchors %s count=%d' % (name, n)
        txt = txt.replace(old, new)
    for i, (old, new) in enumerate(COMS):
        n = txt.count(old)
        assert n == 1, 'comment %d count=%d' % (i, n)
        txt = txt.replace(old, new)
    out = txt.encode('utf-8')
    assert b'\r\n' not in out
    io.open(p, 'wb').write(out)
    print('v900 写出 %d B (v870 %d B, 净 %+d B)' % (len(out), len(raw), len(out) - len(raw)))
    print('md5 %s' % hashlib.md5(out).hexdigest().upper())
    print('crlf = %d' % out.count(b'\r\n'))
    return 0


if __name__ == '__main__':
    sys.exit(main())
