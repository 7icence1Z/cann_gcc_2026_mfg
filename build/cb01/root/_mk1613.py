# -*- coding: utf-8 -*-
"""v1613-cellnq192：cells 臂的查询组宽 512 -> 192。

结构论证（为什么语义必对）：`RadiusCellGroup` 的 lo/hi 是**本组查询**的包围盒，
候选集 = 「到盒距离 ≤ r2 的点」；查询在盒内 ⇒ 任一命中点必在盒的 r-邻域内
⇒ 候选集恒为命中的**超集**。盒收紧只收紧超集 ⇒ 对任意 nq 结果逐字节相同。

代价/收益（`_nqopt.py`）：Group 的 O(n) 扫每调一次付一次 ⇒ 每查询 ∝ 1/nq；
used 随盒面积 ∝ nq，下界 = 单点邻域（c5 实测小峰 552）。
⚠️ `RadiusCellRows`（O(m) 那步）在 L1759 是**每 cell 一次**，本改动**不碰它**。
"""
import hashlib
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SRC = ROOT / 'ops' / 'radius' / 'v940-c2vec'
DST = ROOT / 'ops' / 'radius' / 'v1613-cellnq192'
NQ = 192

if DST.exists():
    raise SystemExit('destination already exists: %s' % DST)
shutil.copytree(SRC, DST)

kp = DST / 'op_kernel' / 'radius.cpp'
kt = kp.read_text(encoding='utf-8', newline='')

A = """            for (int first=0; first<size; first+=512) {
                RadiusCellGroup<DD,FP16>(a,u,epoch,first,size-first<512 ? size-first : 512);
            }"""
B = """            // [v1613 \u00b7 \u672c\u5305\u552f\u4e00\u53d8\u91cf] \u67e5\u8be2\u7ec4\u5bbd 512 \u2192 %d\u3002
            //   \u4e3a\u4ec0\u4e48\u8bed\u4e49\u5fc5\u5bf9\uff1a`RadiusCellGroup` \u7684 lo/hi \u662f**\u672c\u7ec4\u67e5\u8be2**\u7684\u5305\u56f4\u76d2\uff0c
            //   \u5019\u9009\u96c6 = \u300c\u5230\u76d2\u8ddd\u79bb \u2264 r2 \u7684\u70b9\u300d\uff1b\u67e5\u8be2\u5728\u76d2\u5185 \u21d2 \u4efb\u4e00\u547d\u4e2d\u70b9\u5fc5\u5728\u76d2\u7684 r-\u90bb\u57df\u5185
            //   \u21d2 \u5019\u9009\u96c6\u6052\u4e3a\u547d\u4e2d\u7684**\u8d85\u96c6**\u3002\u76d2\u6536\u7d27\u53ea\u6536\u7d27\u8d85\u96c6 \u21d2 \u5bf9\u4efb\u610f nq \u7ed3\u679c\u9010\u5b57\u8282\u76f8\u540c\u3002
            //   \u4e3a\u4ec0\u4e48\u503c\u5f97\uff1aGroup \u7684 O(n) \u626b\u6bcf\u8c03\u4e00\u6b21\u4ed8\u4e00\u6b21 \u21d2 \u6bcf\u67e5\u8be2 \u221d 1/nq\uff1b
            //     \u800c\u5019\u9009\u6c60 used \u968f\u76d2\u9762\u79ef \u221d nq \u21d2 `Exact` \u6bcf\u67e5\u8be2 \u221d nq\u3002\u4e24\u8005\u76f8\u4ea4 \u21d2 nq\u2248192\u3002
            //   \u26a0\ufe0f `RadiusCellRows`\uff08O(m) \u90a3\u6b65\uff09\u5728 L1759 \u662f**\u6bcf cell \u4e00\u6b21**\uff0c\u672c\u6539\u52a8**\u4e0d\u78b0\u5b83**\u3002
            for (int first=0; first<size; first+=%d) {
                RadiusCellGroup<DD,FP16>(a,u,epoch,first,
                                         size-first<%d ? size-first : %d);
            }""" % (NQ, NQ, NQ, NQ)
assert kt.count(A) == 1, 'kernel anchor count = %d' % kt.count(A)
kt = kt.replace(A, B)
kp.write_text(kt, encoding='utf-8', newline='\n')


def rep(tag, p):
    b = p.read_bytes()
    print('%-28s %7d B  %5d lines  CRLF=%d  md5 %s'
          % (tag, len(b), b.count(b'\n'), b.count(b'\r\n'),
             hashlib.md5(b).hexdigest().upper()))


print('=== v1613-cellnq192 ===')
rep('op_kernel/radius.cpp', kp)
rep('op_host/radius.cpp', DST / 'op_host' / 'radius.cpp')

t = kp.read_text(encoding='utf-8')
assert t.count('first+=%d' % NQ) == 1
assert 'first+=512' not in t
assert t.count('<%d ? size-first : %d' % (NQ, NQ)) == 1
print('SELF-CHECK OK  (nq 512 -> %d, 512 残留 = 0)' % NQ)
