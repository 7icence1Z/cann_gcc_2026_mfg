# -*- coding: utf-8 -*-
"""v2279-c3-nopost 生成器：从 v2265 副本改两处（只做字节替换，绝不重写换行）。

变量 1（本包唯一性能变量）：`postS` 去掉 DD==2 档 ⇒ c3 不再吃 c5 的后排序豁免。
变量 2（继承性回滚，非本包变量）：`segA = false`（[v2266] 起已在主线；v2265 里还是活的）。
"""
import hashlib
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KER = os.path.join(ROOT, 'ops', 'radius', 'v2279-c3-nopost', 'op_kernel', 'radius.cpp')

OLD_SEGA = ('    const bool segA = a.seg && (a.bx > 1) && (a.by > 0) && (DD == 2) && (!FP16)'
            ' && (kk < 64) && (!gate322);')
NEW_SEGA = ('    const bool segA = false;   // [v2279 <- v2276/v2277] v2136 夺路由致 c2 +0.45 us'
            '（T88/T89 双发确认）⇒ 关掉，c2 退回 RadiusRunSegVec\n'
            '    (void)gate322;             // gate322 原本只被 segA 消费；segA 恒 false 后保留一次引用，防 -Wunused')

OLD_POSTS = ('            const bool postS = spOK && (!useHalo) && '
             '(((DD) == 3) ? (qn <= 16) : (qn <= 8));')
NEW_POSTS = ('            // [v2279 · 唯一性能变量] `postS` 去掉 DD==2 档：c5（qn<=3, nh<=8）需要它，\n'
             '            //   c3（qn≈4.9, al64=576, h=37）落进同一个 `qn <= 8` 门 ⇒ 被扣掉整池排序、\n'
             '            //   改付逐查询标量排序（v2265/v2268/v2275 的 c3 64.6~66.1 vs v2264 61.458 即此税）。\n'
             '            const bool postS = spOK && (!useHalo) && (DD == 3) && (qn <= 16);')


def main():
    with open(KER, 'rb') as f:
        raw = f.read()
    assert b'\r\n' not in raw, 'base already has CRLF'
    txt = raw.decode('utf-8')
    ok = True
    for old, new, tag in ((OLD_SEGA, NEW_SEGA, 'segA'), (OLD_POSTS, NEW_POSTS, 'postS')):
        c = txt.count(old)
        print('[%s] 命中 %d 次' % (tag, c))
        if c != 1:
            ok = False
            continue
        txt = txt.replace(old, new)
    if not ok:
        print('RESULT: PATCH FAILED')
        return 1
    out = txt.encode('utf-8')
    assert b'\r\n' not in out
    with open(KER, 'wb') as f:
        f.write(out)
    # 体检
    lines = txt.split('\n')
    print('字节 %d / 行 %d / CRLF %d / BOM %s' % (
        len(out), len(lines) - 1, out.count(b'\r\n'), out[:3] == b'\xef\xbb\xbf'))
    print('md5', hashlib.md5(out).hexdigest())
    hit = [i + 1 for i, l in enumerate(lines) if 'const bool postS' in l or 'const bool segA' in l]
    print('新行号', hit)
    for i in range(hit[0] - 4, hit[0] + 1):
        print('  %d | %s' % (i + 1, lines[i][:130]))
    print('RESULT: PATCH OK')
    return 0


if __name__ == '__main__':
    sys.exit(main())
