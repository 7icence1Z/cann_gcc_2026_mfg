# -*- coding: utf-8 -*-
"""v348 的**注释口径修正**（只改注释，不改任何语句）：把从 v347/v340 继承下来的
"NB=4864/3840 → 145152 B / 备选 8192/6912 → 173248 B" 这类**已经作废的数字**换成 NB=2048 的实数，
避免下一班人照注释去算 UB 或者以为块宽还是 4864。

实数来自 `ubcalc.py`（逐槽结算，非手推）：
  fp16 稠密 RadiusDenseScanHalf  DD=2 82368 B (41.9%) / DD=3 104768 B (53.3%)
  fp32 稠密 RadiusGridScan       DD=2 74176 B (37.7%) / DD=3  92480 B (47.0%)
"""
import hashlib
import io
import sys

P = 'ops/radius/v348-densefp16nb2048/op_kernel/radius.cpp'

OLD = ('    //   默认 0 路 DD=2 NB=4864 → 145152 B (73.8%) / DD=3 NB=3840 → 148992 B (75.8%)\n'
       '    //   备选 1 路 DD=2 NB=8192 → 173248 B (88.1%) / DD=3 NB=6912 → 177024 B (90.0%)\n'
       '    //   超 188 KB 直接交回门控全扫（宁可慢，不越界）。\n')
NEW = ('    //   [v348] 块宽一律 NB=2048（第 147 炮 ACL 507035：`Gather` 偏移上限 (NB-1)*DD*4\n'
       '    //     必须 <= 24564 B = v332 第 140/144 炮 8/8 证过的包线；NB=2048 时 16376 / 24564 B，恰在包线上）。\n'
       '    //   UB 实测（ubcalc.py 逐槽结算）：fp16 臂 82368 B (41.9%) / 104768 B (53.3%)；\n'
       '    //     fp32 臂 74176 B (37.7%) / 92480 B (47.0%)（= 与 v342-densenb2048 逐位同数）。\n'
       '    //   超 188 KB 直接交回门控全扫（宁可慢，不越界）。\n')


def main():
    s = io.open(P, encoding='utf-8', newline='').read()
    print('before md5 %s  %d B' % (hashlib.md5(s.encode('utf-8')).hexdigest().upper(),
                                   len(s.encode('utf-8'))))
    n = s.count(OLD)
    print('  锚点命中 %d 次（期望 2：fp16 臂 + 继承的 fp32 臂）' % n)
    if n != 2:
        return 1
    s = s.replace(OLD, NEW)
    s = s.replace('\r\n', '\n')
    with io.open(P, 'w', encoding='utf-8', newline='\n') as f:
        f.write(s)
    b = s.encode('utf-8')
    print('after  md5 %s  %d B  crlf %d  lines %d' % (hashlib.md5(b).hexdigest().upper(),
                                                      len(b), s.count('\r\n'), s.count('\n')))
    # 残余：代码里不该再有 4864/3840/8192/6912（除了 #if NRC_GM_PLANE 里的死代码枚举）
    for tok in ('4864', '3840', '8192', '6912'):
        print('  残留 %-5s %d' % (tok, s.count(tok)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
